import traceback
import uuid
from time import time
from io import BytesIO
import pandas as pd
from fastapi import APIRouter, Depends, BackgroundTasks
from fastapi import File, UploadFile, HTTPException

from app.models.query import QueryPayload, FinalResponse, NotFoundResponse, ErrorResponse
from app.routers import get_bearer_token, get_user_email
# from app.services.blob_storage_service import Prefix, AzureBlobStorage
from app.services.sdvs_service import SDVS
from app.utils.logger import get_logger
import uuid


router = APIRouter()
sdvs = SDVS()
@router.get(
    "/api/v2/sdvs", 
     responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}}
    )
async def sdvs_service(bearer_token: str = Depends(get_bearer_token), userid: str = Depends(get_user_email)):

    logger = get_logger()
    try:
        logger.info({
            "before_data": {
                "service_name": "GET v2/sdvs",
                "action_type": "SDVS Service initiated",
                "received_input": userid
            },
            "after_data":{
            }            
        })
        response = await sdvs.sdvs_logic(bearer_token, userid, logger)
        logger.info({
            "before_data": {
                "service_name": "GET v2/sdvs",
                "action_type": "SDVS Service response",
                "received_input": userid
            },
            "after_data":{
                "response": response
            }            
        })
        return response
    
    except Exception as e:
        # Log the error for debugging
        error_trace = traceback.format_exc()
        logger.error(str({
            "before_data": {
                "service_name": "GET v2/sdvs",
                "action_type": "SDVS Service response",
                "received_input": userid
            },
            "after_data":{
                "error": f"Error in background processing: {str(e)}\n{error_trace}"
            }            
        }))
        raise HTTPException(status_code=500, detail=f"Error in background processing: {str(e)}\n{error_trace}")
