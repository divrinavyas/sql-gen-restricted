# Pydantic Schemas Documentation

## Overview

This document provides detailed documentation of all Pydantic schemas used in the Cockpit GenAI Restricted Query Service. These schemas are used for request/response validation, internal data handling, and API serialization.

**Note on Shared Schemas**: Some schemas like `ErrorResponse` and `NotFoundResponse` are used across multiple endpoints and are defined in their respective model files but reused throughout the API.

---

## Query Schemas (`app/models/query.py`)

### QueryPayload

**Input payload for `/api/v2/execute_query` endpoint**

- **Fields:**
  - `query` (str, required): User's business question
  - `chat_title` (str, required): Title for the chat session
  - `conversation_id` (str, required): Conversation identifier
  - `message_id` (str, required): Message identifier
  - `show_summary` (bool, default: True): Whether to return a narrative summary
  - `is_test_suite` (bool, default: False): For test automation
  - `schema_name` (str, optional, default: "sem_glbl_fincl_cpgpt_dev"): Target Databricks schema

**Validation Rules:**
- All string fields are validated by Pydantic for type correctness
- Empty strings are allowed for required fields (no minimum length validation)
- `schema_name` should match existing Databricks schemas for successful query execution

### ErrorResponse

**Standard error response used across all endpoints**

- `error` (str): Error type (default: "Invalid request")
- `message` (str): Error message (default: "Error message")

**Note**: This schema is defined in both `app/models/query.py` and `app/models/chat_history.py` but represents the same structure.

### NotFoundResponse

**Standard not found error response**

- `error` (str): Error type (default: "Not Found")
- `message` (str): Error message (default: "Resource not found")

**Note**: This schema is defined in both `app/models/query.py` and `app/models/chat_history.py` but represents the same structure.

### BackendData

**Core data structure for backend processing results**

- `message_id` (str): Message identifier
- `question` (str): Original user question
- `framed_question` (str): Processed/refined question
- `intent` (str): Detected intent category
- `scenario` (str, optional): Query scenario (e.g., "Actual", "Budget", "Forecast")
- `report_type` (str, optional): Report type classification (e.g., "P&L", "Balance Sheet", "Cash Flow")
- `sort_on` (list, optional, default: []): Sorting criteria
- `terms` (list, optional, default: []): Extracted terms
- `glossary` (list, default: []): Glossary definitions
- `dashboard_preamble` (str, optional): Dashboard introduction text
- `answer` (str, optional): Generated answer text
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

**Note**: The `scenario` and `report_type` fields are automatically appended to the `assumptions` field in `SummaryResponse` as markdown strings when present.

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

**LLM-generated narrative summary with intelligent text scaling**

```python
class SummaryResponse(BaseModel):
    answer: Optional[str] = None
    calculations: Optional[str] = None
    assumptions: Optional[str] = None
    glossary: Optional[str] = None
    additional_information: Optional[str] = None
    chart_type: Optional[str] = None
    chart_data: Optional[str] = None
    framed_query: Optional[str] = None
    scaling_metadata: Optional[Dict[str, Any]] = None  # Metadata about scaling applied
    raw_data: Optional[Dict[str, Any]] = None  # Unscaled data for calculations
```

**Scaling Behavior:**

- Only the `answer` field receives intelligent text scaling
- Years, quarters, months, dates are preserved without scaling
- Financial values ($1,500,000) are scaled to appropriate units ($1.5M)
- Large numbers (≥1000) are scaled based on glossary or default to millions
- Chart data and calculations remain unscaled for accuracy

**Assumptions Field Enhancement:**

The `assumptions` field automatically includes scenario and report type information when available from the backend as a markdown table:

| Scenario | Actual |
| Report Type | P&L |

Example: If `scenario = "Actual"` and `report_type = "P&L"`, the table above will be appended to any existing assumptions from the LLM response.

### SQLQueryResult

**Individual SQL query execution result**

- `user_query` (str): Original user query
- `sql_query` (str): Generated SQL query
- `response` (dict | list | None, optional): Query execution results
- `assumptions` (dict, optional, default: {}): Query assumptions
- `status` (str, optional): Execution status
- `error` (str, optional): Error message if execution failed

### SQLOutput

**SQL execution results grouped by sub-master**

**Design Note:** While a Pydantic `SQLOutput` model exists in the codebase for internal type checking, the actual API response uses plain dictionaries for flexibility and to accommodate dynamic grouping structures. This allows the API to return groups with varying metadata without strict schema constraints.

**Actual API Response Structure:**
```python
{
    "group_label": str,  # Group identifier (e.g., "Group 1", "Group 2")
    "queries": [  # List of query results
        {
            "user_query": str,
            "sql_query": str,
            "sql_query_label": str,
            "response": DataFrame | None,  # Pandas DataFrame or None if failed
            "assumptions": dict,
            "status": str,  # "success" or "failed"
            "is_empty": bool,  # True if query returned no data
            "error": str | None  # Error message if status is "failed"
        }
    ]
}
```

**Pydantic Model (for type checking):**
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
    - `queries` (list): List of SQL queries with results (see SQLOutput structure above)
- `summary_response` (SummaryResponse, default: SummaryResponse()): LLM-generated summary object
- `time_taken` (dict[str, Any]): Execution timing metrics

**Internal pipeline response structure**

- `backend_response` (BackendResponse): Backend processing results
- `sql_outputs` (list[Any], default: []): SQL query execution results
  - Each group is a dictionary containing:
    - `group_label` (str): Group identifier
    - `queries` (list): List of query result dictionaries (see SQLOutput structure above)
- `summary_response` (SummaryResponse, default: SummaryResponse()): LLM-generated summary object
- `time_taken` (dict[str, Any]): Execution timing metrics

### FinalResponse

**Final API response structure for `/api/v2/execute_query`**

- `backend_response` (BackendResponse): Backend processing results
- `sql_outputs` (list, optional, default: []): SQL query results
  - Same structure as QueryExecutionPipelineResponse (list of dictionaries with `group_label` and `queries`)
- `summary_response` (SummaryResponse): LLM-generated summary
- `time_taken` (dict, optional, default: {}): Execution timing metrics

---

## SDVS Schemas (`app/models/sdvs.py`)

### CatalogSchemaConfig

**Configuration for a single catalog/schema combination**

- `catalog_name` (str): Databricks catalog name
- `schema_name` (str): Databricks schema name
- `config_name` (str): Configuration identifier

### SchemaConfigPayload

**Payload for SDVS synchronization endpoints**

- `schemas` (list[CatalogSchemaConfig]): List of catalog/schema configurations to process

**Security Note:** All identifier fields (`catalog_name`, `schema_name`, `config_name`) are validated against the security allowlist regex defined in `app/config/security_config.py` (default pattern: `^[A-Za-z0-9_\-]+$`) to prevent SQL injection and SSRF attempts. See [SDVS Service Documentation](./sdvs.md) for detailed security validation workflow.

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

- `message_id` (str, required): Unique message identifier
- `role` (str, required): Message role - must be one of: "user", "assistant", or "reflections"
- `content` (dict, required): Message content data (structured dictionary containing query/response data)
- `schema_name` (str, optional): Target Databricks schema name for the query
- `sentAt` (datetime, required): Timestamp when message was sent (ISO format)

**Validation Notes:**
- `role` field should match one of the enum values defined in `ChatHistoryManager.Role`
- `content` structure varies by role: user messages contain query data, assistant messages contain full response
- `sentAt` is automatically set to current timestamp during message creation

### MongoDBChatHistory

**Complete chat history structure for MongoDB**

- `conversationId` (str): Unique conversation identifier
- `userId` (str): User identifier
- `chatTitle` (str, optional): Chat session title
- `messages` (list[MongoDBMessage]): List of messages in the conversation
- `dateCreated` (datetime): Conversation creation timestamp
- `is_pinned` (bool, default: False): Whether conversation is pinned by user
- `is_deleted` (bool, default: False): Soft delete flag for conversation

### RedisMessage

**Simplified message structure for Redis caching**

- `role` (str): Message role ("user" or "assistant")
- `content` (str): Message content as serialized string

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

For more details, see [SDVS Service Documentation](./sdvs.md).

---

## Conversation Management Schemas

### ConversationsRequest

**Request for conversation operations**

- `conversationId` (str): Target conversation identifier

### Conversations

**Individual conversation metadata**

- `conversationId` (str): Unique conversation identifier
- `userId` (str): User identifier
- `chatTitle` (str): Chat session title
- `dateCreated` (datetime): Conversation creation date
- `is_pinned` (bool, default: False): Whether conversation is pinned by user
- `is_deleted` (bool, default: False): Soft delete flag for conversation

### ConversationsResponse

**Response containing multiple conversations**

- `conversations` (list[Conversations]): List of user conversations

### ConversationMessagesResponse

**Response containing conversation messages**

- `userId` (str): User identifier
- `conversationId` (str): Conversation identifier
- `messages` (list[MongoDBMessage]): List of conversation messages
- `is_pinned` (bool, default: False): Whether conversation is pinned
- `chatTitle` (str, default: ""): Conversation title

### PinConversationRequest

**Request to pin or unpin a conversation**

- `conversation_id` (str): Target conversation identifier
- `pin` (bool, default: True): True to pin, False to unpin

### DeleteConversationRequest

**Request to delete (soft delete) a conversation**

- `conversation_id` (str): Target conversation identifier

### ConversationActionResponse

**Response for conversation actions (pin/delete)**

- `success` (bool): Whether the action succeeded
- `conversation_id` (str): Target conversation identifier
- `message` (str): Human-readable result message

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
2. **Chat Persistence**: `MongoDBMessage` stored in MongoDB, `RedisMessage` cached in Redis via `PersistResponse`
3. **SQL Execution**: SQL queries executed and results grouped as dictionaries (not Pydantic models) in `sql_outputs`
4. **Summarization**: `SummaryResponse` generated from backend data with intelligent scaling

### Implementation Notes

- **SQL Outputs Structure**: While the `SQLOutput` Pydantic model exists, the actual API response uses plain dictionaries for flexibility. Each dictionary contains `group_label` and `queries` fields.
- **Message Content**: MongoDB stores `content` as a structured dictionary, while Redis stores it as a serialized string for performance.
- **Conversation Flags**: `is_pinned` and `is_deleted` are boolean flags used for soft delete and pin functionality.
- **Schema Names**: The `schema_name` field in `MongoDBMessage` allows tracking which Databricks schema was used for each query.

### Schema Validation Notes
- All schemas use Pydantic for request/response validation
- Default values are specified for optional fields
- Custom validators implemented for business logic constraints (see individual schema field validators in codebase)
- Class methods provide fallback error handling (e.g., `BackendData.fallback_token_error()`)
- Datetime fields use Python's `datetime` type for proper serialization
- Schema versioning supported through optional fields and backwards compatibility
- Empty strings are generally accepted unless specific validators are implemented

### Common Validation Errors
- **Type mismatch**: Providing wrong data type for field (e.g., string instead of int)
- **Missing required field**: Omitting a required field from request payload
- **Invalid enum value**: Providing value not in allowed enum list (e.g., invalid `role` in MongoDBMessage)
- **Field validation failure**: Custom validator rejection (e.g., invalid email format, regex pattern mismatch)

### Cross-References

- See [API Reference](./api_reference.md) for complete endpoint documentation
- See [Database Documentation](./database.md) for MongoDB and Redis storage details
- See [Architecture Documentation](./architecture.md) for data flow and system design
- See [SDVS Service Documentation](./sdvs.md) for SDVS workflow details
- See [Frontend WebSocket Guide](./frontend_websocket_guide.md) for WebSocket client implementation

---

_Last updated: January 23, 2025 - Enhanced with validation rules, WebSocket infrastructure details, and issue category explanations_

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

---

## Testing Schemas and Patterns

### Unit Test Data Structures
**Test data patterns used in `tests/test_connection_manager.py`**

#### Mock WebSocket Configuration
- **WebSocket Mock**: Uses `MagicMock(spec=WebSocket)` with async methods
  - `accept()`: AsyncMock for connection acceptance
  - `send_json()`: AsyncMock for JSON message sending
  - `close()`: AsyncMock for connection closure

#### Test Data Patterns
- **User Identifiers**: Email format strings (e.g., "test_user@example.com")
- **Conversation IDs**: String format (e.g., "test_conversation_123")
- **Message Structures**: Dictionary format for WebSocket notifications
  ```python
  {
      "type": "notification_type",
      "data": "message_content"
  }
  ```

#### Connection Manager Test Coverage
- **Connection Lifecycle**: connect, disconnect, cleanup operations
- **Notification Patterns**: single notifications, broadcasting to multiple connections
- **Status Queries**: connection counts, user counts, connection verification
- **Error Scenarios**: WebSocket failures, exception handling, edge cases

#### Testing Framework Integration
- **pytest**: Async test support with `@pytest.mark.asyncio`
- **Mock Patterns**: AsyncMock for async operations, MagicMock for sync operations
- **Fixtures**: Reusable mock WebSocket objects with proper async method signatures

---

## WebSocket Message Schemas

**WebSocket Infrastructure**: All WebSocket connections are managed by the `ConnectionManager` class in `app/utils/websocket_manager.py`, which handles:
- Connection lifecycle (connect, disconnect, cleanup)
- Heartbeat monitoring (5-second intervals)
- Notification delivery and queuing
- Active connection tracking per user and conversation
- Automatic reconnection support

For implementation details, see [API Reference - WebSocket Endpoints](./api_reference.md#6-websocket-endpoints).

---

### WebSocket Connection Messages

#### Heartbeat Message
**Server-sent heartbeat to maintain connection alive**
```python
{
    "type": "heartbeat",
    "timestamp": str,           # ISO format timestamp
    "conversation_id": str      # Conversation identifier
}
```

#### Ping-Pong Messages
**Client ping and server pong for connection testing**

**Client Ping:**
```python
{
    "type": "ping",
    "timestamp": str            # ISO format timestamp (optional)
}
```

**Server Pong Response:**
```python
{
    "type": "pong",
    "timestamp": str,           # ISO format timestamp
    "original_timestamp": str   # Echo of client timestamp (if provided)
}
```

#### Connection Test Messages
**Client connection test and server response**

**Client Connection Test:**
```python
{
    "type": "connection_test",
    "data": Any                 # Test data (optional)
}
```

**Server Connection Test Response:**
```python
{
    "type": "connection_test_response",
    "status": "success",
    "timestamp": str,           # ISO format timestamp
    "connection_id": str,       # Connection identifier
    "echo_data": Any            # Echo of client test data
}
```

#### Notification Subscription
**Client subscription to notification types**

**Client Subscription Request:**
```python
{
    "type": "subscribe_notifications",
    "notification_types": list[str]  # Default: ["response_issue"]
}
```

**Server Subscription Confirmation:**
```python
{
    "type": "subscription_confirmed",
    "subscribed_types": list[str],   # Confirmed notification types
    "timestamp": str                 # ISO format timestamp
}
```

### Response Quality Alert Messages

#### Main Response Quality Alert
**Primary notification for response quality issues**
```python
{
    "type": "response_quality_alert",
    "subtype": "quality_issues_detected",
    "conversation_id": str,
    "timestamp": str,                    # ISO format timestamp
    "priority": str,                     # "critical", "high", "medium", "low"
    "summary": str,                      # Brief summary of issues found
    "details": {
        "issues": list[dict],            # Detailed issue list (see IssueDetail schema)
        "suggestion": str,               # Overall improvement recommendation
        "action_items": list[str],       # Specific actionable suggestions
        "confidence": str                # "high", "medium", "low"
    },
    "metadata": {
        "issue_count": int,              # Number of issues found
        "severity_breakdown": dict,      # Count by severity level
        "issue_categories": list[str],   # Categories of issues found
        "review_timestamp": str,         # ISO format timestamp
        "confidence_level": str,         # Review confidence level
        "notification_id": str,          # Unique notification identifier
        "version": str                   # Schema version (e.g., "1.0")
    },
    "display_options": {
        "show_immediately": bool,        # Whether to show notification immediately
        "auto_dismiss": bool,            # Whether to auto-dismiss
        "dismiss_timeout": int,          # Auto-dismiss timeout in seconds
        "icon": str,                     # UI icon type ("warning", "error", "info")
        "color": str                     # UI color coding ("red", "orange", "yellow")
    },
    "user_context": {
        "user_email": str,               # User identifier
        "conversation_id": str,          # Conversation identifier
        "notification_timestamp": str   # ISO format timestamp
    }
}
```

#### Issue Detail Schema
**Individual issue within response quality alert**
```python
{
    "id": str,                  # Unique issue identifier
    "issue_type": str,          # Category: "factual_inconsistency", "completeness_issue", 
                               #          "clarity_issue", "calculation_error", "context_mismatch"
    "title": str,              # Short issue title
    "description": str,         # Detailed issue description
    "severity": str,           # "high", "medium", "low"
    "evidence": str,           # Supporting evidence from response
    "impact": str,             # Business impact assessment
    "recommended_action": str, # Actionable improvement suggestion
    "location": str            # Where in response the issue occurs (optional)
}
```

### WebSocket Connection Status Messages

#### Connection Status Response
**Server response for connection status queries**
```python
{
    "status": "success",
    "data": {
        "user_email": str,              # User identifier
        "conversation_id": str,         # Conversation identifier
        "connected": bool,              # Connection status
        "connection_time": str,         # ISO format timestamp of connection
        "last_activity": str,           # ISO format timestamp of last activity
        "connection_id": str            # Unique connection identifier
    }
}
```

#### Health Check Response
**WebSocket service health status**
```python
{
    "status": "healthy",
    "service": "websocket",
    "timestamp": str,                   # ISO format timestamp
    "connections": {
        "total_connections": int,       # Total active connections
        "total_users": int,             # Number of unique users connected
        "connections_by_user": dict     # User email -> connection count mapping
    },
    "uptime": str,                      # Service uptime
    "version": str                      # Service version
}
```

#### Reconnection Response
**Server response for force reconnection requests**
```python
{
    "status": "success",
    "message": str,                     # Confirmation message
    "conversation_id": str,             # Target conversation ID
    "action": "reconnection_triggered", # Action performed
    "timestamp": str                    # ISO format timestamp
}
```

### Error Response Messages

#### WebSocket Error Response
**Standard error response for WebSocket operations**
```python
{
    "type": "error",
    "error_code": str,                  # Error code (e.g., "AUTH_FAILED", "INVALID_MESSAGE")
    "message": str,                     # Human-readable error message
    "details": str,                     # Additional error details (optional)
    "timestamp": str,                   # ISO format timestamp
    "conversation_id": str              # Related conversation ID (if applicable)
}
```

### Message Type Enumeration
**Supported WebSocket message types**
- **Client → Server Messages:**
  - `ping`: Connection testing
  - `connection_test`: Connection validation
  - `subscribe_notifications`: Notification subscription
  
- **Server → Client Messages:**
  - `heartbeat`: Connection keep-alive
  - `pong`: Ping response
  - `connection_test_response`: Connection test confirmation
  - `subscription_confirmed`: Subscription acknowledgment
  - `response_quality_alert`: Quality issue notifications
  - `error`: Error notifications

### Notification Priority Levels
**Priority classification for response quality alerts**
- `critical`: Severe issues requiring immediate attention
- `high`: Important issues that significantly impact response quality  
- `medium`: Moderate issues that may affect user experience
- `low`: Minor issues for informational purposes

### Issue Categories
**Standard categories for response quality issues with detection criteria**

- `factual_inconsistency`: Data contradictions or inaccuracies between query results and summary
  - **Detected when**: LLM finds numerical mismatches, contradictory statements, or data that doesn't align with source
  - **Example**: Summary states "$1.5M revenue" but data shows "$1.2M"
  
- `completeness_issue`: Missing critical information from data
  - **Detected when**: Key data points mentioned in query but not addressed in summary
  - **Example**: User asks for 3 metrics but summary only covers 2
  
- `clarity_issue`: Unclear or confusing explanations
  - **Detected when**: Summary uses ambiguous language, undefined acronyms, or complex phrasing
  - **Example**: "The metric showed significant variance" without explaining what "significant" means
  
- `calculation_error`: Mathematical or computational mistakes
  - **Detected when**: Percentages, totals, or derived metrics don't match source data
  - **Example**: Summary says "50% increase" but data shows 25% increase
  
- `context_mismatch`: Response doesn't match original query intent
  - **Detected when**: Summary addresses different dimensions or metrics than requested
  - **Example**: User asks about "Q1 sales" but summary discusses "annual revenue"

### Display Options
**UI display configuration for notifications**
- `show_immediately`: Display notification without delay
- `auto_dismiss`: Automatically dismiss after timeout
- `dismiss_timeout`: Time in seconds before auto-dismiss
- `icon`: Visual icon type for notification
- `color`: Color coding for severity indication

### WebSocket Schema Usage Patterns

**For comprehensive WebSocket integration examples and best practices, see [Frontend WebSocket Guide](./frontend_websocket_guide.md).**

#### Frontend Integration Example
```javascript
// WebSocket connection with message handling
const socket = new WebSocket(`wss://api-domain/ws/${conversationId}?token=${token}&user_email=${userEmail}`);

socket.onmessage = (event) => {
    const message = JSON.parse(event.data);
    
    switch (message.type) {
        case 'heartbeat':
            // Connection is alive
            break;
        case 'pong':
            // Ping response received
            break;
        case 'response_quality_alert':
            // Handle quality issue notification
            handleQualityAlert(message);
            break;
        case 'error':
            // Handle error message
            handleError(message);
            break;
    }
};

// Send ping to test connection
socket.send(JSON.stringify({
    type: "ping",
    timestamp: new Date().toISOString()
}));
```

#### Notification Handling Pattern
```javascript
function handleQualityAlert(message) {
    const { details, display_options, metadata } = message;
    
    // Show notification based on priority
    if (display_options.show_immediately) {
        showNotification({
            title: "Response Quality Alert",
            message: details.suggestion,
            severity: message.priority,
            icon: display_options.icon,
            color: display_options.color,
            autoClose: display_options.auto_dismiss,
            timeout: display_options.dismiss_timeout
        });
    }
    
    // Log issues for analysis
    console.log(`${metadata.issue_count} issues found:`, details.issues);
}
```

### Schema Validation Notes
- All timestamps should be in ISO 8601 format
- Message types are strictly defined and case-sensitive
- Optional fields may be omitted from messages
- Error handling should gracefully handle missing or malformed fields
- Client implementations should validate message structure before processing
- Server implementations should sanitize and validate all incoming messages

---
_WebSocket schemas last updated: September 10, 2025_
