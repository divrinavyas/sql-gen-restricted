from pydantic import BaseModel, Field, root_validator
from typing import List, Any, Optional, Union
from fastapi import HTTPException

# Input payload for /process_query
class QueryPayload(BaseModel):
    query: str
    chat_title: str
    conversation_id: str
    message_id: str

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


class QAResponseData(BaseModel):
    message_id: str
    question: str
    framed_question: Optional[str]
    intent: Optional[str] = None
    terms: Optional[List[str]] = []
    glossary: Optional[List[dict]] = []
    answer: Optional[str]
    dashboards: Optional[List[dict]]
    total_dashboards: int = 0
    sql_query: Optional[Union[dict, list]] = []

class QAResponse(BaseModel):
    status: str
    data: QAResponseData

class SQLExecData(BaseModel):
    data: List[List[int]]

class SQLExecResponse(BaseModel):
    code: str
    status: str
    message: str
    data: SQLExecData

class SummaryUsage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int

class SummaryResponse(BaseModel):
    response: Optional[str] = None
    deployment_id: Optional[str] = None
    usage: Optional[SummaryUsage] = None
    status: Optional[str] = None

class SQLOutput(BaseModel):
    user_query: str
    sql_query: str
    response: Optional[float] = None

class TimeTaken(BaseModel):
    backend_api_time: float
    sql_exec_time: Optional[float]
    summary_api_time: Optional[float]

class FinalResponse(BaseModel):
    backend_response: QAResponse
    sql_outputs: Optional[List[SQLOutput]] = []
    summary_response: Optional[SummaryResponse] = {}
    time_taken: TimeTaken