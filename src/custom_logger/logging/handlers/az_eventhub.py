import asyncio
import json
import logging
import logging.handlers
import sys
import threading
from typing import Any
from uuid import UUID, uuid4

from azure.eventhub import EventData
from azure.eventhub.aio import EventHubProducerClient

from custom_logger.logging.config.az import AzureEventHubConfig
from custom_logger.logging.config.levels import EventLevel
from custom_logger.logging.core.formatter import CustomFormatter
from custom_logger.logging.filters.correlation import get_correlation_id
from custom_logger.logging.managers.event_loop_manager import loop_manager

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
stream_handler = logging.StreamHandler(sys.stdout)
stream_handler.setFormatter(CustomFormatter())
logger.addHandler(stream_handler)


class AzureEventHubHandler:
    """Handler for sending events to Azure Event Hub."""

    def __init__(self, config: AzureEventHubConfig) -> None:
        """Initialize with configuration parameters."""
        self.app_id = config.app_id
        self.application = config.application
        self.stack_name = config.stack_name
        self.environment = config.environment
        self.fqdn = config.eventhub_fqdn
        self.eventhub_name = config.eventhub_name
        self.credential = config.credential
        self.conn_string = config.conn_string
        self.client = None
        self._closing = False
        self._lock = threading.RLock()
        self._init_client()

    def _init_client(self):
        """Initialize the Event Hub client."""
        try:
            if self.credential:
                self.client = EventHubProducerClient(
                    fully_qualified_namespace=self.fqdn,
                    eventhub_name=self.eventhub_name,
                    credential=self.credential,
                )
            elif self.conn_string:
                self.client = EventHubProducerClient.from_connection_string(
                    conn_str=self.conn_string,
                    eventhub_name=self.eventhub_name,
                )
            else:
                raise ValueError("Either credential or conn_string must be provided.")
        except Exception as e:
            logger.error(f"Error while creating eventhub client: {e}")
            raise

    @staticmethod
    def _handle_future_result(future: asyncio.Future) -> None:
        """Handle the result of an async operation."""
        try:
            future.result()
        except Exception as exc:
            logger.error(f"Error in async operation: {exc}")

    def send_event(
        self,
        level: str | EventLevel,
        correlation_id: str | int | UUID,
        event_data: dict[str, Any],
    ) -> None:
        """
        Send event to Azure Event Hub.
        """
        with self._lock:
            if self._closing:
                logger.warning("Cannot send event - handler is closing")
                return

            if not self.client:
                try:
                    self._init_client()
                except Exception as e:
                    logger.error(f"Failed to initialize client: {e}")
                    return

        # Validate correlation_id
        if not isinstance(correlation_id, str | int | UUID):
            try:
                correlation_id = str(correlation_id)
            except Exception:
                raise ValueError("Correlation ID must be convertible to string") from Exception
        else:
            correlation_id = str(correlation_id)

        if not isinstance(event_data, dict):
            raise ValueError("Event data must be a dictionary")

        try:
            coro = self._asend_event(level, correlation_id, event_data)
            future = loop_manager.run_coroutine(coro, self._handle_future_result)
            return future
        except Exception as e:
            logger.error(f"Error scheduling event send: {e}")

    async def _asend_event(
        self,
        level: str | EventLevel,
        correlation_id: str,
        event_data: dict[str, Any],
    ) -> bool:
        """
        Asynchronously send an event to Azure Event Hub.
        """
        # Normalize level
        if isinstance(level, str):
            try:
                level = EventLevel(level.upper())
            except ValueError:
                logger.warning(f"Unknown event level: {level}, using INFO")
                level = EventLevel.INFO

        try:
            # Construct event payload
            event = {
                "correlation_id": correlation_id,
                "level": level.value,
                "app_id": self.app_id,
                "application": self.application,
                "environment": self.environment,
                "stack_name": self.stack_name,
            }
            event_payload = {**event, **event_data}

            with self._lock:
                if self._closing or not self.client:
                    return False

                # Create and send batch
                batch = await self.client.create_batch()
                batch.add(EventData(json.dumps(event_payload)))
                await self.client.send_batch(batch)

            logger.debug(f"Event sent to Event Hub: {self.eventhub_name}")
            return True
        except Exception as e:
            logger.error(f"Error sending event to Event Hub: {e}")
            return False

    def close(self, timeout=5.0) -> bool:
        """
        Close the Event Hub client and wait for pending operations.
        """
        with self._lock:
            if self._closing:
                return True

            self._closing = True
            has_client = hasattr(self, "client") and self.client is not None

        if not has_client:
            return True

        success = True

        try:
            async def _close_client():
                try:
                    with self._lock:
                        if self.client:
                            await self.client.close()
                            self.client = None
                    logger.info("Successfully closed Event Hub client")
                except Exception as e:
                    logger.error(f"Error closing Event Hub client: {e}")
                    return False
                return True

            future = loop_manager.run_coroutine(_close_client())
            try:
                success = future.result(timeout=timeout)
            except Exception as e:
                logger.error(f"Error waiting for client to close: {e}")
                success = False
        except Exception as e:
            logger.error(f"Error scheduling client close: {e}")
            success = False

        return success


class AzEventHubLogHandler(logging.Handler):
    """Logging handler that sends logs to Azure Event Hub."""

    def __init__(self, event_hub_handler: AzureEventHubHandler) -> None:
        super().__init__()
        self.event_hub_handler = event_hub_handler
        self._pending_records = 0
        self._lock = threading.RLock()

    def emit(self, record) -> None:
        """Emit a log record to Event Hub."""
        with self._lock:
            if self._pending_records > 100:  # Limit concurrent operations
                return
            self._pending_records += 1

        try:
            log_message = self.format(record)

            # Extract and normalize correlation ID
            correlation_id = getattr(record, "correlation_id", None)
            if not correlation_id:
                correlation_id = get_correlation_id() or str(uuid4())
            event_data = {
                "logger": record.name,
                "filename": record.filename,
                "lineno": record.lineno,
                "funcName": record.funcName,
                "timestamp": getattr(record, "asctime", None),
                "message": record.getMessage(),
                "formatted": log_message,
            }

            future = self.event_hub_handler.send_event(record.levelname, correlation_id, event_data)

            if future:
                def _update_count(_):
                    with self._lock:
                        self._pending_records = max(0, self._pending_records - 1)

                future.add_done_callback(_update_count)

        except Exception:
            self.handleError(record)
            with self._lock:
                self._pending_records = max(0, self._pending_records - 1)
