import logging

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI

from app.config.app_config import configure_logging, create_app_configuration, setup_app_config
from app.routers import chat_history, queries, sdvs, user_security_profile, websockets


def create_app():
    """Create and configure FastAPI application"""
    # Create app with appropriate configuration
    app_config = create_app_configuration()
    app = FastAPI(**app_config)

    # Configure app with middleware and endpoints
    setup_app_config(app)

    # Include routers
    app.include_router(queries.router, tags=["Query"])
    app.include_router(chat_history.router, tags=["Conversations"])
    app.include_router(sdvs.router, tags=["SDVS"])
    app.include_router(user_security_profile.router, tags=["User Security Profile"])
    app.include_router(websockets.router, tags=["WebSocket"])

    return app


# Load environment variables
load_dotenv()

# Configure logging
configure_logging()

# Create the application
app = create_app()


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    uvicorn.run("run:app", host="localhost", timeout_keep_alive=600, port=6165)
