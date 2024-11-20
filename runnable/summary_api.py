from fastapi import APIRouter
from app.models.query import SummaryRequest
from app.utils.keyvault_init import azure_keyvault_connector
from app.utils.keyvault_secrets import EnvironmentVariables
from app.utils.logger import get_logger
import os
import urllib.parse
from fastapi.responses import RedirectResponse


logger = get_logger()

router = APIRouter(
    tags=["Query"]
)

# Fetch API URLs from Key Vault
secrets = azure_keyvault_connector.fetch_secrets([EnvironmentVariables.SUMMARY_SERVICE_HOSTNAME])

# Extract secrets into variables
SUMMARY_API_URL = secrets.get(EnvironmentVariables.SUMMARY_SERVICE_HOSTNAME) if secrets.get(EnvironmentVariables.SUMMARY_SERVICE_HOSTNAME) else os.getenv('SQL_EXEC_API_URL')

@router.post("/external_summary_query")
async def redirect_to_summary_api(request: SummaryRequest):
    print('the payload is request', request)
    payload = request.dict()
    # Encode the payload into the URL query parameters
    query_params = urllib.parse.urlencode(payload)
    print('the summary api url is ', SUMMARY_API_URL)
    redirect_url = f"{SUMMARY_API_URL}/api/v1/query?{query_params}"

    return RedirectResponse(url=redirect_url)
