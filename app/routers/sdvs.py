import traceback
from time import time
from fastapi import APIRouter, Depends
from fastapi import  HTTPException
from app.models.query import NotFoundResponse, ErrorResponse
from app.routers import get_bearer_token, get_user_email
from app.services.sdvs_service import SDVS
from app.utils.logger import get_logger
from app.utils import constants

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
                "service_name": constants.SDVS_GET,
                "action_type": "SDVS Service initiated",
                "received_input": userid
            },
            "after_data":{
            }            
        })
        response = await sdvs.sdvs_logic(bearer_token, userid, logger)
        logger.info({
            "before_data": {
                "service_name": constants.SDVS_GET,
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
                "service_name": constants.SDVS_GET,
                "action_type": "SDVS Service response",
                "received_input": userid
            },
            "after_data":{
                "error": f"Error in background processing: {str(e)}\n{error_trace}"
            }            
        }))
        raise HTTPException(status_code=500, detail=f"Error in background processing: {str(e)}\n{error_trace}")
