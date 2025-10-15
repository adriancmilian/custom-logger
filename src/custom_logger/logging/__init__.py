from custom_logger.logging.config.az import AzureEventHubConfig
from custom_logger.logging.config.levels import EventLevel
from custom_logger.logging.filters.correlation import (
    get_correlation_id,
    set_correlation_id,
)
from custom_logger.logging.log import cleanup_logging, create_logger, wait_for_logs_to_flush

__all__ = [
    "create_logger",
    "wait_for_logs_to_flush",
    "cleanup_logging",
    "set_correlation_id",
    "get_correlation_id",
    "AzureEventHubConfig",
    "EventLevel",
]
