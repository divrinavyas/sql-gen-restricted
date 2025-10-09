import os
from functools import lru_cache
from typing import Optional

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.utils.keyvault_connector import KeyvaultConnector
from app.utils.logger import get_logger

load_dotenv()

ENV = os.getenv("KEYVAULT_ENV", "")

logger = get_logger()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="allow")

    # Application-specific variables
    port: int = Field(default=6165, description="Application server port")
    qa_backend_hostname: Optional[str] = Field(default=None, validation_alias=f"{ENV}QA-BACKEND-HOSTNAME")
    ingestion_hostname: Optional[str] = Field(default=None, validation_alias=f"{ENV}TLM")
    cfg_schema: Optional[str] = Field(default=None, validation_alias=f"{ENV}CFG-SCHEMA")
    catalog_name: Optional[str] = Field(default=None, validation_alias=f"{ENV}CATALOG-NAME")
    security_schema: Optional[str] = Field(default=None, validation_alias=f"{ENV}SECURITY-SCHEMA")
    kg_hostname: Optional[str] = Field(default=None, validation_alias=f"{ENV}KNOWLEDGE-GRAPH-HOSTNAME")
    sql_exec_hostname: Optional[str] = Field(default=None, validation_alias=f"{ENV}SQL-EXEC-HOSTNAME")
    summary_service_hostname: Optional[str] = Field(default=None, validation_alias=f"{ENV}SUMMARY-SERVICE-HOSTNAME")
    query_gateway_hostname: Optional[str] = Field(default=None, validation_alias=f"{ENV}QUERY-GATEWAY-HOSTNAME")
    sql_gen_hostname: Optional[str] = Field(default=None, validation_alias=f"{ENV}SQL-GEN-HOSTNAME")
    team_id: Optional[str] = Field(default=None, validation_alias=f"{ENV}PEPGENEX-TEAMID")
    restricted_pepgenx_hostname: Optional[str] = Field(default=None, validation_alias=f"{ENV}RESTRICTED-PEPGENX-HOSTNAME")
    user_id: Optional[str] = Field(default=None, validation_alias=f"{ENV}PEPGENEX-USERID")
    pepgenx_api_key: Optional[str] = Field(default=None, validation_alias=f"{ENV}PEPGENEX-API-KEY")
    project_id: Optional[str] = Field(default=None, validation_alias=f"{ENV}PEPGENEX-PROJECTID")

    mongo_db_name: Optional[str] = Field(default=None, validation_alias=f"{ENV}MONGO-DB-NAME-R")
    mongo_connection_string: Optional[str] = Field(default=None, validation_alias=f"{ENV}MONGO-CONNECTION-STRING-R")

    redis_access_key: Optional[str] = Field(default=None, validation_alias=f"{ENV}REDIS-ACCESS-KEY-R")
    redis_hostname: Optional[str] = Field(default=None, validation_alias=f"{ENV}REDIS-HOSTNAME-R")
    redis_port: Optional[str] = Field(default=None, validation_alias=f"{ENV}REDIS-PORT-R")
    redis_max_history_length: Optional[str] = Field(default=None, validation_alias=f"{ENV}REDIS-MAX-HISTORY-LENGTH-R")
    redis_history_expiry: Optional[str] = Field(default=None, validation_alias=f"{ENV}REDIS-HISTORY-EXPIRY-R")

    databricks_access_token: Optional[str] = Field(default=None, validation_alias=f"{ENV}DATABRICKS-ACCESS-TOKEN")

    def __init__(self, **kwargs):
        logger.info("Initializing Settings configuration")

        # Check .env file presence
        if os.path.exists(".env"):
            logger.info(".env file found and will be used")
            logger.info(f"Kwargs passed: {list(kwargs.keys())}")
        else:
            logger.info("No .env file found. Trying to load from environment variables")

        # First, try to load from environment variables
        env_kwargs = {
            "port": int(os.getenv("PORT", "6165")),
            "reflection_service_url": os.getenv("REFLECTION_SERVICE_URL"),
            "qa_backend_hostname": os.getenv(f"{ENV}QA-BACKEND-HOSTNAME"),
            "ingestion_hostname": os.getenv(f"{ENV}TLM"),
            "cfg_schema": os.getenv(f"{ENV}CFG-SCHEMA"),
            "catalog_name": os.getenv(f"{ENV}CATALOG-NAME"),
            "security_schema": os.getenv(f"{ENV}SECURITY-SCHEMA"),
            "kg_hostname": os.getenv(f"{ENV}KNOWLEDGE-GRAPH-HOSTNAME"),
            "sql_exec_hostname": os.getenv(f"{ENV}SQL-EXEC-HOSTNAME"),
            "sql_gen_hostname": os.getenv(f"{ENV}SQL-GEN-HOSTNAME"),
            "summary_service_hostname": os.getenv(f"{ENV}SUMMARY-SERVICE-HOSTNAME"),
            "team_id": os.getenv(f"{ENV}PEPGENEX-TEAMID"),
            "restricted_pepgenx_hostname": os.getenv(f"{ENV}RESTRICTED-PEPGENX-HOSTNAME"),
            "user_id": os.getenv(f"{ENV}PEPGENEX-USERID"),
            "pepgenx_api_key": os.getenv(f"{ENV}PEPGENEX-API-KEY"),
            "project_id": os.getenv(f"{ENV}PEPGENEX-PROJECTID"),
            "query_gateway_hostname": os.getenv(f"{ENV}QUERY-GATEWAY-HOSTNAME"),
            "mongo_db_name": os.getenv(f"{ENV}MONGO-DB-NAME-R"),
            "mongo_connection_string": os.getenv(f"{ENV}MONGO-CONNECTION-STRING-R"),
            "redis_access_key": os.getenv(f"{ENV}REDIS-ACCESS-KEY-R"),
            "redis_hostname": os.getenv(f"{ENV}REDIS-HOSTNAME-R"),
            "redis_port": os.getenv(f"{ENV}REDIS-PORT-R"),
            "redis_max_history_length": os.getenv(f"{ENV}REDIS-MAX-HISTORY-LENGTH-R"),
            "redis_history_expiry": os.getenv(f"{ENV}REDIS-HISTORY-EXPIRY-R"),
            "databricks_access_token": os.getenv(f"{ENV}DATABRICKS-ACCESS-TOKEN"),
        }

        # Merge configuration sources
        # Precedence: Kwargs > Environment Variables > Defaults
        merged_kwargs = {
            **env_kwargs,
            **{k: v for k, v in kwargs.items() if v is not None},
        }

        try:
            super().__init__(**merged_kwargs)
        except Exception as e:
            logger.error(f"Error in super().__init__: {e}")

        try:
            keyvault = KeyvaultConnector(os.getenv("AZURE_KEY_VAULT_URI"), os.getenv("TENANT_ID"), os.getenv("CLIENT_ID"), os.getenv("CLIENT_SECRET"))
            logger.info("KeyVault connection initialized")

            # List of secrets to fetch from Azure Key Vault
            secrets_to_fetch = {
                "QA-BACKEND-HOSTNAME": "qa_backend_hostname",
                "TLM": "ingestion_hostname",
                "CFG-SCHEMA": "cfg_schema",
                "CATALOG-NAME": "catalog_name",
                "SECURITY-SCHEMA": "security_schema",
                "KNOWLEDGE-GRAPH-HOSTNAME": "kg_hostname",
                "SQL-EXEC-HOSTNAME": "sql_exec_hostname",
                "SQL-GEN-HOSTNAME": "sql_gen_hostname",
                "SUMMARY-SERVICE-HOSTNAME": "summary_service_hostname",
                "QUERY-GATEWAY-HOSTNAME": "query_gateway_hostname",
                "PEPGENEX-TEAMID": "team_id",
                "RESTRICTED-PEPGENX-HOSTNAME": "restricted_pepgenx_hostname",
                "PEPGENEX-USERID": "user_id",
                "PEPGENEX-API-KEY": "pepgenx_api_key",
                "PEPGENEX-PROJECTID": "project_id",
                "MONGO-DB-NAME-R": "mongo_db_name",
                "MONGO-CONNECTION-STRING-R": "mongo_connection_string",
                "REDIS-ACCESS-KEY-R": "redis_access_key",
                "REDIS-HOSTNAME-R": "redis_hostname",
                "REDIS-PORT-R": "redis_port",
                "REDIS-MAX-HISTORY-LENGTH-R": "redis_max_history_length",
                "REDIS-HISTORY-EXPIRY-R": "redis_history_expiry",
                "DATABRICKS-ACCESS-TOKEN": "databricks_access_token",
            }

            # Fetch and override with Azure Key Vault secrets if they exist
            for secret_name, attr_name in secrets_to_fetch.items():
                try:
                    logger.info(f"Fetching {ENV}{secret_name} from KeyVault")
                    secret_value = merged_kwargs.get(attr_name, None)
                    if secret_value is None:
                        secret_value = keyvault.get_secret(f"{ENV}{secret_name}")
                    setattr(self, attr_name, secret_value)
                except Exception as e:
                    logger.error(f"Failed to fetch {secret_name} from KeyVault: {e}")

            logger.info("KeyVault secrets fetched successfully")

        except Exception as e:
            logger.error(f"Failed to initialize KeyVault connection: {str(e)}")


# Cached function with explicit cache reset
_cached_get_settings = lru_cache()(Settings)


def get_settings():
    """
    Returns cached instance of application settings.
    """
    return _cached_get_settings()


# Explicitly add reset_cache method to get_settings
get_settings.reset_cache = _cached_get_settings.cache_clear
