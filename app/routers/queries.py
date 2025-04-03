import asyncio
import traceback
import time

from fastapi import APIRouter, Depends
from fastapi import HTTPException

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

router = APIRouter()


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
        # Run both tasks in parallel
        warehouse_task = asyncio.create_task(get_warehouse_state())
        query_task = asyncio.create_task(
            execute_query_logic(payload, bearer_token, userid, logger)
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

        # Calculate total time taken and add to response
        total_time = time.time() - start_time

        # Ensure response is a dictionary for consistent handling
        if not isinstance(response, dict):
            response = response.__dict__ if hasattr(response, "__dict__") else {}

        if "time_taken" not in response:
            response["time_taken"] = {}
        response["time_taken"]["total_time_taken"] = round(total_time, 2)

        logger.info(f"Query execution completed in {total_time:.2f} seconds")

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

        # Even for errors, calculate time taken
        total_time = time.time() - start_time
        logger.info(f"Query execution failed after {total_time:.2f} seconds")

        raise HTTPException(
            status_code=500,
            detail={
                "error": str(e),
                "message": message,
                "traceback": full_traceback,
                "time_taken": {"total_time_taken": round(total_time, 2)},
            },
        )
