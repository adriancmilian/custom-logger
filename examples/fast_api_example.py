# app.py - FastAPI application with u_log integration
import os
import uuid
from contextlib import asynccontextmanager

import uvicorn
from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from custom_logger.logging import (
    AzureEventHubConfig,
    cleanup_logging,
    create_logger,
    get_correlation_id,
    set_correlation_id,
    wait_for_logs_to_flush,
)

APP_NAME = os.getenv("APP_NAME", "my-fastapi-app")
APP_ID = os.getenv("APP_ID", "1234")
EH_NAME = os.getenv("EH_NAME", "myeventhub")
ENV = os.getenv("ENV", "development")
STACK_NAME = os.getenv("STACK_NAME", "EXMPL")
EH_CONN_STRING = os.getenv("EH_CONN_STRING", "MY_CONN_STRING")

config = AzureEventHubConfig(
    eventhub_name=EH_NAME,
    app_id=APP_ID,
    application=APP_NAME,
    environment=ENV,
    stack_name=STACK_NAME,
    conn_string=EH_CONN_STRING,
)

# Create application logger
logger = create_logger("app", config=config)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        yield
    finally:
        logger.info("Application shutting down")
        wait_for_logs_to_flush(timeout=5.0)
        cleanup_logging()


# Create API for FastAPI
app = FastAPI(title="FastAPI with u_log", lifespan=lifespan)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def correlation_id_middleware(request: Request, call_next):
    # Get correlation ID from header or generate new one
    correlation_id = request.headers.get("X-Correlation-ID")
    if not correlation_id:
        correlation_id = str(uuid.uuid4())

    # Set correlation ID for this request context
    set_correlation_id(correlation_id)

    # Log the request
    logger.info(f"Request received: {request.method} {request.url.path}")

    # Process request
    response = await call_next(request)

    # Add correlation ID to response headers
    response.headers["X-Correlation-ID"] = correlation_id

    return response


# Example route with logging
@app.get("/users/{user_id}")
async def get_user(user_id: int, background_tasks: BackgroundTasks):
    # This will use correlation ID from middleware
    logger.info(f"Getting user with ID: {user_id}")
    print("Correlation ID in route:", get_correlation_id())
    # Simulate background task with correlation ID
    current_correlation_id = get_correlation_id()

    def background_job():
        # Need to reset correlation ID in the background task
        set_correlation_id(current_correlation_id)
        # Create a module-specific logger
        task_logger = create_logger(f"{APP_NAME}.background", config=config)
        task_logger.info("Processing user data in background")

    background_tasks.add_task(background_job)

    return {"user_id": user_id, "name": "John Doe"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
