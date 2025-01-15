import asyncio
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional

from azure.storage.blob import (BlobServiceClient,
                                BlobClient,
                                generate_blob_sas,
                                BlobSasPermissions)
from dotenv import load_dotenv

from app.utils.keyvault_secrets import get_settings
from app.utils.logger import get_logger

logger = get_logger()

load_dotenv()


class Prefix(Enum):
    SNAPSHOT = "snapshot"
    TWB = "twb"
    XLSX_INPUT = "xlsx/input"
    XLSX_OUTPUT = "xlsx/output"
    TDS = "tds"
    HYPER = "hyper"
    GLOSSARY = "glossary"
    THUMBNAIL = "tableau_thumbnails"


class AzureBlobStorage:
    def __init__(self):
        """Initializing AzureBlobStorage
        """        
        settings = get_settings()
        self.account_name = settings.blob_account
        self.container_name = settings.container_name
        self.account_key = settings.blob_account_key
        self.expiry_time_minutes = int(settings.sas_token_expiry)
        self.blob_service_client = None

    async def _initialize_client(self):
        """Initialize Blob Service Client
        """        
        self.blob_service_client = BlobServiceClient(
            account_url=f"https://{self.account_name}.blob.core.windows.net",
            credential=self.account_key
        )

    async def create_sas_url(self, blob_name):
        """Generate a SAS URL for a blob with a configurable expiry time.

        :param blob_name: The name of the blob
        :type blob_name: str
        :return:  SAS URL for the blob
        :rtype: str
        """        
        if not self.blob_service_client:
            await self._initialize_client()

        sas_token = generate_blob_sas(
            account_name=self.account_name,
            container_name=self.container_name,
            blob_name=blob_name,
            account_key=self.account_key,
            permission=BlobSasPermissions(read=True, write=True, delete=True),
            expiry=datetime.utcnow() + timedelta(minutes=self.expiry_time_minutes)
        )
        sas_url = f"https://{self.account_name}.blob.core.windows.net/{self.container_name}/{blob_name}?{sas_token}"
        logger.debug(f"SAS URL generated")
        return sas_url

    async def upload_file(self, folder_name, blob_name, data):
        """Upload a blob to Azure Blob Storage.

        :param folder_name: folder name, prefix to define the blob type
        :type folder_name: str
        :param blob_name: The name of the blob
        :type blob_name: str
        :param data: The data to upload
        :type data: bytes
        :return: blob client ur
        :rtype: str
        """         
        name = f"{folder_name}/{blob_name}"
        try:
            if not self.blob_service_client:
                await self._initialize_client()

            sas_url = await self.create_sas_url(name)
            blob_client = BlobClient.from_blob_url(sas_url)

            loop = asyncio.get_event_loop()

            # Check if blob exists
            exists = await loop.run_in_executor(None, blob_client.exists)
            if exists:
                logger.info(f"Blob {name} already exists, this will get replaced")
                await loop.run_in_executor(None, blob_client.delete_blob)

            # Upload blob
            await loop.run_in_executor(None, blob_client.upload_blob, data)
            logger.info(f"Blob {name} uploaded successfully.")
            return blob_client.url
        except Exception as e:
            logger.error(f"Error uploading blob {name}: {e}")
            raise

    async def download_file(self, folder_name, blob_name: Optional[str] = None):
        
        """
        Download a blob from Azure Blob Storage.
        :param folder_name: folder name, prefix to define the blob type
        :param blob_name: The name of the blob
        :return: The downloaded data
        """

        name = f"{folder_name}/{blob_name}"

        try:
            if not self.blob_service_client:
                await self._initialize_client()

            sas_url = await self.create_sas_url(name)
            blob_client = BlobClient.from_blob_url(sas_url)
            # Check if blob exists
            loop = asyncio.get_event_loop()
            exists = await loop.run_in_executor(None, blob_client.exists)
            if not exists:
                logger.info(f"Blob {name} doesn't exist")
                return None
            download_stream = await loop.run_in_executor(None, blob_client.download_blob)
            data = await loop.run_in_executor(None, download_stream.readall)
            logger.info(f"Blob {name} downloaded successfully.")
            return data
        except Exception as e:
            logger.error(f"Error downloading blob {name}: {e}")
            raise

    async def delete_file(self, folder_name, blob_name):
        """
        Delete a blob from Azure Blob Storage.
        :param folder_name: folder name, prefix to define the blob type
        :param blob_name: The name of the blob
        """
        name = f"{folder_name}/{blob_name}"
        try:
            if not self.blob_service_client:
                await self._initialize_client()
            sas_url = await self.create_sas_url(name)
            blob_client = BlobClient.from_blob_url(sas_url)

            loop = asyncio.get_event_loop()

            # Check if blob exists and delete
            exists = await loop.run_in_executor(None, blob_client.exists)
            if exists:
                await loop.run_in_executor(None, blob_client.delete_blob)
                logger.info(f"Blob {name} deleted successfully.")
            else:
                logger.info(f"Blob {name} does not exist.")
        except Exception as e:
            logger.error(f"Error deleting blob {name}: {e}")
            raise

    async def list_file(self):
        """
        List all blobs in the container.

        :return: List of blob names
        """
        try:
            if not self.blob_service_client:
                await self._initialize_client()

            container_client = self.blob_service_client.get_container_client(self.container_name)

            loop = asyncio.get_event_loop()

            blobs = await loop.run_in_executor(None, list, container_client.list_blobs())
            blobs_list = [blob.name for blob in blobs]
            logger.info(f"Retrieved list of blobs.")
            return blobs_list
        except Exception as e:
            logger.error(f"Error listing blobs: {e}")
            raise
