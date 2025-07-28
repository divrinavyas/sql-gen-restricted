from azure.identity import ClientSecretCredential
from azure.keyvault.secrets import SecretClient

from app.utils.logger import get_logger

logger = get_logger()


class KeyvaultConnector:
    def __init__(self, vault_url: str, tenant_id: str, client_id: str, client_secret: str):
        credential = ClientSecretCredential(tenant_id=tenant_id, client_id=client_id, client_secret=client_secret)
        self.client = SecretClient(vault_url=vault_url, credential=credential)
        logger.debug("Keyvault Client initialized")

    def get_secret(self, secret_name: str) -> str:
        try:
            value = self.client.get_secret(secret_name).value
            return value
        except Exception as e:
            logger.error(f"Failed to retrieve secret {secret_name}: {str(e)}")
            raise
