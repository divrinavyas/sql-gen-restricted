import asyncio
import traceback

from fastapi import APIRouter, Depends
from fastapi import HTTPException

from app.models.query import QueryPayload, FinalResponse, NotFoundResponse, ErrorResponse
from app.routers import get_bearer_token, get_user_email
from app.services.query_service import execute_query_logic, get_warehouse_state, start_warehouse
from app.utils.logger import get_logger, transaction_context, user_context

router = APIRouter()

@router.post(
    "/api/v2/execute_query",
    response_model=FinalResponse,
    responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}}
)
async def execute_query(
    payload: QueryPayload,
    bearer_token: str = Depends(get_bearer_token),
    userid: str = Depends(get_user_email)
):
    logger = get_logger()
    logger.transaction_id = payload.conversation_id
    transaction_context.set(payload.conversation_id)
    user_context.set(userid)
    logger.info(f"Executing query : {payload.query}")
    message = "The server has encountered an issue. Please try again after some time or rephrase the query."
    try:
        # Run both tasks in parallel
        warehouse_task = asyncio.create_task(get_warehouse_state())
        query_task = asyncio.create_task(execute_query_logic(payload, bearer_token, userid, logger))

        # Wait for warehouse state to complete first
        state = await warehouse_task

        # If warehouse is not running, cancel query execution and return error
        if state is None or state!='RUNNING':
            query_task.cancel()  # Cancel query execution
            res = await start_warehouse()
            logger.info(f"{res['message']}")
            message = "For energy efficiency, our system automatically powers down when inactive. It's now restarting and will be ready in about 3 minutes."
            raise ValueError("Databricks warehouse is not in RUNNING state currently.")
        # If warehouse is running, wait for the query execution to complete
        response = await query_task
        return response
    except Exception as e:
        tb = traceback.format_exc()
        additional_tb = ''
        if len(e.args) > 1 and isinstance(e.args[1], str):
            additional_tb = e.args[1]
        full_traceback = f"{tb}\n{additional_tb}" if additional_tb else tb
        logger.debug(f"Pipeline execution failed, reason {e}. Traceback {full_traceback}")
        raise HTTPException(
            status_code=500,
            detail={"error": str(e),
                    "message": message,
                    "traceback": full_traceback}
        )
