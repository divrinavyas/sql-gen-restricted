from typing import List, Any, Optional, Union, Dict
from pydantic import BaseModel

# Input payload for /process_query
class QueryPayload(BaseModel):
    query: str
    chat_title: str
    conversation_id: str
    message_id: str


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
    glossary: Optional[List[dict]] = []
    answer: Optional[str]
    dashboards: Optional[List[dict]]
    total_dashboards: int = 0

class QAResponse(BaseModel):
    status: str
    data: QAResponseData

class SQLExecData(BaseModel):
    data: List[List[int]]


class SummaryResponse(BaseModel):
    response: Optional[str] = None


class SQLQueryResult(BaseModel):
    user_query: str
    sql_query: str
    response: Dict
    assumptions: Optional[Dict] = {}

class SQLOutput(BaseModel):
    sub_master: str
    queries: List[SQLQueryResult]
    
class FinalResponse(BaseModel):
    backend_response: QAResponse
    sql_outputs: Optional[List[SQLOutput]] = []
    summary_response: Optional[Union[SummaryResponse, dict]] = {}
    time_taken: Optional[dict] = {}

