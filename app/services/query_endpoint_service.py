import httpx
from fastapi import HTTPException

from app.utils.keyvault_secrets import get_settings
from app.utils.logger import get_logger

logger = get_logger()


class QueryEndpointService:
 
    def __init__(self, bearer_token):
        logger.info("Project Services initiated")
        settings = get_settings()
        self.bearer_token = bearer_token
        self.GATEWAY_SERVICE_URL = settings.query_gateway_hostname
    
    # Function to call Gateway service
    @staticmethod
    async def call_gateway_service(self, query: str, ):
        headers = {
            "Authorization": f"Bearer {self.bearer_token}",
            "Content-Type": "application/json"
        }
        payload = {"query": query}
        
        async with httpx.AsyncClient() as client:
            response = await client.post(self.GATEWAY_SERVICE_URL, json=payload, headers=headers)
            
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Gateway service returned an error: {response.text}"
            )
        
        return response.json()