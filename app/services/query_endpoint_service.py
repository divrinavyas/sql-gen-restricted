 
from app.utils.logger import get_logger
import httpx
import os
from fastapi import HTTPException

 
logger = get_logger()
 
class Query_Endpoint_Service:
 
    def __init__(self): 
        logger.info("Project Services initiated")
    
    # Function to call Gateway service
    async def call_gateway_service(query: str, OKTA_APP_TOKEN, GATEWAY_SERVICE_URL):
        headers = {
            "Authorization": f"Bearer {OKTA_APP_TOKEN}",
            "Content-Type": "application/json"
        }
        payload = {"query": query}
        
        async with httpx.AsyncClient() as client:
            response = await client.post(GATEWAY_SERVICE_URL, json=payload, headers=headers)
            
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Gateway service returned an error: {response.text}"
            )
        
        return response.json()