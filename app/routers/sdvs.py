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

router = APIRouter()
sdvs = SDVS()
@router.get(
    "/api/v2/sdvs", 
     responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}}
    )
async def sdvs_service( bearer_token: str = Depends(get_bearer_token),userid: str = Depends(get_user_email)):
    response = await sdvs.sdvs_logic( bearer_token, userid)
    return response

