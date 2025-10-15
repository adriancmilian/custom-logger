import logging
import logging.handlers

from custom_logger.logging.config.az import AzureEventHubConfig
from custom_logger.logging.config.levels import EventLevel
from custom_logger.logging.core.logger import Logger
from custom_logger.logging.managers.event_loop_manager import loop_manager
from custom_logger.logging.managers.resource_manager import resource_manager

loop_manager.start()


def create_logger(
    source: str, config: AzureEventHubConfig | None = None, level: EventLevel = EventLevel.INFO
) -> logging.Logger:
    if config is None:
        return Logger.get_logger(source)
    else:
        return Logger.create_azure_logger(source, config, level)


def wait_for_logs_to_flush(timeout: float = 3.0) -> None:
    resource_manager.flush_logs(timeout)


def cleanup_logging() -> None:
    resource_manager.cleanup()
