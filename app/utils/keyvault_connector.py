from typing import List, Dict, Any
from azure.identity import ClientSecretCredential
from azure.keyvault.secrets import SecretClient
from app.utils.logger import get_logger

logger = get_logger()


class KeyvaultConnector:
    def __init__(self, vault_url: str, tenant_id: str, client_id: str, client_secret: str):
        """
        Initializes the Keyvault client using Azure credentials.

        This method sets up a connection to the Azure Key Vault by creating a `ClientSecretCredential`
        with the provided tenant ID, client ID, and client secret. It then initializes the `SecretClient`
        with the vault URL and the created credentials.

        :raises azure.core.exceptions.ClientAuthenticationError: If the credentials are invalid or authentication fails.
        """
        credential = ClientSecretCredential(
            tenant_id=tenant_id, client_id=client_id, client_secret=client_secret
        )
        self.client = SecretClient(vault_url=vault_url, credential=credential)
        logger.debug("Keyvault Client initialized")

    def get_secret(self, secret_name: str) -> str:
        """
        Retrieves a single secret from Azure Key Vault.

        :param secret_name: The name of the secret to retrieve
        :type secret_name: str
        :return: The secret value
        :rtype: str
        """
        logger.debug(f"Retrieving secret from Azure Key Vault: {secret_name}")
        try:
            value = self.client.get_secret(secret_name).value
            logger.debug("Secret retrieved successfully")
            return value
        except Exception as e:
            logger.error(f"Failed to retrieve secret {secret_name}: {str(e)}")
            raise

    def get_secrets(self, key_list: List[str]) -> List[Dict[str, Any]]:
        """
        Retrieves the values of multiple secrets from Azure Key Vault.

        This method iterates through a list of keys and fetches their corresponding secret values from
        Azure Key Vault. If an error occurs while retrieving a secret, an empty string is appended for
        that key, and the error is logged.

        :param key_list: A list of keys for which secret values need to be retrieved from Azure Key Vault.
        :type key_list: List[str]
        :return: A list of dictionaries, each containing the key and its corresponding secret value.
                If an error occurs, the value will be an empty string.
        :rtype: List[Dict[str, Any]]
        :raises Exception: If there is an issue retrieving a secret from the Azure Key Vault.
        """
        logger.debug("Retrieving key value from Azure Key Vault for list of keys")

        # CockpitGPT API Connection Details
        keyvalues = []
        for key in key_list:
            try:
                logger.debug(f"Key Name: {key}")
                value = self.client.get_secret(key).value
                keyvalues.append({"key": key, "value": value})
            except Exception as e:
                logger.error(
                    f"Exception while retrieving secret from keyvault for key: {key}"
                )
                logger.error(str(e))
                keyvalues.append({"key": key, "value": ""})
                continue

        logger.debug("All key values retrieved from the keyvault.")
        return keyvalues

    def fetch_secrets(self, key_list):
        """
        Fetches and organizes secrets from Azure Key Vault.

        This method retrieves the secret values for a list of keys from Azure Key Vault using the `get_secrets` method.
        It then organizes these secrets into a dictionary where the keys are the secret names and the values are
        the corresponding secret values.

        :param key_list: A list of key names for which secret values need to be retrieved from Azure Key Vault.
        :type key_list: List[str]
        :return: A dictionary mapping each key name to its corresponding secret value. If a key retrieval fails,
                its value in the dictionary will be an empty string.
        :rtype: Dict[str, Any]
        :raises Exception: If there is an issue retrieving secrets from Azure Key Vault, which is handled by the
                        `get_secrets` method.
        """
        value_list = self.get_secrets(key_list)
        secrets = {item["key"]: item["value"] for item in value_list}
        return secrets
