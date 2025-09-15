# API Reference Documentation

## Overview

This document provides a comprehensive reference for all public API endpoints exposed by the Cockpit GenAI Restricted Query Service. All endpoints require authentication via bearer token and user email headers.

---

## Authentication

- **Headers Required:**
  - `X-Authorization-Token`: Bearer token for authentication (can be empty string in test environments)
  - `X-User-Email`: User's email address (can be empty string)
- **All endpoints require these headers.**
- **Token Exchange:** The service performs automatic Okta-to-Microsoft token exchange for Databricks access

---

## Endpoints

### 1. Execute Query

- **POST** `/api/v2/execute_query`
- **Description:** Submit a natural language business query and receive structured results and summaries.
- **Request Body:**
  - `query` (str, required): User's business question
  - `chat_title` (str, required): Title for the chat session
  - `conversation_id` (str, required): Conversation identifier
  - `message_id` (str, required): Message identifier
  - `show_summary` (bool, optional, default: false): Whether to return a narrative summary
  - `is_test_suite` (bool, optional, default: false): For test automation
  - `schema_name` (str, optional, default: "sem_glbl_fincl_cpgpt_dev"): Target schema
- **Response:**
  - `backend_response`: Backend processing details (BackendResponse object)
    - `status` (str): Response status
    - `data` (BackendData): Contains message_id, question, framed_question, intent, glossary, answer, dashboards, sql_query, exec_time, etc.
  - `sql_outputs`: List of SQL query results grouped by sub-master **with comprehensive critical analysis**
    - Each group contains `group_label` (str) and `queries` array with SQLQueryResult objects
    - SQLQueryResult includes: user_query, sql_query, response, assumptions, status, error (if any), is_empty flag
    - **ENHANCED:** `critical_analysis` field in each query now contains:
      - `sql_generation_analysis`: Analysis of SQL query adherence to requirements
        - `adherence_score`: "PASS", "PARTIAL", "FAIL", "UNKNOWN", or "ERROR"
        - `analysis_details`: Detailed explanation of SQL quality assessment
        - `issues_found`: Array of specific issues identified
        - `recommendations`: Array of improvement suggestions
        - `scenario`: Business scenario context
        - `report_type`: Report type context
      - `sql_execution_analysis`: Analysis of SQL execution output errors
        - `has_errors`: Boolean indicating presence of errors
        - `error_types`: Array of error categories (EXECUTION_FAILURE, SYNTAX_ERROR, etc.)
        - `error_details`: Comprehensive explanation of issues identified
        - `impact_assessment`: How errors affect business results and reliability
        - `status`: Execution status
        - `is_empty`: Whether the result set is empty
  - `summary_response`: LLM-generated summary with intelligent scaling (SummaryResponse object)
    - `answer`: User-facing text with intelligently scaled numeric values (preserves years/quarters/months)
    - `calculations`, `chart_data`: Raw unscaled data for accuracy
    - `scaling_metadata`: Details about what scaling was applied
    - `raw_data`: Original unscaled content for follow-up processing
    - `critical_analysis`: **NEW** Overall critical analysis summary text
  - `time_taken`: Timing metrics including total execution time, backend time, SQL execution time, LLM time, token exchange time, **and critical analysis time**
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
          "response": {...},
          "is_empty": false,
          "critical_analysis": {
            "adherence_score": "PASS",
            "analysis_details": "Query effectively addresses the business requirements with appropriate filtering and aggregation for Net Revenue in Europe sector for Dec YTD 2024.",
            "issues_found": [],
            "recommendations": ["Consider adding an index on geography and period columns for better performance"],
            "scenario": "Financial Analysis",
            "report_type": "Analytics"
          }
        }
      ]
    }
  ],
  "summary_response": {
    "answer": "Net Revenue in Europe sector for Dec YTD 2024 shows...",
    "critical_analysis": "=== CRITICAL ANALYSIS SUMMARY ===\n\nOverall Assessment: System is performing well with high-quality queries and reliable execution\n\nKey Metrics:\n• Critical Issues: 0\n• Warnings: 0\n• Queries Analyzed: 1\n• Outputs Analyzed: 1\n\nSQL Query Analysis:\n  1. Retrieve Net Revenue for Europe sector in Dec YTD 2024...\n     Status: PASS\n     Details: Query effectively addresses the business requirements\n\nRecommendations:\n  1. System is performing well - maintain current quality standards\n\nAnalysis completed in 2.34s using llama-3.3-70b-optimized"
  },
  "time_taken": {
    "total_backend_time": 1.23,
    "sql_exec_time": 0.45,
    "summary_api_time": 0.67,
    "Critical Analysis": 2.34,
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
- **Response:**
  - `conversations`: List of conversation objects with conversationId, userId, chatTitle, dateCreated
- **Authentication:** Required
- **Notes:**
  - Conversations are filtered by `dateCreated >= (current_date - days_limit)` at the MongoDB query level for optimal performance
  - Results are sorted by pinned status first, then by date created (newest first)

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
- **Authentication:** Required

---

### 4. User Security Profile

- **GET** `/api/v2/user-security-profile`
- **Description:** Retrieve user security profile information including hierarchical geography and category access.
- **Response:**
  - `geography`: Geographic access level (Global, MU, BU, OU/Country, Region)
  - `category`: Category access restrictions or null for unrestricted
  - `is_databricks_available`: Boolean indicating Databricks connectivity status
- **Authentication:** Required
- **Business Logic:** Hierarchical access processing (Global > MU > BU > OU/Country > Region)

---

### 5. SDVS Service

- **GET** `/api/v2/sdvs`
- **Description:** Trigger SDVS workflow to synchronize schema, domain values, and glossary terms between Databricks and Knowledge Graph.
- **Response:**
  - Status of SDVS operations (post_terms_response, update_terms_response, etc.)
  - Batch processing results (processes glossary terms in batches of 5)
- **Authentication:** Required
- **Technical Details:**

  - Performs token exchange (Okta-to-Microsoft) for Databricks access
  - Fetches domain values from `attributedomains` table
  - Synchronizes glossary terms with Knowledge Graph API
  - Handles deduplication and batch processing for API protection

- **GET** `/api/v2/sdvs/validate`
- **Description:** Validate SDVS configuration and connectivity between Databricks and Knowledge Graph.
- **Response:**
  - Validation status for domain values and schema metadata synchronization
  - Connectivity test results for both Databricks and Knowledge Graph endpoints
- **Authentication:** Required
- **Technical Details:**
  - Validates bi-directional sync capabilities
  - Tests SQL execution permissions on security schemas
  - Verifies Knowledge Graph API accessibility

---

### 6. WebSocket Endpoints

Real-time WebSocket connections for receiving response quality notifications and maintaining persistent communication between client and server.

#### 6.1 WebSocket Connection

- **WebSocket** `/ws/{conversation_id}`
- **Description:** Establish a persistent WebSocket connection for real-time notifications.
- **Parameters:**
  - `conversation_id` (path, required): The conversation identifier
  - `token` (query, required): Authorization token (can be empty string in test environments)
  - `user_email` (query, required): User's email address (can be empty string in test environments)
- **Connection Features:**
  - Automatic heartbeat every 30 seconds to maintain connection
  - Reconnection logic with maximum 5 attempts
  - Comprehensive message handling (ping/pong, connection tests, subscriptions)
  - Connection health monitoring and error recovery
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

#### 6.2 Connection Status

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

#### 6.3 WebSocket Health Check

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
        "heartbeat_interval": 30,
        "connection_timeout": 300,
        "max_reconnection_attempts": 5,
        "reconnection_delay": 2
    }
}
```

#### 6.4 Force Reconnection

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

#### 6.5 WebSocket Endpoint Troubleshooting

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

### 7. Health Check

- **GET** `/alive_check`
- **Description:** Health check endpoint to verify service availability.
- **Response:**
  - Simple status message confirming service is running
- **Authentication:** Not required

---

## Response Quality Review System

The service includes an automated background response review system that analyzes query responses for quality issues and sends real-time notifications via WebSocket connections.

### Background Review Process

1. **Trigger**: Automatically initiated after each successful query execution
2. **Analysis**: LLM-based quality assessment analyzing:
   - Factual consistency between data and summary
   - Completeness of information
   - Clarity of explanations
   - Calculation accuracy
   - Context matching with original query
3. **Notification**: WebSocket notification sent if issues are detected
4. **Non-blocking**: Review happens in background without affecting query response time

### Quality Issue Categories

- **`factual_inconsistency`**: Data contradictions or inaccuracies between summary and source data
- **`completeness_issue`**: Missing critical information that should be included in the response
- **`clarity_issue`**: Unclear or confusing explanations that may mislead users
- **`calculation_error`**: Mathematical or computational mistakes in data processing
- **`context_mismatch`**: Response doesn't adequately address the original query intent

### Notification Priority Levels

- **High**: Critical issues requiring immediate attention (1+ high severity issues)
- **Medium**: Important issues that should be addressed (2+ medium severity issues)  
- **Low**: Minor issues that can be noted for improvement
- **Critical**: Severe issues affecting data integrity or business decisions

### Notification Display Options

- **Show Immediately**: High/critical priority notifications display instantly
- **Auto Dismiss**: Low priority notifications automatically dismiss after timeout
- **Dismiss Timeout**: Configurable timeout based on priority level (0 = manual dismiss)
- **Visual Indicators**: Color coding and icons based on severity

## Client Integration Guide

### Overview
This section provides comprehensive JavaScript examples for integrating with the PEP FPA Cockpit GenAI service WebSocket API. The examples cover connection management, notification handling, and complete client implementation patterns.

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

For production applications, we recommend using the comprehensive client classes provided in the complete integration examples. See `docs/client_examples.js` for full implementation.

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

For complete implementation details and additional features, refer to the full client examples in `docs/client_examples.js`.

**Connection Management**: 
- Maintain persistent connections for real-time notifications
- Implement reconnection logic for network interruptions
- Handle heartbeat messages for connection health monitoring

---

## Error Handling

- All endpoints return structured error responses with `error`, `message`, and (for 500) `traceback` fields.
- Common error codes: 400 (validation), 401 (auth), 404 (not found), 500 (internal error)
- **500 Internal Server Error** responses include detailed traceback information for debugging
- **Token Exchange Failures** return fallback responses with authentication_error intent
- **Warehouse Unavailability** is handled gracefully with automated startup attempts
- **SQL Execution Errors** are captured in individual query results with status and error fields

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
  - Run from terminal: `python runnables/llama_run.py "Your prompt here"`
  - Or run and enter a prompt interactively if no argument is provided.
- **Authentication:**
  - Uses bearer token from environment variable `LLAMA_BEARER_TOKEN` (defaults to `test-token` for local testing).
- **Logging:**
  - Uses Loguru logger for structured logging.
- **Output:**
  - Prints the LLM response to the console. The response structure matches the `SummaryResponse` schema documented in `docs/schemas.md`.
- **Error Handling:**
  - Errors are logged and printed in a user-friendly format.

---

## Testing Infrastructure

### Unit Tests for WebSocket Infrastructure

#### ConnectionManager Test Suite
- **File:** `tests/test_connection_manager.py`
- **Coverage:** Comprehensive testing of WebSocket connection management
- **Test Categories:**
  - **Connection Lifecycle**: `connect()`, `disconnect()`, and `cleanup_user()` operations
  - **Notification System**: `send_notification()` and `broadcast_to_user()` functionality
  - **Status Queries**: Connection counting, user management, and connection verification
  - **Error Handling**: Exception scenarios, WebSocket failures, and graceful degradation
  - **Edge Cases**: Special characters in IDs, empty messages, concurrent operations

#### Test Framework Integration
- **Framework:** pytest with asyncio support (`@pytest.mark.asyncio`)
- **Mocking Strategy:** 
  - `AsyncMock` for WebSocket async methods (accept, send_json, close)
  - `MagicMock(spec=WebSocket)` for WebSocket object structure
  - Custom `FaultyDict` class for exception testing
- **Test Data Patterns:**
  - User IDs: Email format strings
  - Conversation IDs: Descriptive string identifiers
  - Messages: JSON-compatible dictionary structures

#### Test Execution
- **Command:** `pytest tests/test_connection_manager.py`
- **Results:** 32 test cases, 100% method coverage
- **Validation:** All connection management scenarios tested including failure modes

---

_Last updated: January 28, 2025_
