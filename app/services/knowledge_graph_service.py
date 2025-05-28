from typing import Dict, Any
import os
import requests
from typing import List, Dict, Optional, Union
from urllib.parse import urljoin
from pydantic import BaseModel, Field

from app.services import get_ssl_cert_path
from app.utils.keyvault_init import get_settings
from app.utils.logger import get_logger

logger = get_logger()
ENV_MODE = os.getenv("ENV_MODE")


class Type(BaseModel):
    name: str


class Synonym(BaseModel):
    name: str


class Term(BaseModel):
    name: str
    type: Type
    synonyms: Optional[List[Synonym]] = None
    id: Optional[str] = None
    glossary_id: Optional[str] = None


logger = get_logger()


class KnowledgeGraphServiceError(Exception):
    """Custom exception for Knowledge Graph Service errors"""

    pass


class KnowledgeGraphService:
    def __init__(self, version: str = "v1"):
        """
        Initialize the Knowledge Graph Service client.

        Args:
            version (str): API version to use. Defaults to "v1".

        Raises:
            KnowledgeGraphServiceError: If the API base URL is not set in environment variables.
        """

        self.verify_certificate = True if ENV_MODE in ["prod", "dev"] else False
        settings = get_settings()
        self.base_url = settings.kg_hostname
        if not self.base_url:
            logger.error("KG_API_BASE_URL environment variable is not set")
            raise KnowledgeGraphServiceError(
                "KG_API_BASE_URL environment variable is not set"
            )

        self.version = version
        self.session = requests.Session()

    def is_service_available(self):
        """Check if the Knowledge Graph Service is reachable."""
        try:
            health_check_url = f"{self.base_url}/{self.version}/health"
            response = self.session.get(health_check_url, timeout=5)
            return response.status_code == 200
        except Exception:
            return False

    def _handle_response(self, response: requests.Response) -> Dict:
        """
        Handle API response and raise appropriate exceptions.

        Args:
            response (requests.Response): Response object from the API request.

        Returns:
            Dict: Parsed JSON response if successful.

        Raises:
            KnowledgeGraphServiceError: If the API returns an error.
        """
        try:
            if response.status_code == 204:
                return {}

            data = response.json()

            if response.status_code >= 400:
                error_message = data.get("message", "Unknown error occurred")
                logger.error(f" Knowledge Graph API Error: {error_message}")
                raise KnowledgeGraphServiceError(" Knowledge Graph API Error")

            return data
        except Exception:
            logger.error("Invalid JSON response from Knowledge Graph API")
            raise KnowledgeGraphServiceError(
                "Invalid JSON response from Knowledge Graph API"
            )


    def get_all_terms(
        self, terms: List[str], user_id: Optional[str] = None
    ) -> Any:
        """
        """

        params = {}
        if terms:
            params["search"] = terms
        params["source_glossary_panel"] = False

        headers = {
            "X-User-Email": user_id
        }

        try:
            v="v1"
            sent_url = urljoin(self.base_url, f"/api/{v}/tlm/terms")
            logger.info(f"from TLM: POST request sent to {sent_url} with params {params}")
            response = self.session.post(
                urljoin(self.base_url, f"/api/{v}/tlm/terms"),
                params=params,
                json=params,
                headers=headers,
                verify=get_ssl_cert_path()
            )
            data = self._handle_response(response)
            return data
        except Exception as e:
            logger.error(f"Failed to get term from Knowledge Graph: {str(e)}")
            raise KnowledgeGraphServiceError(f"Failed to get term from Knowledge Graph")

    def get_term(
        self, term_id: Optional[str] = None, user_id: Optional[str] = None
    ) -> Term:
        """
        Get a specific term by ID.

        Args:
            term_id (str, optional): Unique ID of the term.

        Returns:
            Term: The requested term.

        Raises:
            KnowledgeGraphServiceError: If the API request fails or neither ID is provided.
        """
        if not term_id:
            logger.error("term_id must be provided")
            raise KnowledgeGraphServiceError(
                "term_id must be provided"
            )

        params = {}
        if term_id:
            params["term_id"] = term_id

        headers = {
            "X-User-Email": user_id
        }


        try:
            sent_url = urljoin(self.base_url, f"api/{self.version}/tlm/terms/{term_id}")
            logger.info(f"from TLM: GET request sent to {sent_url} with params {params}")
            response = self.session.get(
                urljoin(self.base_url, f"api/{self.version}/tlm/terms/{term_id}"),
                headers=headers,
                verify=get_ssl_cert_path()
            )
            data = self._handle_response(response)
            return data
        except Exception as e:
            logger.error(f"Failed to get term from Knowledge Graph: {str(e)}")
            raise KnowledgeGraphServiceError(f"Failed to get term from Knowledge Graph")
