import logging
import logging.handlers
import queue
import sys

from custom_logger.logging.config.az import AzureEventHubConfig
from custom_logger.logging.config.levels import EventLevel
from custom_logger.logging.core.formatter import CustomFormatter
from custom_logger.logging.filters.correlation import CorrelationIdFilter
from custom_logger.logging.handlers.az_eventhub import AzEventHubLogHandler, AzureEventHubHandler
from custom_logger.logging.managers.resource_manager import resource_manager


class Logger:

    @staticmethod
    def get_logger(source: str) -> logging.Logger:
        cached_logger = resource_manager.get_logger(source)
        if cached_logger:
            return cached_logger

        logger = logging.getLogger(source)
        if not logger.handlers:
            logger.setLevel(logging.DEBUG)

            stream_handler = logging.StreamHandler(sys.stdout)
            stream_handler.setFormatter(CustomFormatter())
            stream_handler.addFilter(CorrelationIdFilter())
            logger.addHandler(stream_handler)

        logger.addFilter(CorrelationIdFilter())
        resource_manager.track_logger(source, logger)
        return logger

    @staticmethod
    def create_azure_logger(
        source: str, config: AzureEventHubConfig, level: EventLevel = None
    ) -> logging.Logger:
        if level is None:
            level = EventLevel.INFO

        logger = Logger.get_logger(source)
        logger.setLevel(level.value)

        if any(isinstance(h, AzEventHubLogHandler) for h in logger.handlers):
            return logger

        handler = AzureEventHubHandler(config)
        resource_manager.track_handler(handler)

        az_handler = AzEventHubLogHandler(handler)
        az_handler.setLevel(level.value)

        log_queue = queue.Queue(-1)

        # This is to ensure no duplicate handlers are created.
        for h in list(logger.handlers):
            if isinstance(h, logging.handlers.QueueHandler):
                logger.removeHandler(h)

        queue_handler = logging.handlers.QueueHandler(log_queue)
        queue_handler.addFilter(CorrelationIdFilter())
        logger.addHandler(queue_handler)

        listener = logging.handlers.QueueListener(log_queue, az_handler, respect_handler_level=True)
        listener.start()
        resource_manager.track_listener(listener)

        return logger
