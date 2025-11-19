from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field


# Input payload for /process_query
class QueryPayload(BaseModel):
    query: str
    chat_title: str
    conversation_id: str
    message_id: str
    show_summary: bool = True
    is_test_suite: bool = False
    schema_name: Optional[str] = "sem_glbl_fincl_cpgpt_dev"


class ErrorResponse(BaseModel):
    error: str = "Invalid request"
    message: str = "Error message"


class NotFoundResponse(BaseModel):
    error: str = "Not Found"
    message: str = "Resource not found"


class BackendData(BaseModel):
    message_id: str
    question: str
    framed_question: str
    intent: str
    scenario: Optional[str] = None
    report_type: Optional[str] = None
    sort_on: Optional[list] = []
    terms: Optional[list] = []
    glossary: list = []
    dashboard_preamble: str = None
    answer: str = None
    dashboards: list = []
    response_type: Optional[str] = None
    total_dashboards: int = 0
    terms_and_types: Optional[dict] = {}
    terms_missing_in_glossary: Optional[list] = []
    narrative_summary: Optional[bool] = False
    sql_query: Optional[dict] = {}
    exec_time: Optional[dict] = {}
    error: Optional[str] = None

    @classmethod
    def fallback_token_error(
        cls,
        message_id: str,
        query: str,
        exec_time: Optional[dict],
        error_message: str = "Token exchange failed",
    ) -> "BackendData":
        return cls(
            message_id=message_id,
            question=query,
            framed_question=query,
            intent="authentication_error",
            dashboard_preamble=(
                "I apologize, but I'm currently unable to access the database due to authentication issues. Please try again later or contact support if the problem persists."
            ),
            glossary=[],
            dashboards=[],
            total_dashboards=0,
            exec_time=exec_time or {},
            error=error_message,
        )


class BackendResponse(BaseModel):
    status: str
    data: BackendData

    @classmethod
    def fallback_token_error(
        cls,
        message_id: str,
        query: str,
        exec_time: Optional[dict],
        error_message: str = "Token exchange failed",
    ) -> "BackendResponse":
        fallback_data = BackendData.fallback_token_error(
            message_id=message_id,
            query=query,
            exec_time=exec_time,
            error_message=error_message,
        )
        return cls(status="success", data=fallback_data)


class SQLExecData(BaseModel):
    data: List[List[int]]


class SummaryResponse(BaseModel):
    answer: Optional[str] = None
    calculations: Optional[str] = None
    assumptions: Optional[str] = None
    glossary: Optional[str] = None
    additional_information: Optional[str] = None
    chart_type: Optional[str] = None
    chart_data: Optional[str] = None
    framed_query: Optional[str] = None

    # New fields for scaling metadata
    scaling_metadata: Optional[Dict[str, Any]] = Field(default=None, description="Metadata about scaling applied to different value types")
    raw_data: Optional[Dict[str, Any]] = Field(default=None, description="Unscaled data for calculations and follow-up queries")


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


class QueryExecutionPipelineResponse(BaseModel):
    backend_response: BackendResponse
    sql_outputs: List[Any] = []  # TODO: make it more precise
    summary_response: SummaryResponse = Field(default_factory=SummaryResponse)
    time_taken: Dict[str, Any]  # TODO: make it more precise


class FinalResponse(BaseModel):
    backend_response: BackendResponse
    sql_outputs: Optional[list] = Field(default_factory=list)
    summary_response: SummaryResponse
    # charts: Optional[list[ChartMetadata]] = Field(default_factory=list)
    time_taken: Optional[dict] = Field(default_factory=dict)
    schema_name: Optional[str] = Field(default=None, description="The exact schema name fetched and used by backend code")
