import os
from typing import List, Dict, Any
from azure.identity import ClientSecretCredential
from azure.keyvault.secrets import SecretClient
from dotenv import load_dotenv

load_dotenv()

azure_keyvault_uri = os.getenv("AZURE_KEY_VAULT_URI")
tenant_id = os.getenv("TENANT_ID")
client_id = os.getenv("CLIENT_ID")
client_secret = os.getenv("CLIENT_SECRET")



class KeyvaultConnector:
    def __init__(self):
        credential = ClientSecretCredential(
            tenant_id=tenant_id, client_id=client_id, client_secret=client_secret
        )
        self.client = SecretClient(vault_url=azure_keyvault_uri, credential=credential)

    def get_secrets(self, key_list: List[str]) -> List[Dict[str, Any]]:
        keyvalues = []
        for key in key_list:
            try:
                value = self.client.get_secret(key).value
                keyvalues.append({"key": key, "value": value})
            except Exception as e:
                keyvalues.append({"key": key, "value": ""})
                continue
        return keyvalues

    def get_secret(self, key: str) -> Any:
        value = ""
        try:
            value = self.client.get_secret(key).value
        except Exception as e:
            print("e: ", e)

        return value

    def fetch_secrets(self, key_list):
        value_list = self.get_secrets(key_list)
        secrets = {item['key']: item['value'] for item in value_list}
        return secrets
