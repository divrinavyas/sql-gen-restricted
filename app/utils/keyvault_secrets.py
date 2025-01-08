import os
from functools import lru_cache
from typing import Optional

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
from app.utils.keyvault_connector import KeyvaultConnector
from app.utils.logger import get_logger

load_dotenv()

ENV = os.getenv("KEYVAULT-ENV", "")

# Environment Variables for the second repository
class EnvironmentVariables:
    QA_BACKEND_HOSTNAME = "QA-BACKEND-HOSTNAME"
    SQL_EXEC_HOSTNAME = "SQL-EXEC-HOSTNAME"
    SUMMARY_SERVICE_HOSTNAME = "SUMMARY-SERVICE-HOSTNAME"
    QUERY_GATEWAY_HOSTNAME = "QUERY-GATEWAY-HOSTNAME"

logger = get_logger()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="allow"
    )

    # Application-specific variables
    qa_backend_hostname: Optional[str] = Field(default=None, validation_alias="QA-BACKEND-HOSTNAME")
    sql_exec_hostname: Optional[str] = Field(default=None, validation_alias="SQL-EXEC-HOSTNAME")
    summary_service_hostname: Optional[str] = Field(default=None, validation_alias="SUMMARY-SERVICE-HOSTNAME")
    query_gateway_hostname: Optional[str] = Field(default=None, validation_alias="QUERY-GATEWAY-HOSTNAME")
    team_id: Optional[str] = Field(default=None, validation_alias="PEPGENEX-TEAMID")
    restricted_pepgenx_hostname: Optional[str] = Field(default=None, validation_alias="RESTRICTED-PEPGENX-HOSTNAME")
    user_id: Optional[str] = Field(default=None, validation_alias="PEPGENEX-USERID")
    pepgenx_api_key: Optional[str] = Field(default=None, validation_alias="PEPGENEX-API-KEY")
    project_id: Optional[str] = Field(default=None, validation_alias="PEPGENEX-PROJECTID")

    # Azure Key Vault Configuration
    azure_key_vault_url: Optional[str] = Field(default=None, validation_alias="AZURE_KEY_VAULT_URI")
    azure_tenant_id: Optional[str] = Field(default=None, validation_alias="TENANT_ID")
    azure_client_id: Optional[str] = Field(default=None, validation_alias="CLIENT_ID")
    azure_client_secret: Optional[str] = Field(default=None, validation_alias="CLIENT_SECRET")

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
            "qa_backend_hostname": os.getenv("QA-BACKEND-HOSTNAME"),
            "sql_exec_hostname": os.getenv("SQL-EXEC-HOSTNAME"),
            "summary_service_hostname": os.getenv("SUMMARY-SERVICE-HOSTNAME"),
            "team_id": os.getenv("PEPGENEX-TEAMID"),
            "restricted_pepgenx_hostname": os.getenv("RESTRICTED-PEPGENX-HOSTNAME"),
            "user_id": os.getenv("PEPGENEX-USERID"),
            "pepgenx_api_key": os.getenv("PEPGENEX-API-KEY"),
            "project_id": os.getenv("PEPGENEX-PROJECTID"),
            "query_gateway_hostname": os.getenv("QUERY-GATEWAY-HOSTNAME"),
            "azure_key_vault_url": os.getenv("AZURE_KEY_VAULT_URI"),
            "azure_tenant_id": os.getenv("TENANT_ID"),
            "azure_client_id": os.getenv("CLIENT_ID"),
            "azure_client_secret": os.getenv("CLIENT_SECRET"),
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
            keyvault = KeyvaultConnector(
                self.azure_key_vault_url,
                self.azure_tenant_id,
                self.azure_client_id,
                self.azure_client_secret,
            )
            logger.info("KeyVault connection initialized")

            # List of secrets to fetch from Azure Key Vault
            secrets_to_fetch = {
                "QA-BACKEND-HOSTNAME": "qa_backend_hostname",
                "SQL-EXEC-HOSTNAME": "sql_exec_hostname",
                "SUMMARY-SERVICE-HOSTNAME": "summary_service_hostname",
                "QUERY-GATEWAY-HOSTNAME": "query_gateway_hostname",
                "PEPGENEX-TEAMID": "team_id",
                "RESTRICTED-PEPGENX-HOSTNAME": "restricted_pepgenx_hostname",
                "PEPGENEX-USERID": "user_id",
                "PEPGENEX-API-KEY": "pepgenx_api_key",
                "PEPGENEX-PROJECTID": "project_id",
            }

            # Fetch and override with Azure Key Vault secrets if they exist
            for secret_name, attr_name in secrets_to_fetch.items():
                try:
                    logger.info(f"Fetching {secret_name} from KeyVault")
                    secret_value = keyvault.get_secret(f"{ENV}secret_name")
                    setattr(self, attr_name, secret_value)
                except Exception as e:
                    logger.error(f"Failed to get {secret_name} from KeyVault: {str(e)}")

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
