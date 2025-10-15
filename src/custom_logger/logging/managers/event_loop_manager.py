import asyncio
import logging
import logging.handlers
import sys
import threading
import time
import weakref
from collections.abc import Callable, Coroutine

from custom_logger.logging.core.formatter import CustomFormatter

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
stream_handler = logging.StreamHandler(sys.stdout)
stream_handler.setFormatter(CustomFormatter())
logger.addHandler(stream_handler)


class AsyncLoopManager:
    """Manages the background asyncio event loop for asynchronous operations."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self) -> None:
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self._run_event_loop, daemon=True, name="AsyncLoggingEventLoop")
        self.is_running = False
        self._pending_tasks = weakref.WeakSet()
        self._lock = threading.Lock()

    def _run_event_loop(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.is_running = True
        self.loop.run_forever()

    def start(self) -> None:
        with self._lock:
            if not self.is_running and not self.thread.is_alive():
                self.thread.start()
                time.sleep(0.1)

    def run_coroutine(self, coro: Coroutine, callback: Callable = None) -> asyncio.Future:
        with self._lock:
            if not self.is_running:
                self.start()

        future = asyncio.run_coroutine_threadsafe(coro, self.loop)

        with self._lock:
            self._pending_tasks.add(future)

        if callback:
            future.add_done_callback(callback)

        return future

    def stop(self, timeout: float = 5.0) -> bool:
        with self._lock:
            if not self.is_running:
                return True

        self.drain_tasks(timeout)

        with self._lock:
            if self.is_running:
                self.loop.call_soon_threadsafe(self.loop.stop)
                self.is_running = False
                self.thread.join(timeout=1.0)

            return not self.is_running

    def drain_tasks(self, timeout: float = 5.0) -> bool:
        logger.info(f"Waiting up to {timeout} seconds for background tasks to complete...")

        with self._lock:
            if not self.is_running:
                logger.debug("Background loop not running, nothing to drain")
                return True

        try:
            future = self.run_coroutine(asyncio.sleep(0))
            future.result(timeout=min(0.5, timeout))
        except Exception as e:
            logger.error(f"Error while checking background loop: {e}")
            return False

        try:
            with self._lock:
                pending_tasks = [t for t in self._pending_tasks if not t.done()]

            if not pending_tasks:
                logger.debug("No pending tasks found")
                return True

            logger.debug(f"Waiting for {len(pending_tasks)} pending tasks...")

            start_time = time.time()
            while time.time() - start_time < timeout:
                with self._lock:
                    pending_tasks = [t for t in self._pending_tasks if not t.done()]

                if not pending_tasks:
                    logger.debug("All background tasks completed successfully")
                    return True

                time.sleep(0.1)

            logger.warning(f"Timed out waiting for {len(pending_tasks)} tasks after {timeout} seconds")
            return False

        except Exception as e:
            logger.error(f"Error while draining background tasks: {e}")
            return False

    @property
    def pending_task_count(self) -> int:
        with self._lock:
            return len([t for t in self._pending_tasks if not t.done()])


loop_manager = AsyncLoopManager()
