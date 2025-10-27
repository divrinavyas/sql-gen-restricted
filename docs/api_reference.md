# API Reference Documentation

## Overview

This document provides a comprehensive reference for all public API endpoints exposed by the Cockpit GenAI Restricted Query Service. All endpoints require authentication via bearer token and user email headers.

**Related Documentation:**
- [Pydantic Schemas](./schemas.md) - Detailed schema definitions for all request/response models
- [Architecture](./architecture.md) - System architecture and component details
- [Configuration](./configuration.md) - Service configuration and setup
- [Project Overview](./project_overview.md) - High-level project context

---

## Authentication

All API endpoints (except `/alive_check` and `/ws/health`) require authentication via custom headers.

- **Headers Required:**
  - `X-Authorization-Token` or `x-authorization-token`: Bearer token for authentication (can be empty string in test environments)
  - `X-User-Email` or `x-user-email`: User's email address (can be empty string in test environments)
- **Header Handling:** Headers are case-insensitive (both uppercase and lowercase variants are accepted)
- **Token Exchange:** The service performs automatic Okta-to-Microsoft token exchange for Databricks access
- **WebSocket Authentication:** WebSocket connections use query parameters instead of headers
  - `token`: Authorization token (query parameter)
  - `user_email`: User's email address (query parameter)
- **Test Environments:** Empty strings are accepted for authentication headers/parameters in development/test environments
- **Production Requirements:** Production environments require valid bearer tokens and user email addresses

**Example API Request with Authentication:**
```bash
curl -X POST https://api-domain/api/v2/execute_query \
  -H "Content-Type: application/json" \
  -H "X-Authorization-Token: your-bearer-token" \
  -H "X-User-Email: user@example.com" \
  -d '{"query": "Show me sales data", "conversation_id": "abc123", "message_id": "msg001", "chat_title": "Sales Analysis"}'
```

**Example WebSocket Connection with Authentication:**
```javascript
const ws = new WebSocket('wss://api-domain/ws/abc123?token=your-bearer-token&user_email=user@example.com');
```

---

## Endpoint Summary

Quick reference table of all available endpoints:

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| POST | `/api/v2/execute_query` | Execute natural language query | Yes |
| GET | `/api/v2/conversations` | Get user conversations list | Yes |
| GET | `/api/v2/conversations/{id}/messages` | Get conversation messages | Yes |
| PATCH | `/api/v2/conversations/{id}/pin` | Pin/unpin conversation | Yes |
| DELETE | `/api/v2/conversations/{id}` | Delete single conversation | Yes |
| DELETE | `/api/v2/conversations/bulk` | Bulk delete conversations | Yes |
| GET | `/api/v2/user-security-profile` | Get user security profile | Yes |
| POST | `/api/v2/sdvs` | Trigger SDVS sync (async job) | Yes |
| POST | `/api/v2/sdvs/validate` | Validate SDVS configuration | Yes |
| WS | `/ws/{conversation_id}` | WebSocket connection | Yes (query params) |
| GET | `/ws/status/{conversation_id}` | WebSocket connection status | Yes |
| GET | `/ws/health` | WebSocket health check | No |
| POST | `/ws/reconnect/{conversation_id}` | Force WebSocket reconnection | Yes |
| GET | `/alive_check` | Service health check | No |

---

## Endpoints

### 1. Execute Query

- **POST** `/api/v2/execute_query`
- **Description:** Submit a natural language business query and receive structured results and summaries.
- **Request Body:** See [`QueryPayload`](./schemas.md#querypayload) schema
  - `query` (str, required): User's business question
  - `chat_title` (str, required): Title for the chat session
  - `conversation_id` (str, required): Conversation identifier
  - `message_id` (str, required): Message identifier
  - `show_summary` (bool, optional, default: true): Whether to return a narrative summary
  - `is_test_suite` (bool, optional, default: false): For test automation
  - `schema_name` (str, optional, default: "sem_glbl_fincl_cpgpt_dev"): Target schema
- **Response:** See [`FinalResponse`](./schemas.md#finalresponse) schema
  - `backend_response`: Backend processing details ([`BackendResponse`](./schemas.md#backendresponse) object)
    - `status` (str): Response status
    - `data` ([`BackendData`](./schemas.md#backenddata)): Contains message_id, question, framed_question, intent, scenario, report_type, glossary, answer, dashboards, sql_query, exec_time, etc.
      - **New Fields**: `scenario` and `report_type` are automatically included in the summary's `assumptions` field as a markdown table
  - `sql_outputs`: List of SQL query results grouped by sub-master (see [`SQLOutput`](./schemas.md#sqloutput) structure)
    - Each group contains `group_label` (str) and `queries` array with [`SQLQueryResult`](./schemas.md#sqlqueryresult) objects
    - SQLQueryResult includes: user_query, sql_query, sql_query_label, response, assumptions, status, error (if any), is_empty flag
  - `summary_response`: LLM-generated summary with intelligent scaling ([`SummaryResponse`](./schemas.md#summaryresponse) object)
    - `answer`: User-facing text with intelligently scaled numeric values (preserves years/quarters/months)
    - `assumptions`: Includes query assumptions plus automatically appended scenario and report type table (when available)
    - `calculations`, `chart_data`: Raw unscaled data for accuracy
    - `scaling_metadata`: Details about what scaling was applied
    - `raw_data`: Original unscaled content for follow-up processing
  - `time_taken`: Timing metrics including total execution time, backend time, SQL execution time, LLM time, token exchange time
- **Authentication:** Required
- **Error Codes:** 400 (Bad Request), 404 (Not Found), 500 (Internal Error)
- **Special Features:**
  - Automatic warehouse state monitoring and startup via parallel execution
  - DataFrame to JSON conversion for tabular data
  - Parallel warehouse and query execution for performance
  - Follow-up query detection and context bundle processing
  - Token exchange (Okta-to-Microsoft) for Databricks access
  - Fallback responses for authentication failures
  - **Background Response Review**: Automatic quality analysis runs in background using LLM
    - Analyzes response quality for factual consistency, completeness, and clarity
    - Sends WebSocket notifications to user if issues are detected
    - Non-blocking - does not affect main query response time
    - Configurable via feature flags
    - See [Response Quality Review System](#response-quality-review-system) section below
- **Example Request:**

```json
{
  "query": "What is the growth of NR in Europe sector in Dec YTD 2024?",
  "chat_title": "Q4 Analysis",
  "conversation_id": "abc123",
  "message_id": "msg001",
  "show_summary": true,
  "schema_name": "sem_glbl_fincl_cpgpt_dev"
}
```

- **Example Response (Partial):**

**Note:** The actual response structure uses dictionaries with `group_label` and `queries` keys rather than strict Pydantic model serialization. See [`SQLOutput` documentation](./schemas.md#sqloutput) for details on the flexible response structure.

```json
{
  "backend_response": {
    "status": "success",
    "data": {
      "message_id": "msg001",
      "question": "What is the growth of NR in Europe sector in Dec YTD 2024?",
      "framed_question": "Retrieve Net Revenue growth for Europe sector in December YTD 2024",
      "intent": "analytics",
      "scenario": "Financial Analysis",
      "answer": "Query processed successfully"
    }
  },
  "sql_outputs": [
    {
      "group_label": "1",
      "queries": [
        {
          "sql_query_label": "1.1",
          "user_query": "Retrieve Net Revenue for Europe sector in Dec YTD 2024",
          "sql_query": "SELECT SUM(AMT) as net_revenue FROM fact_table WHERE geography='Europe' AND period='Dec YTD 2024'",
          "status": "success",
          "response": {},
          "is_empty": false
        }
      ]
    }
  ],
  "summary_response": {
    "answer": "Net Revenue in Europe sector for Dec YTD 2024 shows...",
    "scaling_metadata": {
      "scaling_applied": true,
      "scales_used": {"revenue": "millions"}
    }
  },
  "time_taken": {
    "total_time_taken": 5.67,
    "total_backend_time": 1.23,
    "sql_exec_time": 0.45,
    "summary_api_time": 0.67,
    "token_exchange_time": 0.12
  }
}
```

---

### 2. Get Conversations

- **GET** `/api/v2/conversations`
- **Description:** Retrieve recent user conversations from MongoDB and Redis storage with date filtering.
- **Query Parameters:**
  - `n_conversations` (int, optional): Number of conversations to return (default: 30, minimum: 1)
  - `days_limit` (int, optional): Number of days back to fetch conversations from current date (default: 60, range: 1-365)
- **Response:** See [`ConversationsResponse`](./schemas.md#conversationsresponse) schema
  - `conversations`: List of conversation objects ([`Conversations`](./schemas.md#conversations) schema) with conversationId, userId, chatTitle, dateCreated, is_pinned, is_deleted
- **Authentication:** Required
- **Notes:**
  - Conversations are filtered by `dateCreated >= (current_date - days_limit)` at the MongoDB query level for optimal performance
  - Results are sorted by pinned status first, then by date created (newest first)
  - Only non-deleted conversations are returned (`is_deleted=false`)

---

### 3. Get Conversation Messages

- **GET** `/api/v2/conversations/{conversation_id}/messages`
- **Description:** Retrieve all messages for a specific conversation.
- **Path Parameters:**
  - `conversation_id` (str, required): Conversation identifier
- **Query Parameters:**
  - `n_messages` (int, optional): Number of recent messages to return (default: 30, minimum: 1)
- **Response:**
  - `userId`: User identifier
  - `conversationId`: Conversation identifier
  - `messages`: List of message objects with message_id, role, content, schema_name, sentAt
  - `is_pinned` (bool): Whether conversation is pinned (default: false)
  - `chatTitle` (str): Chat title (default: "")
- **Authentication:** Required
- **Related Schemas:** See [`ConversationMessagesResponse`](./schemas.md#conversationmessagesresponse) and [`MongoDBMessage`](./schemas.md#mongodbmessage) in schemas documentation

---

### 4. Pin/Unpin Conversation

- **PATCH** `/api/v2/conversations/{conversation_id}/pin`
- **Description:** Pin or unpin a conversation for quick access.
- **Path Parameters:**
  - `conversation_id` (str, required): Conversation identifier
- **Request Body:** See [`PinConversationRequest`](./schemas.md#pinconversationrequest) schema
  - `conversation_id` (str, required): Conversation identifier (must match path parameter)
  - `pin` (bool, optional, default: true): True to pin, false to unpin
- **Response:** See [`ConversationActionResponse`](./schemas.md#conversationactionresponse) schema
  - `success` (bool): Operation success status
  - `conversation_id` (str): Conversation identifier
  - `message` (str): Success or error message
- **Authentication:** Required
- **Error Codes:** 400 (Bad Request), 404 (Conversation Not Found)

---

### 5. Delete Conversation

- **DELETE** `/api/v2/conversations/{conversation_id}`
- **Description:** Soft delete a conversation (sets `is_deleted` flag to true).
- **Path Parameters:**
  - `conversation_id` (str, required): Conversation identifier
- **Response:** See [`ConversationActionResponse`](./schemas.md#conversationactionresponse) schema
  - `success` (bool): Operation success status
  - `conversation_id` (str): Conversation identifier
  - `message` (str): Success or error message
- **Authentication:** Required
- **Error Codes:** 400 (Bad Request), 404 (Conversation Not Found)
- **Note:** This is a soft delete operation; conversation remains in database but is hidden from user

---

### 6. Bulk Delete Conversations

- **DELETE** `/api/v2/conversations/bulk`
- **Description:** Bulk delete multiple conversations in a single operation.
- **Request Body:** See [`BulkDeleteRequest`](./schemas.md#bulkdeleterequest) schema
  - `conversation_ids` (list[str], required): List of conversation identifiers to delete
- **Response:** See [`BulkActionResponse`](./schemas.md#bulkactionresponse) schema
  - `success` (bool): True if all deletions succeeded
  - `processed_count` (int): Number of successfully deleted conversations
  - `failed_count` (int): Number of failed deletion attempts
  - `failed_conversation_ids` (list[str]): List of conversation IDs that failed to delete
  - `message` (str): Summary message
- **Authentication:** Required
- **Error Codes:** 400 (Bad Request)
- **Example Request:**
```json
{
  "conversation_ids": ["abc123", "def456", "ghi789"]
}
```
- **Example Response:**
```json
{
  "success": true,
  "processed_count": 3,
  "failed_count": 0,
  "failed_conversation_ids": [],
  "message": "Bulk delete completed: 3 successful, 0 failed."
}
```

---

### 7. User Security Profile

- **GET** `/api/v2/user-security-profile`
- **Description:** Retrieve user security profile information including hierarchical geography and category access.
- **Response:**
  - `geography`: Geographic access level (Global, MU, BU, OU/Country, Region)
  - `category`: Category access restrictions or null for unrestricted
  - `is_databricks_available`: Boolean indicating Databricks connectivity status
- **Authentication:** Required
- **Business Logic:** Hierarchical access processing (Global > MU > BU > OU/Country > Region)
- **Related Documentation:** See [User Security Profile Service](./architecture.md#user-security-profile-service) for detailed access control logic

---

### 8. SDVS Service

- **POST** `/api/v2/sdvs`
- **Description:** Trigger SDVS workflow to synchronize schema, domain values, and glossary terms between Databricks and Knowledge Graph. This is a background job that processes asynchronously.
- **Request Body:** See [`SchemaConfigPayload`](./schemas.md#schemaconfigpayload) schema
  - `schemas` (list[CatalogSchemaConfig], required): List of catalog/schema configurations to process
- **Response:**
  - `message` (str): Job status message ("SDVS job started")
  - `status` (str): Processing status ("processing")
- **Authentication:** Required
- **Technical Details:**
  - Performs token exchange (Okta-to-Microsoft) for Databricks access
  - Fetches domain values from `attributedomains` table
  - Synchronizes glossary terms with Knowledge Graph API
  - Handles deduplication and batch processing (5 terms per batch) for API protection
  - Validates `catalog_name`, `schema_name`, and `config_name` against the shared security validator before constructing downstream Knowledge Graph requests to mitigate SSRF attempts
- **Related Documentation:** 
  - See [SDVS Service Documentation](./sdvs.md) for complete workflow details
  - See [Security Configuration](./configuration.md#security-validation) for identifier validation rules
- **Example Request:**
```json
{
  "schemas": [
    {
      "catalog_name": "my_catalog",
      "schema_name": "my_schema",
      "config_name": "my_config"
    }
  ]
}
```

- **POST** `/api/v2/sdvs/validate`
- **Description:** Validate SDVS configuration and connectivity between Databricks and Knowledge Graph.
- **Request Body:** See [`SchemaConfigPayload`](./schemas.md#schemaconfigpayload) schema
  - `schemas` (list[CatalogSchemaConfig], required): List of catalog/schema configurations to validate
- **Response:**
  - Validation status for domain values and schema metadata synchronization
  - Connectivity test results for both Databricks and Knowledge Graph endpoints
- **Authentication:** Required
- **Technical Details:**
  - Validates bi-directional sync capabilities
  - Tests SQL execution permissions on security schemas
  - Verifies Knowledge Graph API accessibility

---

### 9. WebSocket Endpoints

Real-time WebSocket connections for receiving response quality notifications and maintaining persistent communication between client and server.

#### 9.1 WebSocket Connection

- **WebSocket** `/ws/{conversation_id}`
- **Description:** Establish a persistent WebSocket connection for real-time notifications.
- **Parameters:**
  - `conversation_id` (path, required): The conversation identifier
  - `token` (query, required): Authorization token (can be empty string in test environments)
  - `user_email` (query, required): User's email address (can be empty string in test environments)
- **Connection Features:**
  - Automatic heartbeat every 5 seconds to maintain connection
  - Maximum connection duration of 300 seconds (5 minutes)
  - Reconnection logic with maximum 5 attempts (2 second delay between attempts)
  - Comprehensive message handling (ping/pong, connection tests, subscriptions)
  - Connection health monitoring and error recovery
  - Redis-based notification delivery via heartbeat checks
- **Server Message Types:**
  - `connection_established`: Welcome message with connection configuration
  - `heartbeat`: Regular connection health messages
  - `response_quality_alert`: Quality issue notifications from background review
  - `pong`: Response to client ping messages
  - `connection_test_response`: Response to connection tests
  - `subscription_confirmed`: Confirmation of notification subscription
- **Client Message Types:**
  - `ping`: Connection health check (JSON: `{"type": "ping", "timestamp": "..."}` or text: `"ping"`)
  - `connection_test`: Test connection status (`{"type": "connection_test"}`)
  - `subscribe_notifications`: Subscribe to notification types (`{"type": "subscribe_notifications", "notification_types": ["response_issue"]}`)
- **Authentication:** Token and user_email required via query parameters
- **Error Codes:**
  - 1000: Normal closure
  - 1008: Policy violation (authentication failed)
  - 1001: Going away (timeout)
  - 1011: Internal error

**Example Connection (JavaScript):**
```javascript
const socket = new WebSocket(`wss://api-domain/ws/abc123?token=your-token&user_email=user@example.com`);

socket.onmessage = (event) => {
    const data = JSON.parse(event.data);
    console.log('Received:', data.type, data);
};

// Send ping
socket.send(JSON.stringify({type: "ping", timestamp: new Date().toISOString()}));
```

**Example Quality Alert Notification:**
```json
{
    "type": "response_quality_alert",
    "subtype": "quality_issues_detected",
    "conversation_id": "abc123",
    "timestamp": "2025-09-10T10:30:00Z",
    "priority": "high",
    "summary": "2 quality issues detected in your response (1 high priority)",
    "details": {
        "issues": [
            {
                "id": "issue_1",
                "type": "factual_inconsistency",
                "title": "Factual Inconsistency Detected",
                "description": "The summary states 15% growth but the data shows 12%",
                "severity": "high",
                "evidence": "Summary: 15%, Data table: 12%",
                "impact": "May lead to incorrect business decisions",
                "user_friendly_explanation": "There's a mismatch between your summary and the actual data",
                "recommended_action": "Please verify the calculation or ask for clarification"
            }
        ],
        "suggestion": "Please review the calculations and ensure data consistency",
        "action_items": ["Verify data calculations", "Check source data accuracy"],
        "confidence": "high"
    },
    "metadata": {
        "issue_count": 2,
        "severity_breakdown": {"high": 1, "medium": 1, "low": 0},
        "issue_categories": ["factual_inconsistency", "completeness_issue"],
        "notification_id": "abc123_1725966600"
    },
    "display_options": {
        "show_immediately": true,
        "auto_dismiss": false,
        "dismiss_timeout": 0,
        "icon": "warning",
        "color": "#ff6b6b"
    }
}
```

#### 9.2 Connection Status

- **GET** `/ws/status/{conversation_id}`
- **Description:** Get current WebSocket connection status for a user and conversation.
- **Parameters:**
  - `conversation_id` (path, required): The conversation identifier
- **Headers:**
  - `X-Authorization-Token` or `x-authorization-token` (required): Bearer token (can be empty string in test environments)
  - `X-User-Email` or `x-user-email` (required): User's email address (can be empty string in test environments)
- **Response:**
  - `is_connected` (bool): Whether user is currently connected to the conversation
  - `total_user_connections` (int): Total active connections for the user
  - `all_user_conversations` (array): List of all active conversation IDs for the user
  - `timestamp` (str): Current timestamp
- **Authentication:** Required via headers (follows standard API authentication pattern)
- **Error Codes:** 401 (Unauthorized), 500 (Internal Error)
- **Example Response:**
```json
{
    "conversation_id": "abc123",
    "user_email": "user@example.com",
    "is_connected": true,
    "total_user_connections": 2,
    "all_user_conversations": ["abc123", "def456"],
    "timestamp": "2025-09-10T10:30:00Z"
}
```

#### 9.3 WebSocket Health Check

- **GET** `/ws/health`
- **Description:** Health check endpoint for WebSocket service with connection metrics.
- **Response:**
  - Service health status and configuration
  - Active connection and user statistics
  - WebSocket service configuration details
- **Authentication:** Not required
- **Example Response:**
```json
{
    "status": "healthy",
    "service": "websocket",
    "active_connections": 15,
    "connected_users": 8,
    "timestamp": "2025-09-10T10:30:00Z",
    "configuration": {
        "heartbeat_interval": 5,
        "connection_timeout": 300,
        "max_reconnection_attempts": 5,
        "reconnection_delay": 2
    }
}
```

#### 9.4 Force Reconnection

- **POST** `/ws/reconnect/{conversation_id}`
- **Description:** Trigger reconnection for a specific user and conversation.
- **Parameters:**
  - `conversation_id` (path, required): The conversation identifier
  - `force` (query, optional, default: false): Force disconnect existing connection
- **Headers:**
  - `X-Authorization-Token` or `x-authorization-token` (required): Bearer token (can be empty string in test environments)
  - `X-User-Email` or `x-user-email` (required): User's email address (can be empty string in test environments)
- **Response:**
  - Reconnection status and instructions
  - Connection information and recommended timing
- **Authentication:** Required via headers (follows standard API authentication pattern)
- **Error Codes:** 401 (Unauthorized), 500 (Internal Error)
- **Use Cases:**
  - Clean up stale connections
  - Force reconnection after network issues
  - Reset connection state
- **Example Response:**
```json
{
    "conversation_id": "abc123",
    "user_email": "user@example.com",
    "was_connected": true,
    "forced_disconnect": true,
    "reconnection_url": "/ws/abc123",
    "recommended_delay": 2,
    "timestamp": "2025-09-10T10:30:00Z"
}
```

#### 9.5 WebSocket Endpoint Troubleshooting

**Common Issues and Solutions:**

**403 Forbidden Error:**
- **Issue**: Trying to connect to `/ws/status/{conversation_id}` as a WebSocket
- **Solution**: Use `/ws/{conversation_id}` for WebSocket connections; `/ws/status/{conversation_id}` is an HTTP GET endpoint
- **Correct Usage:**
  ```javascript
  // WRONG - This is an HTTP endpoint, not WebSocket
  const wrongSocket = new WebSocket('ws://host/ws/status/123?user_email=user%40example.com');
  
  // CORRECT - This is the WebSocket endpoint
  const correctSocket = new WebSocket('ws://host/ws/123?token=your-token&user_email=user%40example.com');
  ```

**Authentication Errors:**
- **WebSocket Connection** (`/ws/{conversation_id}`): Use query parameters `token` and `user_email`
- **HTTP Endpoints** (`/ws/status/`, `/ws/reconnect/`): Use headers `X-Authorization-Token` and `X-User-Email`

**URL Encoding:**
- The `%40` symbol in URLs is normal encoding for `@` in email addresses
- This is not the cause of connection issues

**Endpoint Summary:**
- **WebSocket Connection:** `ws://host/ws/{conversation_id}?token=TOKEN&user_email=EMAIL`
- **Connection Status:** `GET /ws/status/{conversation_id}` (with headers)
- **Health Check:** `GET /ws/health` (no auth required)
- **Force Reconnection:** `POST /ws/reconnect/{conversation_id}` (with headers)

---

### 10. Health Check

- **GET** `/alive_check`
- **Description:** Health check endpoint to verify service availability.
- **Response:**
  - Simple JSON message confirming service is running: `{"message": "Your service is running fine!!"}`
- **Authentication:** Not required

---

## Response Quality Review System

The service includes an automated background response review system that analyzes query responses for quality issues and sends real-time notifications via WebSocket connections when problems are detected.

**Related Feature:** This system is part of the [Background Response Review](#1-execute-query) feature mentioned in the Execute Query endpoint.

### Background Review Process

1. **Trigger**: Automatically initiated after each successful query execution (non-blocking)
2. **Analysis**: LLM-based quality assessment analyzing:
   - Factual consistency between data and summary
   - Completeness of information
   - Clarity of explanations
   - Calculation accuracy
   - Context matching with original query
3. **Notification**: WebSocket notification sent to connected clients if issues are detected
4. **Non-blocking**: Review happens in background without affecting query response time
5. **Configurable**: Feature can be enabled/disabled via configuration flags

### How It Works

```
User Query → Query Execution (returns immediately) → Response Sent to User
                                                    ↓
                                    Background Review Process (async)
                                                    ↓
                                    Issues Detected? → WebSocket Notification
```

**Important:** Users must establish a WebSocket connection to receive quality alerts. See [WebSocket Endpoints](#9-websocket-endpoints) for connection details.

### Quality Issue Categories

- **`factual_inconsistency`**: Data contradictions or inaccuracies between summary and source data
- **`completeness_issue`**: Missing critical information that should be included in the response
- **`clarity_issue`**: Unclear or confusing explanations that may mislead users
- **`calculation_error`**: Mathematical or computational mistakes in data processing
- **`context_mismatch`**: Response doesn't adequately address the original query intent

### Notification Priority Levels

Notification priority is automatically calculated based on issue severity and count:

- **Critical**: Severe issues affecting data integrity or business decisions (triggers when critical severity issues exist)
- **High**: Critical issues requiring immediate attention (1+ high severity issues)
- **Medium**: Important issues that should be addressed (2+ medium severity issues, no high severity)
- **Low**: Minor issues that can be noted for improvement (1 medium severity or multiple low severity issues)

**Priority Calculation Logic:**
1. Check for any critical severity issues → Priority: Critical
2. Check for 1+ high severity issues → Priority: High
3. Check for 2+ medium severity issues → Priority: Medium
4. Otherwise → Priority: Low

### Notification Display Options

- **Show Immediately**: High/critical priority notifications display instantly
- **Auto Dismiss**: Low priority notifications automatically dismiss after timeout
- **Dismiss Timeout**: Configurable timeout based on priority level (0 = manual dismiss)
- **Visual Indicators**: Color coding and icons based on severity

## Client Integration Guide

### Overview
This section provides comprehensive JavaScript examples for integrating with the PEP FPA Cockpit GenAI service WebSocket API. The examples cover connection management, notification handling, and complete client implementation patterns.

For complete implementation details and additional features, refer to the full client examples in [`client_examples.js`](./client_examples.js).

### Basic WebSocket Connection

**Simple Connection Example:**
```javascript
const socket = new WebSocket(`wss://api-domain/ws/${conversationId}?token=${token}&user_email=${userEmail}`);

socket.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.type === 'response_quality_alert') {
        displayQualityAlert(data);
    }
};
```

### Advanced Integration Examples

For production applications, we recommend using the comprehensive client classes provided in the complete integration examples.

#### WebSocket Manager with Reconnection
```javascript
class CockpitWebSocketManager {
    constructor(baseUrl, conversationId, authToken, userEmail) {
        this.baseUrl = baseUrl;
        this.conversationId = conversationId;
        this.authToken = authToken;
        this.userEmail = userEmail;
        this.socket = null;
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 5;
        this.eventHandlers = new Map();
    }

    async connect() {
        const wsUrl = `${this.baseUrl}/ws/${this.conversationId}?token=${encodeURIComponent(this.authToken)}&user_email=${encodeURIComponent(this.userEmail)}`;
        this.socket = new WebSocket(wsUrl);
        
        this.socket.onopen = this.handleOpen.bind(this);
        this.socket.onmessage = this.handleMessage.bind(this);
        this.socket.onclose = this.handleClose.bind(this);
        this.socket.onerror = this.handleError.bind(this);
    }

    handleMessage(event) {
        const data = JSON.parse(event.data);
        switch (data.type) {
            case 'response_quality_alert':
                this.emit('qualityAlert', data);
                break;
            case 'connection_acknowledged':
                this.emit('connectionAck', data);
                break;
            case 'pong':
                this.emit('pong', data);
                break;
        }
    }
}
```

#### Notification Display Manager
```javascript
class NotificationManager {
    constructor(containerId = 'notification-container') {
        this.container = document.getElementById(containerId) || this.createContainer();
        this.notifications = new Map();
        this.defaultTimeouts = {
            low: 5000,
            medium: 8000,
            high: 0,     // Manual dismiss only
            critical: 0  // Manual dismiss only
        };
    }

    displayQualityAlert(alertData) {
        const notification = this.createNotificationElement(alertData);
        this.container.appendChild(notification);
        
        // Auto-dismiss based on priority
        const timeout = this.defaultTimeouts[alertData.priority];
        if (timeout > 0) {
            setTimeout(() => this.dismissNotification(notification.id), timeout);
        }
    }

    createNotificationElement(alertData) {
        const notification = document.createElement('div');
        notification.className = `notification priority-${alertData.priority}`;
        
        const styles = this.getNotificationStyles(alertData.priority);
        notification.style.cssText = styles;
        
        notification.innerHTML = this.createNotificationContent(alertData);
        return notification;
    }
}
```

#### Complete Client Implementation
```javascript
class CockpitClient {
    constructor(config) {
        this.config = config;
        this.wsManager = null;
        this.notificationManager = new NotificationManager();
    }

    async initialize(conversationId) {
        this.wsManager = new CockpitWebSocketManager(
            this.config.wsBaseUrl,
            conversationId,
            this.config.authToken,
            this.config.userEmail
        );

        this.wsManager.on('qualityAlert', (data) => {
            this.notificationManager.displayQualityAlert(data);
        });

        await this.wsManager.connect();
    }

    async executeQuery(query, conversationId) {
        // Ensure WebSocket connection
        if (!this.wsManager || this.wsManager.connectionState !== 'connected') {
            await this.initialize(conversationId);
        }

        // Execute query via REST API
        const response = await fetch(`${this.config.apiBaseUrl}/api/v2/execute_query`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Authorization-Token': this.config.authToken,
                'X-User-Email': this.config.userEmail
            },
            body: JSON.stringify({
                conversation_id: conversationId,
                query: query
            })
        });

        return await response.json();
    }
}
```

### Usage Example
```javascript
// Initialize client
const client = new CockpitClient({
    apiBaseUrl: 'https://your-api-domain.com',
    wsBaseUrl: 'wss://your-api-domain.com',
    authToken: 'your-auth-token',
    userEmail: 'user@example.com'
});

// Execute query with automatic notification handling
const result = await client.executeQuery('Show me sales data for Q1', 'conversation-123');
console.log('Query result:', result);
```

### Integration Requirements

1. **WebSocket Connection**: Establish connection before submitting queries
2. **Authentication**: Include token and user email in connection URL
3. **Message Handling**: Implement proper message type routing
4. **Reconnection Logic**: Handle connection drops with exponential backoff
5. **Notification Display**: Implement priority-based notification system
6. **Error Handling**: Gracefully handle connection and message errors

### Notification Priorities and Behavior

- **Low Priority**: Auto-dismiss after 5 seconds, blue styling
- **Medium Priority**: Auto-dismiss after 8 seconds, yellow styling
- **High Priority**: Manual dismiss only, red styling
- **Critical Priority**: Manual dismiss only, dark red styling with bold text

### CSS Styling Recommendations
```css
.notification {
    margin-bottom: 10px;
    padding: 16px;
    border-radius: 8px;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
    transition: all 0.3s ease-in-out;
}

.notification.priority-low {
    background: #f0f9ff;
    border-left: 4px solid #0ea5e9;
    color: #0c4a6e;
}

.notification.priority-critical {
    background: #7c2d12;
    border-left: 4px solid #dc2626;
    color: white;
    font-weight: 600;
}
```

For complete implementation details and additional features, refer to the full client examples in [`client_examples.js`](./client_examples.js).

**Connection Management**: 
- Maintain persistent connections for real-time notifications
- Implement reconnection logic for network interruptions
- Handle heartbeat messages (every 5 seconds) for connection health monitoring

---

## Error Handling

All endpoints return structured error responses for failure scenarios.

- **Standard Error Response Format:**
  - `error` (str): Error type (e.g., "Invalid request", "Not Found")
  - `message` (str): Detailed error message
  - `traceback` (str, only in 500 errors): Full stack trace for debugging (when available)
- **Common HTTP Status Codes:**
  - `400 Bad Request`: Invalid input, validation errors, or malformed requests
  - `401 Unauthorized`: Missing or invalid authentication credentials
  - `404 Not Found`: Resource not found (conversation, message, etc.)
  - `500 Internal Server Error`: Unexpected server-side errors
- **500 Internal Server Error** responses include detailed traceback information for debugging
- **Token Exchange Failures:** Return fallback responses with `authentication_error` intent in BackendData
- **Warehouse Unavailability:** Handled gracefully with automated startup attempts (non-blocking)
- **SQL Execution Errors:** Captured in individual query results with `status: "failed"` and `error` field populated
- **WebSocket Errors:** Use WebSocket close codes (1000, 1001, 1008, 1011) with descriptive messages

**Error Response Schema:** See [`ErrorResponse`](./schemas.md#errorresponse) and [`NotFoundResponse`](./schemas.md#notfoundresponse) schemas

---

## Example Error Response

```json
{
  "error": "Invalid request",
  "message": "Missing required field: query"
}
```

---

## Runnable Scripts

### llama_run.py

- **Location:** `runnables/llama_run.py`
- **Description:** Command-line script to execute a prompt against the Llama model (PepXLlama) using project configuration.
- **Usage:**
  - Run from terminal with prompt: `python runnables/llama_run.py "Your prompt here"`
  - Or run interactively without arguments: `python runnables/llama_run.py` (will prompt for input)
- **Authentication:**
  - Uses bearer token from environment variable `LLAMA_BEARER_TOKEN` (defaults to `test-token` for local testing)
- **Configuration:**
  - Uses project's Pydantic settings from `app.utils.keyvault_secrets.get_settings()`
  - Leverages the same LLM service class (`PepXLlama`) used in production
- **Logging:**
  - Uses Loguru logger for structured logging with the same configuration as the main application
- **Output:**
  - Prints the LLM response to the console
  - Response structure matches the [`SummaryResponse`](./schemas.md#summaryresponse) schema
- **Error Handling:**
  - Comprehensive error logging and user-friendly error messages
  - Handles LLM service failures gracefully
- **Use Cases:**
  - Testing LLM prompts without starting the full web service
  - Debugging prompt engineering and response formatting
  - Validating LLM connectivity and configuration

**Example Usage:**
```bash
# With prompt argument
python runnables/llama_run.py "Summarize sales data for Q4 2024"

# Interactive mode
python runnables/llama_run.py
# (will prompt): Enter your prompt: _
```

---

## Testing Infrastructure

The service includes comprehensive test coverage for all major components, with special focus on the WebSocket infrastructure.

### Unit Tests for WebSocket Infrastructure

#### ConnectionManager Test Suite
- **File:** `tests/test_connection_manager.py`
- **Purpose:** Comprehensive testing of WebSocket connection management and lifecycle
- **Coverage:** 32 test cases covering 100% of ConnectionManager methods
- **Test Categories:**
  - **Connection Lifecycle**: `connect()`, `disconnect()`, and `cleanup_user()` operations
  - **Notification System**: `send_notification()` and `broadcast_to_user()` functionality
  - **Status Queries**: Connection counting, user management, and connection verification
  - **Error Handling**: Exception scenarios, WebSocket failures, and graceful degradation
  - **Edge Cases**: Special characters in IDs, empty messages, concurrent operations

#### Test Framework Integration
- **Framework:** pytest 8.2.1 with pytest-asyncio for async test support
- **Async Testing Pattern:** All async tests use `@pytest.mark.asyncio` decorator
- **Mocking Strategy:** 
  - `AsyncMock` for WebSocket async methods (`accept`, `send_json`, `close`)
  - `MagicMock(spec=WebSocket)` for WebSocket object structure validation
  - Custom `FaultyDict` class for exception scenario testing
- **Test Data Patterns:**
  - User IDs: Email format strings (e.g., `user@example.com`)
  - Conversation IDs: Descriptive string identifiers (e.g., `conversation_123`)
  - Messages: JSON-compatible dictionary structures matching real notification formats

#### Test Execution
- **Command:** `pytest tests/test_connection_manager.py -v`
- **Coverage Report:** `pytest tests/test_connection_manager.py --cov=app.utils.websocket_manager`
- **Results:** All 32 test cases pass, validating complete ConnectionManager functionality
- **Validation:** All connection management scenarios tested including failure modes and edge cases

### API Endpoint Tests
- **File:** `tests/test_queries.py`
- **Coverage:** Query execution endpoint testing with authentication validation
- **Pattern:** Uses FastAPI `TestClient` for endpoint integration testing
- **Authentication Testing:** Validates required headers (`X-Authorization-Token`, `X-User-Email`)
- **Mocking:** External dependencies (Databricks, LLM services) are mocked for isolated testing

### Running Tests
```bash
# Run all tests
pytest

# Run specific test file
pytest tests/test_connection_manager.py

# Run with coverage report
pytest --cov=app --cov-report=html

# Run async tests only
pytest -k "asyncio"
```

---

_Last updated: October 23, 2025_
