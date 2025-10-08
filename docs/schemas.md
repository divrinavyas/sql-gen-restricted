# Pydantic Schemas Documentation

## Overview

This document provides detailed documentation ### QueryExecutionPipelineResponse
**Internal pipeline response structure**

- `backend_response` (BackendResponse): Backend processing results
- `sql_outputs` (list[Any], default: []): SQL query execution results
- `summary_response` (SummaryResponse, default: SummaryResponse()): LLM-generated summary object
- `time_taken` (dict[str, Any]): Execution timing metricsl Pydantic schemas used in the Cockpit GenAI Restricted Query Service. These schemas are used for request/response validation, internal data handling, and API serialization.

---

## Query Schemas (`app/models/query.py`)

### QueryPayload

**Input payload for `/api/v2/execute_query` endpoint**

- **Fields:**
  - `query` (str): User's business question
  - `chat_title` (str): Title for the chat session
  - `conversation_id` (str): Conversation identifier
  - `message_id` (str): Message identifier
  - `show_summary` (bool, default: True): Whether to return a narrative summary
  - `is_test_suite` (bool, default: False): For test automation
  - `schema_name` (str, optional, default: "sem_glbl_fincl_cpgpt_dev"): Target schema

### ErrorResponse

- `error` (str): Error type (default: "Invalid request")
- `message` (str): Error message (default: "Error message")

### NotFoundResponse

- `error` (str): Error type (default: "Not Found")
- `message` (str): Error message (default: "Resource not found")

### BackendData

**Core data structure for backend processing results**

- `message_id` (str): Message identifier
- `question` (str): Original user question
- `framed_question` (str): Processed/refined question
- `intent` (str): Detected intent category
- `scenario` (str, optional): Query scenario
- `sort_on` (list, optional, default: []): Sorting criteria
- `terms` (list, optional, default: []): Extracted terms
- `glossary` (list, default: []): Glossary definitions
- `answer` (str): Generated answer
- `dashboards` (list, default: []): Related dashboards
- `response_type` (str, optional): Type of response
- `total_dashboards` (int, default: 0): Count of dashboards
- `terms_and_types` (dict, optional, default: {}): Term type mappings
- `terms_missing_in_glossary` (list, optional, default: []): Missing glossary terms
- `narrative_summary` (bool, optional, default: False): Summary flag
- `sql_query` (dict, optional, default: {}): SQL query details
- `exec_time` (dict, optional, default: {}): Execution timing
- `error` (str, optional): Error message if any
- **Class Methods:**
  - `fallback_token_error()`: Creates fallback response for token errors

### BackendResponse

**Wrapper for backend processing results**

- `status` (str): Response status
- `data` (BackendData): Backend data object
- **Class Methods:**
  - `fallback_token_error()`: Creates fallback response for token errors

### SQLExecData

**SQL execution data structure**

- `data` (List[List[int]]): SQL execution results

### SummaryResponse

**LLM-generated summary response structure with intelligent scaling**

- `answer` (str, optional): Summary answer with scaled numeric values
- `calculations` (str, optional): Calculation details (unscaled)
- `assumptions` (str, optional): Assumptions made
- `glossary` (str, optional): Glossary information
- `additional_information` (str, optional): Additional context
- `chart_type` (str, optional): Recommended chart type
- `chart_data` (str, optional): Chart data (unscaled for accuracy)
- `framed_query` (str, optional): Processed query
- `critical_analysis` (str, optional): **CONDITIONAL** Critical analysis summary - only included when issues are detected in SQL generation or execution
- `scaling_metadata` (Dict[str, Any], optional): Metadata about scaling applied
  - `primary_scale` (str): Primary scale used (Thousands/Millions/Billions/Absolute)
  - `scaled_values_count` (int): Number of values that were scaled
  - `preserved_time_values` (List[str]): Time-based values that were protected from scaling
  - `scaled_financial_values` (List[Dict]): Financial values that were scaled with original/scaled pairs
  - `auto_detected_scales` (List[Dict]): General numbers that were auto-scaled
- `raw_data` (Dict[str, Any], optional): Unscaled data for calculations and follow-up queries
  - `calculations` (str): Original calculation text
  - `chart_data` (str): Original chart data
  - `original_answer` (str): Answer before scaling was applied

**Critical Analysis Behavior:**

- The `critical_analysis` field is **only included** when issues are detected in SQL generation or execution
- Issues include: SQL adherence failures (FAIL/PARTIAL/ERROR/UNKNOWN), SQL execution errors, or critical issues count > 0
- When no issues are detected, the field is omitted from the response to keep the payload clean
- This differs from `sql_outputs` where `critical_analysis` is always present for each query

**Scaling Behavior:**

- Only the `answer` field receives intelligent text scaling
- Years, quarters, months, dates are preserved without scaling
- Financial values ($1,500,000) are scaled to appropriate units ($1.5M)
- Large numbers (≥1000) are scaled based on glossary or default to millions
- Chart data and calculations remain unscaled for accuracy

### SQLQueryResult

**Individual SQL query execution result**

- `user_query` (str): Original user query
- `sql_query` (str): Generated SQL query
- `response` (dict | list | None, optional): Query execution results
- `assumptions` (dict, optional, default: {}): Query assumptions
- `status` (str, optional): Execution status
- `error` (str, optional): Error message if execution failed

### SQLOutput

**Container for SQL outputs by sub-master**

- `sub_master` (str): Sub-master identifier
- `queries` (list[SQLQueryResult], default: []): List of query results

### ChartMetadata

**Chart visualization metadata**

- `type` (str): Chart type (e.g., 'bar', 'line', 'pie')
- `data` (dict): Chart.js/Recharts compatible data structure
- `options` (dict, optional): Chart configuration options
- `title` (str, optional): Chart title
- `description` (str, optional): Chart description

### QueryExecutionPipelineResponse

**Internal pipeline response structure**

- `backend_response` (BackendResponse): Backend processing results
- `sql_outputs` (list[Any], default: []): SQL execution outputs
  - Each group contains:
    - `group_label` (str): Group identifier
    - `queries` (list): List of SQL queries with results
      - Each query contains:
        - `sql_query_label` (str): Query identifier
        - `user_query` (str): Original user question
        - `sql_query` (str): Generated SQL query
        - `status` (str): Execution status
        - `response` (DataFrame|None): Query results
        - `is_empty` (bool): Whether results are empty
- `summary_response` (SummaryResponse, default: {}): Summary data
- `time_taken` (dict[str, Any]): Execution timing metrics

### FinalResponse

**Final API response structure for `/api/v2/execute_query`**

- `backend_response` (BackendResponse): Backend processing results
- `sql_outputs` (list, optional, default: []): SQL query results (same structure as QueryExecutionPipelineResponse)
- `summary_response` (SummaryResponse): LLM-generated summary
- `time_taken` (dict, optional, default: {}): Execution timing metrics

---

## Token Schemas (`app/models/tokens.py`)

### TokenExchangeRequest

**Request model for token exchange endpoint**

- `okta_token` (str): Okta authentication token

### TokenExchangeResponse

**Response model for token exchange endpoint**

- `microsoft_token` (str): Microsoft authentication token

---

## Chat History Schemas (`app/models/chat_history.py`)

### DashboardContent

**Dashboard metadata structure**

- `dashboardName` (str): Name of the dashboard
- `dashboardDescription` (str): Dashboard description
- `dashboardId` (str): Unique dashboard identifier
- `workbookName` (str, default: ""): Associated workbook name
- `cockpitVersion` (str, default: ""): Cockpit version
- `dashboardURL` (str): Dashboard access URL
- `numViews` (int, optional): Number of views/visits
- `confidence_score` (float, optional): Relevance confidence score
- `snapshotBlobURL` (str, default: ""): Snapshot image URL

### MongoDBMessage

**Individual message structure for MongoDB storage**

- `message_id` (str): Unique message identifier
- `role` (str): Message role (user/assistant)
- `content` (dict): Message content data

### ChatHistory

**Complete chat history structure for MongoDB**

- `userId` (str): User identifier
- `chatTitle` (str, optional): Chat session title
- `messages` (list[MongoDBMessage]): List of messages
- `dateCreated` (datetime): Conversation creation date

### RedisMessage

**Simplified message structure for Redis caching**

- `role` (str): Message role (user/assistant)
- `content` (str): Message content as string

### PersistResponse

**Response indicating persistence status**

- `persisted_on_mongo` (bool): MongoDB persistence status
- `persisted_on_redis` (bool): Redis persistence status
- `conversation_start_time` (datetime, optional): Conversation start timestamp

### SDVS Identifier Constraints

The SDVS synchronization and validation workflows rely on the shared security validator to protect downstream HTTP requests and SQL identifiers. The following fields are validated against the allowlist regex defined in `security_config`:

- `catalog_name`
- `schema_name`
- `config_name`

Values must only contain alphanumeric characters, underscores, or hyphens. Any other characters raise a validation error before the identifiers are interpolated into SQL or Knowledge Graph requests. This centralized guard mitigates SSRF attempts by ensuring user-provided schema metadata cannot alter outbound service URLs.

### ConversationsRequest

**Request for conversation operations**

- `conversationId` (str): Target conversation identifier

### Conversations

**Individual conversation metadata**

- `conversationId` (str): Unique conversation identifier
- `userId` (str): User identifier
- `chatTitle` (str): Chat session title
- `dateCreated` (datetime): Conversation creation date

### ConversationsResponse

**Response containing multiple conversations**

- `conversations` (list[Conversations]): List of user conversations

### ConversationMessagesResponse

**Response containing conversation messages**

- `userId` (str): User identifier
- `conversationId` (str): Conversation identifier
- `messages` (list[MongoDBMessage]): List of conversation messages

### NotFoundResponse

**Standard not found error response (also in query.py)**

- `error` (str, default: "Not Found"): Error type
- `message` (str, default: "Resource not found"): Error description

### ErrorResponse

**Standard error response (also in query.py)**

- `error` (str, default: "Invalid request"): Error type
- `message` (str, default: "Error message"): Error description

---

## Schema Relationships & Usage

### API Endpoint Mappings

- **POST `/api/v2/execute_query`**: Uses `QueryPayload` → Returns `FinalResponse`
- **GET `/api/v2/conversations`**: Returns `ConversationsResponse`
- **GET `/api/v2/conversations/{id}/messages`**: Returns `ConversationMessagesResponse`
- **All endpoints**: May return `ErrorResponse` or `NotFoundResponse` on errors

### Data Flow

1. **Query Processing**: `QueryPayload` → `BackendResponse` → `FinalResponse`
2. **Chat Persistence**: `MongoDBMessage` ↔ `RedisMessage` via `PersistResponse`
3. **SQL Execution**: `SQLQueryResult` grouped in `SQLOutput` within `FinalResponse`
4. **Summarization**: `SummaryResponse` generated from backend data

### Validation & Features

- All schemas use Pydantic for request/response validation
- Default values are specified for optional fields
- Custom validators implemented for business logic constraints
- Class methods provide fallback error handling (e.g., `BackendData.fallback_token_error()`)
- Datetime fields use Python's `datetime` type for proper serialization
- Schema versioning supported through optional fields and backwards compatibility

### Cross-References

- See `api_reference.md` for complete endpoint documentation
- See `database.md` for MongoDB and Redis storage details
- See `architecture.md` for data flow and system design

---

_Last updated: July 17, 2025_

---

## Runnable Script Output Schema

### llama_run.py

- The output of the `runnables/llama_run.py` script matches the `SummaryResponse` schema.
- See the `SummaryResponse` section above for field definitions and expected structure.
- Typical fields include:
  - `answer`: User-facing summary text
  - `calculations`: Calculation results (if any)
  - `chart_data`: Chart/table data (if any)
  - `scaling_metadata`: Details about scaling applied
  - `raw_data`: Original unscaled content
