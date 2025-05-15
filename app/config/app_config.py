"""
App configuration module that centralizes application setup and configuration.
"""
import logging
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

def configure_logging():
    """Configure logging levels for external libraries"""
    logging.getLogger("azure.identity").setLevel(logging.ERROR)
    logging.getLogger("azure.keyvault.secrets").setLevel(logging.ERROR)
    logging.getLogger("azure.core.pipeline.policies.http_logging_policy").setLevel(logging.ERROR)
    logging.getLogger("azure").setLevel(logging.ERROR)
    logging.getLogger("urllib3").setLevel(logging.ERROR)
    logging.getLogger("azure.storage.blob").setLevel(logging.ERROR)

def create_app_configuration():
    """Create FastAPI app configuration based on environment"""
    keyvault_env = os.getenv("KEYVAULT_ENV", "")
    docs_url = None if keyvault_env == "P-" else "/docs"
    redoc_url = None if keyvault_env == "P-" else "/redoc"
    
    return {
        "title": "Cockpit-GenAI-Query",
        "version": "0.1.0", 
        "summary": "Cockpit Restricted Query",
        "docs_url": docs_url,
        "redoc_url": redoc_url
    }

def setup_app_config(app: FastAPI):
    """Configure app middleware and other settings"""
    # Configure CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Add health check endpoint
    @app.get("/alive_check")
    async def health_check():
        return {"message": "Your service is running fine!!"}
