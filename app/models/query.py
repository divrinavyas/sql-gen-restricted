from pydantic import BaseModel, Field, root_validator
from typing import List, Any, Optional
from fastapi import HTTPException


# Input payload for /process_query
class QueryPayload(BaseModel):
    user_query: str
    chat_title: Optional[str]
    conversationid: Optional[str]
    userid: Optional[str]
    start: Optional[int]
    limit: Optional[int]
    message_id: Optional[str]

class GatewayResponse(BaseModel):
    dashboards_data: dict
    summary: str
    sql_queries: list[str]


class ErrorResponse(BaseModel):
    error: str = "Invalid request"
    message: str = "Error message"


class NotFoundResponse(BaseModel):
    error: str = "Not Found"
    message: str = "Resource not found"

class SQLQueryRequest(BaseModel):
    sql_query: str


class SummaryRequest(BaseModel):
    prompt: str
    deployement_id: Optional[str]
    temperature: int
    max_tokens: int 
    top_p: str
    frequency_penalty: int 
    presence_penalty: int
