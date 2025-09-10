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
- `sql_outputs` (list[Any], default: []): SQL execution outputs with critical analysis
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
        - `critical_analysis` (dict): **ENHANCED** Combined critical analysis for this SQL query
          - `sql_generation_analysis` (dict): Analysis of SQL query adherence to requirements
            - `adherence_score` (str): "PASS", "PARTIAL", "FAIL", "UNKNOWN", or "ERROR"
            - `analysis_details` (str): Detailed analysis explanation
            - `issues_found` (list[str]): List of identified issues
            - `recommendations` (list[str]): List of improvement suggestions
            - `scenario` (str|None): Business scenario context
            - `report_type` (str|None): Report type context
          - `sql_execution_analysis` (dict): Analysis of SQL execution output errors
            - `has_errors` (bool): Whether errors were detected
            - `error_types` (list[str]): Types of errors found
            - `error_details` (str): Detailed error analysis
            - `impact_assessment` (str): Assessment of error impact on results
            - `status` (str): Execution status
            - `is_empty` (bool): Whether the result set is empty
- `summary_response` (SummaryResponse, default: {}): Summary data
- `time_taken` (dict[str, Any]): Execution timing metrics

### FinalResponse
**Final API response structure for `/api/v2/execute_query`**
- `backend_response` (BackendResponse): Backend processing results
- `sql_outputs` (list, optional, default: []): SQL query results with critical analysis (same structure as QueryExecutionPipelineResponse)
- `summary_response` (SummaryResponse): LLM-generated summary
- `time_taken` (dict, optional, default: {}): Execution timing metrics

---

## Critical Analysis Schemas (`app/models/critical_analysis.py`)

### SQLCriticalAnalysis
**Combined critical analysis structure for SQL outputs containing both generation and execution analysis**
- `sql_generation_analysis` (dict, optional): Analysis of SQL query adherence to requirements (SQL Generation Analysis)
  - Contains same fields as SQLQueryAnalysis mapped to dict format
- `sql_execution_analysis` (dict, optional): Analysis of SQL execution outputs for errors and issues (SQL Execution Analysis)
  - Contains same fields as SQLOutputAnalysis mapped to dict format

### SQLQueryAnalysis
**Analysis result for individual SQL query adherence**
- `subquery` (str): The subquery being analyzed
- `scenario` (str, optional): The scenario context
- `report_type` (str, optional): The report type context  
- `sql` (str): The SQL query being analyzed
- `adherence_score` (str): SQL adherence assessment ("PASS", "PARTIAL", or "FAIL")
- `analysis_details` (str): Detailed analysis of SQL adherence
- `issues_found` (list[str], default: []): List of specific issues identified
- `recommendations` (list[str], default: []): Recommended improvements

### SQLOutputAnalysis
**Analysis result for SQL execution output errors**
- `query_label` (str): Label of the SQL query
- `user_query` (str): Original user query
- `sql_query` (str): The SQL query executed
- `has_errors` (bool): Whether errors were detected
- `error_types` (list[str], default: []): Types of errors found
- `error_details` (str): Detailed error analysis
- `impact_assessment` (str): Assessment of error impact on results
- `status` (str): Execution status
- `is_empty` (bool, default: False): Whether the result set is empty

### CriticalAnalysisResult
**Complete critical analysis result containing both SQL and output analysis**
- `sql_query_analysis` (list[SQLQueryAnalysis], default: []): Analysis of SQL query adherence
- `sql_output_analysis` (list[SQLOutputAnalysis], default: []): Analysis of SQL execution outputs for errors
- `overall_assessment` (str): Overall quality assessment
- `critical_issues_count` (int, default: 0): Number of critical issues found
- `warnings_count` (int, default: 0): Number of warnings found
- `recommendations` (list[str], default: []): High-level recommendations for improvement
- `analysis_metadata` (dict[str, Any], default: {}): Metadata about the analysis process

### AnalysisPromptData
**Data structure for constructing analysis prompts**
- `subquery` (str): The subquery being analyzed
- `scenario` (str, optional): Business scenario context
- `report_type` (str, optional): Report type context
- `sql` (str): SQL query content
- `query_label` (str, optional): Query identifier
- `user_query` (str, optional): Original user query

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

## Response Review Service Schemas (`app/services/response_review_service.py`)

### ReviewErrorType
**Enumeration of error types for response review system**
- `LLM_RESPONSE_ERROR`: LLM service communication failures
- `LLM_TIMEOUT_ERROR`: LLM request timeout (30 seconds)
- `LLM_CONNECTION_ERROR`: Network connectivity issues
- `JSON_PARSING_ERROR`: Invalid JSON response from LLM
- `DATA_EXTRACTION_ERROR`: Failed to extract response data
- `VALIDATION_ERROR`: Input validation failures
- `WEBSOCKET_ERROR`: WebSocket notification failures
- `AUTHENTICATION_ERROR`: Token or authentication issues
- `PROMPT_GENERATION_ERROR`: Review prompt creation failures
- `CONFIGURATION_ERROR`: Service configuration issues
- `GENERAL_ERROR`: Catch-all for unexpected errors

### ReviewError
**Exception class for response review errors**
- `error_type` (ReviewErrorType): Specific error category
- `message` (str): Human-readable error description
- `original_error` (Exception, optional): Original exception that caused this error
- `context` (dict, default: {}): Additional context information
- `timestamp` (datetime): Error occurrence timestamp

### ErrorTracker
**Circuit breaker pattern for error monitoring**
- **Initialization:**
  - `error_counts` (dict): Per-conversation error tracking
  - `last_errors` (dict): Recent error history
  - `circuit_breaker_threshold` (int, default: 5): Maximum errors before circuit opens
  - `circuit_breaker_window` (int, default: 300): Time window in seconds (5 minutes)

- **Methods:**
  - `record_error(conversation_id: str, error: ReviewError)`: Track new error
  - `should_skip_review(conversation_id: str) -> bool`: Circuit breaker check
  - `get_error_summary(conversation_id: str) -> dict`: Error statistics

### Review Result Structure
**JSON structure returned by LLM for response quality assessment**
```python
{
    "has_issues": bool,  # Whether quality issues were found
    "confidence": str,   # "high", "medium", "low"
    "issues": [          # Array of specific issues (if has_issues is True)
        {
            "issue_type": str,      # Category: factual_inconsistency, completeness_issue, etc.
            "description": str,      # Detailed issue description
            "severity": str,         # "high", "medium", "low"
            "evidence": str,         # Supporting evidence
            "impact": str,           # Business impact assessment
            "suggestion": str        # Actionable improvement suggestion
        }
    ],
    "overall_assessment": str,   # Summary assessment
    "suggestion": str            # Overall improvement recommendation
}
```

### Issue Categories
**Standard issue types detected by response review**
- `factual_inconsistency`: Data contradictions or inaccuracies
- `completeness_issue`: Missing critical information
- `clarity_issue`: Unclear or confusing explanations
- `calculation_error`: Mathematical or computational mistakes
- `context_mismatch`: Response doesn't match query intent

### Notification Format
**WebSocket notification structure for quality issues**
```python
{
    "type": "response_review_notification",
    "conversation_id": str,
    "metadata": {
        "notification_id": str,     # Unique notification identifier
        "timestamp": str,           # ISO format timestamp
        "priority": str,            # "high", "medium", "low"
        "source": "response_review_service"
    },
    "details": {
        "title": str,               # User-friendly title
        "message": str,             # Main notification message
        "issue_count": int,         # Number of issues found
        "issue_categories": list,   # Categories of issues
        "confidence": str,          # Confidence level
        "action_items": list,       # Suggested user actions
        "timestamp": str,           # Human-readable timestamp
        "auto_dismiss_seconds": int # Auto-dismiss timeout
    },
    "display": {
        "color": str,               # UI color coding
        "icon": str,                # UI icon type
        "severity": str             # Visual severity indicator
    }
}
```

### Service Factory Functions
**Utility functions for service management**
- `is_response_review_enabled() -> bool`: Feature flag check
- `get_response_review_service(bearer_token: str) -> ResponseReviewService`: Service factory
- `review_response_async(...)`: Async wrapper for background tasks

---

## WebSocket Message Schemas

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
    "issue_type": str,          # Category: "factual_inconsistency", "completeness_issue", 
                               #          "clarity_issue", "calculation_error", "context_mismatch"
    "description": str,         # Detailed issue description
    "severity": str,           # "high", "medium", "low"
    "evidence": str,           # Supporting evidence from response
    "impact": str,             # Business impact assessment
    "suggestion": str          # Actionable improvement suggestion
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
**Standard categories for response quality issues**
- `factual_inconsistency`: Data contradictions or inaccuracies
- `completeness_issue`: Missing critical information from data
- `clarity_issue`: Unclear or confusing explanations
- `calculation_error`: Mathematical or computational mistakes
- `context_mismatch`: Response doesn't match original query intent

### Display Options
**UI display configuration for notifications**
- `show_immediately`: Display notification without delay
- `auto_dismiss`: Automatically dismiss after timeout
- `dismiss_timeout`: Time in seconds before auto-dismiss
- `icon`: Visual icon type for notification
- `color`: Color coding for severity indication

### WebSocket Schema Usage Patterns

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
