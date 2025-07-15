import aiohttp

from app.services import get_ssl_context
from app.utils.keyvault_secrets import get_settings
from app.utils.timed_request import timed_request

settings = get_settings()

WAREHOUSE_STATE_POLL_API = settings.sql_exec_hostname + "/api/get_warehouse_state"
WAREHOUSE_START_API = settings.sql_exec_hostname + "/api/start_warehouse"
SQL_EXEC_API_URL = settings.sql_exec_hostname + "/api/v2/query"


async def get_warehouse_state():
    ssl_context = get_ssl_context()
    async with aiohttp.ClientSession() as session:
        async with session.get(WAREHOUSE_STATE_POLL_API, ssl=ssl_context) as response:
            result = await response.json()
            if result["code"] == 200:
                return result["data"]


async def start_warehouse():
    ssl_context = get_ssl_context()
    async with aiohttp.ClientSession() as session:
        async with session.get(WAREHOUSE_START_API, ssl=ssl_context) as response:
            result = await response.json()
            if result["code"] == 200:
                return {"state": "success", "message": result["message"]}
            else:
                return {"state": "failed", "message": result["message"]}


async def send_simple_query(
    conversation_id=None, user_id=None, logger=None, sql="SELECT 1"
):
    """
    Send a simple SQL query to the warehouse.

    Args:
        sql (str): The SQL query to execute. Defaults to "SELECT 1".
        conversation_id (str): The conversation ID for tracking.
        user_id (str): The user ID for tracking.
        auth_token (str): The authorization token for the request.
        logger: Logger instance for logging.

    Returns:
        dict: The response from the SQL execution API.
    """
    try:
        auth_token = settings.databricks_access_token
        sql_response = await timed_request(
            method="POST",
            url=SQL_EXEC_API_URL,
            payload={
                "sql_query": sql,
                "conversation_id": conversation_id,
                "user_id": user_id,
                "is_sdvs": False,
            },
            headers={"x-authorization-token": auth_token},
            logger=logger,
        )

        if logger:
            logger.info(
                f"Simple query '{sql}' executed successfully. Response: {sql_response}"
            )

        return sql_response
    except Exception as e:
        if logger:
            logger.error(f"Error executing simple query '{sql}': {str(e)}")
        return {"error": str(e), "code": 500}
