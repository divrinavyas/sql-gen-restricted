from pydantic import BaseModel, Field, root_validator
from typing import List, Any, Optional
from fastapi import HTTPException

# Input payload for /process_query
class QueryPayload(BaseModel):
    query: str
    chat_title: Optional[str]
    conversation_id: Optional[str]
    message_id: Optional[str]

class BackendQueryResponse(BaseModel):
    status: str
    message_id: str
    question: str
    framed_question: str
    intent: Optional[str] = None
    terms: Optional[List[str]] = []
    glossary: Optional[List[dict]] = []
    answer: Optional[str] = None
    dashboards: Optional[List[dict]] = []
    total_dashboards: int = 0
    sql_query: Optional[dict] = {}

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
