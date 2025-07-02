from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field


# Input payload for /process_query
class QueryPayload(BaseModel):
    query: str
    chat_title: str
    conversation_id: str
    message_id: str
    show_summary: bool = False
    is_test_suite: bool = False
    schema_name: Optional[str] = ""


class ErrorResponse(BaseModel):
    error: str = "Invalid request"
    message: str = "Error message"


class NotFoundResponse(BaseModel):
    error: str = "Not Found"
    message: str = "Resource not found"


class QAResponseData(BaseModel):
    message_id: str
    question: str
    framed_question: Optional[str] = None
    intent: Optional[str] = None
    glossary: Optional[List[dict]] = Field(default_factory=list)
    answer: Optional[str] = None
    dashboards: Optional[List[dict]] = Field(default_factory=list)
    total_dashboards: int = 0


class QAResponse(BaseModel):
    status: str
    data: QAResponseData


class SQLExecData(BaseModel):
    data: List[List[int]]


class SummaryResponse(BaseModel):
    response: Optional[dict] = None


class SQLQueryResult(BaseModel):
    user_query: str
    sql_query: str
    response: Optional[Union[Dict, List, None]] = None  # Made more flexible
    assumptions: Optional[Dict] = Field(default_factory=dict)
    status: Optional[str] = None  # Added status field
    error: Optional[str] = None  # Added error field


class SQLOutput(BaseModel):
    sub_master: str
    queries: List[SQLQueryResult] = Field(default_factory=list)


class ChartMetadata(BaseModel):
    type: str  # e.g., 'bar', 'line', 'pie', etc.
    data: dict  # chart.js/recharts compatible data
    options: Optional[dict] = None
    title: Optional[str] = None
    description: Optional[str] = None


class FinalResponse(BaseModel):
    backend_response: QAResponse
    sql_outputs: Optional[list] = Field(default_factory=list)
    summary_response: Optional[dict] = Field(
        default_factory=dict
    )
    #charts: Optional[list[ChartMetadata]] = Field(default_factory=list)
    time_taken: Optional[dict] = Field(default_factory=dict)
