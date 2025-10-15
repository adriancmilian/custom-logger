import atexit
import logging
import logging.handlers
import sys
import threading

from custom_logger.logging.core.formatter import CustomFormatter
from custom_logger.logging.managers.event_loop_manager import AsyncLoopManager

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
stream_handler = logging.StreamHandler(sys.stdout)
stream_handler.setFormatter(CustomFormatter())
logger.addHandler(stream_handler)


class ResourceManager:
    """Tracks and manages resources that need cleanup."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        self._listeners = []
        self._handlers = []
        self._loggers = {}
        self._shutdown_event = threading.Event()
        self._lock = threading.Lock()
        atexit.register(self.cleanup)

    def track_listener(self, listener: logging.handlers.QueueListener) -> logging.handlers.QueueListener:
        with self._lock:
            self._listeners.append(listener)
        return listener

    def track_handler(self, handler: logging.Handler) -> logging.Handler:
        with self._lock:
            self._handlers.append(handler)
        return handler

    def track_logger(self, name: str, logger: logging.Logger) -> logging.Logger:
        with self._lock:
            self._loggers[name] = logger
        return logger

    def get_logger(self, name) -> logging.Logger | None:
        with self._lock:
            return self._loggers.get(name)

    def cleanup(self) -> None:
        if self._shutdown_event.is_set():
            return

        self._shutdown_event.set()
        logger = logging.getLogger(__name__)
        logger.info("Cleaning up logging resources...")
        with self._lock:
            listeners = list(self._listeners)

        for listener in listeners:
            try:
                logger.debug(f"Stopping listener: {listener}")
                listener.stop()
            except Exception as e:
                logger.error(f"Error stopping listener: {e}")

        with self._lock:
            handlers = list(self._handlers)

        for handler in handlers:
            try:
                logger.debug(f"Closing handler: {handler}")
                handler.close()
            except Exception as e:
                logger.error(f"Error closing handler: {e}")

        AsyncLoopManager().drain_tasks()

        logger.info("Logging cleanup complete")

    def is_shutting_down(self) -> bool:
        return self._shutdown_event.is_set()

    def flush_logs(self, timeout: float = 3.0) -> None:
        if self.is_shutting_down():
            return

        AsyncLoopManager().drain_tasks(timeout)


# Global resource manager
resource_manager = ResourceManager()
