import asyncio
import time
import traceback

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from uuid import uuid4 as uuid
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel


from app.controller.query_controller import QueryExecutionPipeline
from app.models.query import (
    ErrorResponse,
    FinalResponse,
    NotFoundResponse,
    QueryPayload,
)
from app.routers import get_bearer_token, get_user_email
from app.services.response_review_service import get_response_review_service, is_response_review_enabled
from app.utils.convert_df_to_records import convert_df_to_records
from app.utils.keyvault_secrets import get_settings
from app.utils.logger import get_logger, transaction_context, user_context
from app.utils.warehouse import send_simple_query

settings = get_settings()
router = APIRouter()

@router.post(
    "/api/v2/execute_query",
    response_model=FinalResponse,
    responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}},
)
async def execute_query(
    payload: QueryPayload,
    background_tasks: BackgroundTasks,
    bearer_token: str = Depends(get_bearer_token),
    userid: str = Depends(get_user_email),
):
    start_time = time.time()
    logger = get_logger()
    logger.transaction_id = payload.conversation_id
    transaction_context.set(payload.conversation_id)
    payload.message_id = str(payload.message_id or uuid())
    user_context.set(userid)
    logger.info(f"Executing query : {payload.query}")
    message = "The server has encountered an issue. Please try again after some time or rephrase the query."
    try:
        # Run both tasks in parallel
        warehouse_task = asyncio.create_task(
            send_simple_query(
                conversation_id=payload.conversation_id,
                user_id=userid,
                logger=logger,
            )
        )
        pipeline = QueryExecutionPipeline(user_email=userid, auth_token=bearer_token, payload=payload, logger=logger)
        query_task = asyncio.create_task(pipeline.execute())

        # Wait for warehouse state to complete first
        await warehouse_task

        # If warehouse is running, wait for the query execution to complete
        response = await query_task

        # Convert DataFrames in sql_outputs to records JSON if present
        if response.sql_outputs:
            for sql_output in response.sql_outputs:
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
            response_dict = response.model_dump() if hasattr(response, "dict") else {}
            if "time_taken" not in response_dict:
                response_dict["time_taken"] = {}
            response_dict["time_taken"]["total_time_taken"] = round(total_time, 2)
            response = FinalResponse(**response_dict)
        logger.info(f"Execution timings : {response.time_taken}")

        # Add background task for response review if enabled
        if is_response_review_enabled():
            try:
                review_service = get_response_review_service(bearer_token)
                background_tasks.add_task(
                    review_service.review_response,
                    response=response,
                    original_query=payload.query,
                    user_email=userid,
                    conversation_id=payload.conversation_id,
                    bearer_token=bearer_token,
                )
                logger.debug(f"Background review task added for conversation {payload.conversation_id}")
            except Exception as review_error:
                # Log error but don't fail the main query flow
                logger.warning(f"Failed to add background review task: {str(review_error)}")

        return response
    except Exception as e:
        tb = traceback.format_exc()
        additional_tb = ""
        if len(e.args) > 1 and isinstance(e.args[1], str):
            additional_tb = e.args[1]
        full_traceback = f"{tb}\n{additional_tb}" if additional_tb else tb
        logger.debug(f"Pipeline execution failed, reason {e}. Traceback {full_traceback}")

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
