from fastapi import APIRouter, HTTPException, Header, Depends, Path
from app.routers import get_bearer_token, get_user_email
from app.models.query import QueryPayload, FinalResponse, NotFoundResponse, ErrorResponse
from app.services.query_service import execute_query_logic
router = APIRouter()

@router.post(
    "/api/v2/execute_query", 
    response_model=FinalResponse, responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}}
    )
async def execute_query(payload: QueryPayload, bearer_token: str = Depends(get_bearer_token),userid: str = Depends(get_user_email)):
    try:
        
        response = await execute_query_logic(payload, bearer_token, userid)
        return response
    except Exception as e:
        if e:
            raise e
        raise HTTPException(status_code=500, detail=str(e))
