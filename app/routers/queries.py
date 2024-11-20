from fastapi import APIRouter, HTTPException, Header
from app.models.query import QueryPayload, FinalResponse, NotFoundResponse, ErrorResponse
from app.services.query_service import execute_query_logic
router = APIRouter()

@router.post(
    "/api/{v}/execute_query", 
    response_model=FinalResponse, responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}}
    )
async def execute_query(payload: QueryPayload, x_user_email: str = Header(...)):
    try:
        response = await execute_query_logic(payload, x_user_email)
        return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
