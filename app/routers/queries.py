import traceback
import uuid
from io import BytesIO
from time import time

import pandas as pd
from fastapi import APIRouter, Depends, BackgroundTasks
from fastapi import File, UploadFile, HTTPException

from app.models.query import QueryPayload, FinalResponse, NotFoundResponse, ErrorResponse
from app.routers import get_bearer_token, get_user_email
from app.services.query_service import execute_query_logic
from app.utils.logger import get_logger, transaction_context, user_context

router = APIRouter()
logger = get_logger()


@router.post(
    "/api/v2/execute_query", 
    response_model=FinalResponse, responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}}
    )
async def execute_query(payload: QueryPayload, bearer_token: str = Depends(get_bearer_token),userid: str = Depends(get_user_email)):
    transaction_context.set(payload.conversation_id)
    user_context.set(userid)
    logger.info(f"Executing query : {payload.query}")
    try:
        response = await execute_query_logic(payload, bearer_token, userid)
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
                    "message": "The server has encountered an issue. Please try again after some time or rephrase the query."})