import asyncio
import traceback
import time
import requests
import aiohttp

from fastapi import APIRouter, Depends
from fastapi import HTTPException
from pydantic import BaseModel
from typing import Optional

from app.models.query import (
    QueryPayload,
    FinalResponse,
    NotFoundResponse,
    ErrorResponse,
)
from app.routers import get_bearer_token, get_user_email
from app.services.query_service import (
    execute_query_logic,
    get_warehouse_state,
    start_warehouse,
)
from app.utils.logger import get_logger, transaction_context, user_context
from app.utils.convert_df_to_records import convert_df_to_records
from app.utils.keyvault_secrets import get_settings

settings = get_settings()
router = APIRouter()

# Token exchange models
class TokenExchangeRequest(BaseModel):
    """Request model for token exchange endpoint."""
    okta_token: str

class TokenExchangeResponse(BaseModel):
    """Response model for token exchange endpoint."""
    microsoft_token: str


@router.post(
    "/api/v2/execute_query",
    response_model=FinalResponse,
    responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}},
)
async def execute_query(
    payload: QueryPayload,
    bearer_token: str = Depends(get_bearer_token),
    userid: str = Depends(get_user_email),
):
    start_time = time.time()
    logger = get_logger()
    logger.transaction_id = payload.conversation_id
    transaction_context.set(payload.conversation_id)
    user_context.set(userid)
    logger.info(f"Executing query : {payload.query}")
    message = "The server has encountered an issue. Please try again after some time or rephrase the query."
    try:
        # Exchange the bearer token for a Microsoft token
        microsoft_token = await exchange_token(bearer_token, logger)
        
        # If token exchange fails, continue with the original token
        if not microsoft_token:
            logger.warning("Token exchange failed, continuing with original bearer token")
            microsoft_token = bearer_token
            
        # Run both tasks in parallel
        warehouse_task = asyncio.create_task(get_warehouse_state())
        query_task = asyncio.create_task(
            execute_query_logic(payload, microsoft_token, userid, logger)
        )

        # Wait for warehouse state to complete first
        state = await warehouse_task

        # If warehouse is not running, cancel query execution and return error
        if state is None or state != "RUNNING":
            query_task.cancel()  # Cancel query execution
            res = await start_warehouse()
            logger.info(f"{res['message']}")
            message = "For energy efficiency, our system automatically powers down when inactive. It's now restarting and will be ready in about 3 minutes."
            raise ValueError("Databricks warehouse is not in RUNNING state currently.")
        # If warehouse is running, wait for the query execution to complete
        response = await query_task

        # Convert DataFrames in sql_outputs to records JSON if present
        if isinstance(response, dict) and "sql_outputs" in response:
            for sql_output in response["sql_outputs"]:
                if "queries" in sql_output:
                    for query in sql_output["queries"]:
                        if "response" in query:
                            query["response"] = convert_df_to_records(query["response"])
                            query["response"] = convert_df_to_records(query["response"])

        # Calculate total time taken and add to response
        total_time = time.time() - start_time

        # Log execution time
        logger.info(f"Query execution completed in {total_time:.2f} seconds")

        logger.debug(f"Final Response: {response}")

        # Create a new FinalResponse object with the time_taken field updated
        if isinstance(response, dict):
            # If response is already a dict, update it directly
            if "time_taken" not in response:
                response["time_taken"] = {}
            response["time_taken"]["total_time_taken"] = round(total_time, 2)
            # Convert back to FinalResponse model if needed
            if not isinstance(response, FinalResponse):
                response = FinalResponse(**response)
        else:
            # If response is a Pydantic model, create a new one with updated values
            response_dict = response.dict() if hasattr(response, "dict") else {}
            if "time_taken" not in response_dict:
                response_dict["time_taken"] = {}
            response_dict["time_taken"]["total_time_taken"] = round(total_time, 2)
            response = FinalResponse(**response_dict)
        logger.info(f"Execution timings : {response.time_taken}")
        return response
    except Exception as e:
        tb = traceback.format_exc()
        additional_tb = ""
        if len(e.args) > 1 and isinstance(e.args[1], str):
            additional_tb = e.args[1]
        full_traceback = f"{tb}\n{additional_tb}" if additional_tb else tb
        logger.debug(
            f"Pipeline execution failed, reason {e}. Traceback {full_traceback}"
        )

        # Calculate time taken for error reporting
        total_time = time.time() - start_time
        logger.info(f"Query execution failed after {total_time:.2f} seconds")

        raise HTTPException(
            status_code=500,
            detail={
                "error": str(e),
                "message": message,
                "traceback": full_traceback,
                "time_taken": round(total_time, 2),
            },
        ) from e

async def exchange_token(bearer_token: str, logger):
    """
    Exchanges an Okta bearer token for a Microsoft token using the SQL-Exec service.
    
    Args:
        bearer_token: The Okta token to exchange
        logger: Logger instance for logging
        
    Returns:
        str: The Microsoft token for Databricks authentication
    """
    try:
        logger.info("Initiating token exchange with SQL-Exec service")
        sql_exec_host = settings.sql_exec_hostname
        # sql_exec_host = "http://localhost:6166"
        exchange_token_url = f"{sql_exec_host}/api/v1/exchange_token"
        
        payload = {
            "okta_token": bearer_token
        }
        
        from app.services import get_ssl_context
        ssl_context = get_ssl_context()
        
        async with aiohttp.ClientSession() as session:
            async with session.post(
                exchange_token_url, 
                json=payload,
                ssl=ssl_context
            ) as response:
                if response.status != 200:
                    logger.error(f"Token exchange failed with status {response.status}")
                    error_detail = await response.text()
                    logger.error(f"Error details: {error_detail}")
                    return None
                
                response_data = await response.json()
                microsoft_token = response_data.get("microsoft_token", "")
                logger.info("Token exchange completed successfully")
                return microsoft_token
    except Exception as e:
        logger.error(f"Error during token exchange: {str(e)}")
        logger.error(traceback.format_exc())
        return None
