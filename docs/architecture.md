# System Architecture Documentation

## Overview
This document describes the high-level architecture, main modules, and data flow of the Cockpit GenAI Restricted Query Service. The system is designed for extensibility, security, and robust analytics using FastAPI, LLMs, and Azure services.

---

## High-Level Architecture
- **FastAPI Application**: Entry point for all API requests, with modular routers for queries, chat history, SDVS operations, and **WebSocket connections**.
- **Service Layer**: Encapsulates business logic for query execution, SDVS workflows, chat history, and LLM orchestration.
- **Models & Schemas**: Pydantic models for request/response validation, internal data handling, and **WebSocket message formats**.
- **Utilities**: Logging, key vault integration, dataframe conversion, markdown formatting, and **WebSocket connection management**.
- **Configuration**: Centralized app configuration, environment variable management, CORS setup, and **feature toggles for new components**.
- **Deployment**: Dockerized, non-root user, Azure Key Vault integration, environment-based config.

---

## Main Modules & Interactions
- `run.py`: Application entrypoint, loads config, includes routers (including **WebSocket router**).
- `app/routers/queries.py`: Handles `/api/v2/execute_query` endpoint, manages warehouse state and response formatting.
- `app/routers/chat_history.py`: Manages chat history endpoints (see [API Reference](api_reference.md#4-chat-history-endpoints)).
- `app/routers/sdvs.py`: Exposes SDVS sync and validation endpoints (see [SDVS Service Documentation](sdvs.md)).
- `app/routers/user_security_profile.py`: User security profile management and hierarchical access control (see [API Reference](api_reference.md#5-user-security-profile)).
- **`app/routers/websockets.py`**: Handles WebSocket connections for real-time notifications with lifecycle management, heartbeat (5-second intervals), and reconnection support (max 5 attempts with 2-second delay).
- `app/services/query_service.py`: Orchestrates query parsing, SQL execution, LLM prompt generation, and summary response.
- `app/services/sdvs_service_v2.py`: Handles SDVS workflow for schema/domain/glossary sync, batch processing, and error handling (see [SDVS Service Documentation](sdvs.md)).
- `app/services/query_llama.py`: Integrates with LLMs (PepXLlama service), constructs prompts, parses responses.
- `app/services/background_reflection_service.py`: Handles asynchronous background reflection processes with parallel dual-task execution (external endpoint calls + LLM-based summary quality analysis), stores results in MongoDB, and sends WebSocket notifications.
- `app/services/text_scaling_service.py`: Intelligent text scaling for numeric values with time protection and metadata tracking (see [Scaling System Documentation](scaling_system.md)).
- `app/services/summary_service.py`: Summary generation orchestration with text scaling integration and raw data preservation.
- `app/services/user_security_profile.py`: User security profile retrieval and hierarchical access control processing.
- `app/services/chat_history.py`: Chat history management for MongoDB and Redis persistence (see [Database Documentation](database.md)).
- `app/models/query.py`, `app/models/chat_history.py`: Pydantic models for all major API payloads and responses (see [Schemas Documentation](schemas.md)).
- `app/config/app_config.py`: App configuration, logging, middleware setup, and **WebSocket CORS configuration**.
- **`app/utils/websocket_manager.py`**: Centralized WebSocket connection management with user/conversation mapping, Redis-based notification queue for multi-pod scenarios, and automatic connection cleanup.
- `app/utils/mongo_connector.py`: MongoDB connection management and collection enums (see [Database Documentation](database.md)).
- `app/utils/redis_connector.py`: Redis connection management for session caching and WebSocket notification queue (see [Database Documentation](database.md)).
- `app/utils/keyvault_connector.py`, `app/utils/keyvault_secrets.py`: Azure Key Vault integration for secure secret management (see [Configuration Documentation](configuration.md)).
- `app/utils/logger.py`: Structured logging with file rotation, transaction/user context tracking (see [Configuration Documentation](configuration.md)).
- `app/utils/`: Additional utility functions for dataframe operations, token exchange, markdown formatting, and more.

---

## Enhanced Data Flow

### 1. Standard Query Processing
1. **User submits query** → FastAPI router (`/api/v2/execute_query`) → Warehouse state check (parallel execution via `asyncio.create_task()`) → Query service parses and orchestrates SQL → Results grouped and formatted → LLM prompt constructed → LLM generates summary with intelligent text scaling (only answer field scaled, raw data preserved) → **Response returned to user** with scaled summary, unscaled raw data, and metadata.

### 2. WebSocket Communication Flow
1. **Client connects** → WebSocket endpoint `/ws/{conversation_id}` → **Authentication via query parameters** (`token`, `user_email`) → **ConnectionManager stores connection** with user/conversation mapping.
2. **Connection lifecycle** → **Heartbeat messages (5-second intervals)** → **Redis notification check during heartbeat** → **Ping/pong support** → **Graceful disconnect handling** after 300 seconds (5 minutes) timeout or notification delivery.
3. **Notification delivery** → **Background processes** (e.g., reflection service) → **Notification sent to ConnectionManager** → **Local delivery or Redis queue storage** (if connection on different pod) → **Real-time WebSocket message or heartbeat delivery** → **Client UI update** → **Automatic connection closure** after notification with 4-second grace period.

### 3. Background Reflection Process
1. **Query execution completes** → **Background reflection task triggered** (non-blocking via `asyncio.create_task()`) → **Parallel dual-task execution**: (a) External endpoint call for reflections data + (b) LLM-based summary quality analysis → **Results combined** → **Stored in MongoDB** (assistant message updated with reflections object) → **WebSocket notification sent** (local delivery or Redis queue) → **Notification delivered** via active connection or during next heartbeat check.

### 4. Existing Flows
1. **SDVS workflow**: Triggered via API (`/api/v2/sdvs/*`), synchronizes schema/domain/glossary between SQL sources and knowledge graph with batch processing.
2. **Chat history**: Managed in MongoDB (persistent) and Redis (cache), accessible via `/api/v2/conversations` endpoints.


---

## New Architecture Components

### WebSocket Infrastructure

#### ConnectionManager (`app/utils/websocket_manager.py`)
- **Purpose**: Centralized management of WebSocket connections per user and conversation
- **Key Features**:
  - User/conversation mapping: `Dict[user_id, Dict[conversation_id, WebSocket]]` (case-insensitive user_id handling)
  - Connection lifecycle management (connect, disconnect, automatic cleanup)
  - Message broadcasting and targeted notifications
  - **Redis-based notification queue**: Stores notifications with TTL when connection not found locally (2-minute TTL for reflection notifications, 5-minute TTL for other types), delivered during next heartbeat check
  - **Multi-pod support**: Handles scenarios where WebSocket connections exist on different container instances
  - Connection status monitoring and health checks
  - Instance tracking via unique `instance_id` for debugging
- **Integration**: Global singleton instance (`connection_manager`) used by WebSocket router and background services
- **Data Storage**: In-memory connection storage with Redis fallback for cross-pod notification delivery
- **Key Methods**:
  - `connect()`: Establishes WebSocket connection and stores in user/conversation map
  - `disconnect()`: Removes connection and cleans up empty user dictionaries
  - `send_notification()`: Sends notification locally or queues in Redis with automatic connection closure for quality alerts
  - `check_and_send_pending_notification()`: Retrieves and delivers queued notifications during heartbeat checks
  - `get_connection_count()`, `get_user_count()`, `is_connected()`: Connection status queries

#### WebSocket Router (`app/routers/websockets.py`)
- **Purpose**: FastAPI router providing WebSocket endpoints for real-time communication
- **Endpoints**:
  - `GET /ws/{conversation_id}`: Main WebSocket connection with authentication and lifecycle management
  - `GET /ws/status/{conversation_id}`: Connection status monitoring (returns connection state, user connections count, conversation list)
  - `GET /ws/health`: WebSocket service health check with connection metrics (active connections, connected users, configuration details)
  - `POST /ws/reconnect/{conversation_id}`: Force reconnection trigger with optional connection cleanup
- **Connection Configuration**:
  - Heartbeat interval: 5 seconds (configurable via `HEARTBEAT_INTERVAL`)
  - Connection timeout: 300 seconds / 5 minutes (configurable via `CONNECTION_TIMEOUT`)
  - Max reconnection attempts: 5 (configurable via `MAX_RECONNECTION_ATTEMPTS`)
  - Reconnection delay: 2 seconds between attempts (configurable via `RECONNECTION_DELAY`)
- **Features**:
  - Query parameter authentication (`token`, `user_email`) with validation
  - Heartbeat mechanism with Redis notification check during each heartbeat
  - Message handling (ping/pong, connection tests, notification subscriptions)
  - Comprehensive error handling with appropriate WebSocket close codes (1000: normal, 1008: auth failure, 1001: timeout, 1011: internal error)
  - Structured logging with transaction and user context tracking
- **Message Types Supported**:
  - **Client → Server**: `ping`, `connection_test`, `subscribe_notifications`
  - **Server → Client**: `heartbeat`, `pong`, `connection_established`, `response_quality_alert`, `connection_closing`, `connection_timeout`, `connection_test_response`, `subscription_confirmed`
- **Connection Lifecycle**:
  1. Authentication validation via query parameters
  2. Connection establishment and welcome message
  3. Heartbeat loop with Redis notification checks
  4. Message processing (client messages and notifications)
  5. Graceful disconnection with cleanup (connection timeout, notification delivery, or client disconnect)
- **Key Functions**:
  - `send_heartbeat()`: Sends heartbeat and checks Redis for pending notifications
  - `handle_connection_lifecycle()`: Manages complete connection lifecycle with timeout tracking
  - `handle_client_message()`: Processes incoming client messages with type-based routing
  - `get_connection_error_code()`: Maps exceptions to appropriate WebSocket close codes

### Message Schema Architecture

#### WebSocket Message Types
- **Connection Management**: 
  - `heartbeat` (server → client): Regular connection health check with instance details
  - `ping`/`pong` (bidirectional): Connection liveness verification
  - `connection_test` (client → server): Connection status verification
  - `connection_established` (server → client): Welcome message with configuration details
  - `connection_closing` (server → client): Graceful disconnection notification
  - `connection_timeout` (server → client): Timeout warning before closure
  - `subscription_confirmed` (server → client): Notification subscription acknowledgment
- **Notifications**: 
  - `response_quality_alert` (server → client): Background process results with quality analysis (see [Schemas Documentation](schemas.md) for complete message structure)
  - Custom notification types can be added by extending message handlers
- **Status Monitoring**: 
  - Connection status responses (via `/ws/status/{conversation_id}` endpoint)
  - Health check responses (via `/ws/health` endpoint)
  - Reconnection responses (via `/ws/reconnect/{conversation_id}` endpoint)
- **Error Handling**: 
  - Standardized error messages with WebSocket close codes
  - Error context in disconnect messages (code, reason, timestamp)

### Background Reflection Service Architecture

#### Service Overview (`app/services/background_reflection_service.py`)
- **Purpose**: Asynchronous quality analysis of query responses after summary generation
- **Execution Model**: Non-blocking background task triggered via `asyncio.create_task()` from query controller
- **Key Features**:
  - Parallel dual-task execution using `asyncio.gather()` with exception handling
  - LLM-based summary quality evaluation using PepXLlama service (llama-3.3-70b-optimized model)
  - External endpoint integration for additional reflection data
  - MongoDB persistence for reflection results
  - WebSocket notification delivery with Redis fallback
  
#### Workflow Components
1. **External Endpoint Call** (`_call_get_reflections_endpoint()`):
   - Calls SQL generation service's `/api/v1/get_reflections` endpoint
   - Retrieves reflections from query decomposition and other pipeline steps
   - 30-second timeout with SSL context based on environment
   - Returns structured reflection data with timestamps and metadata

2. **LLM Quality Analysis** (`_perform_summary_reflection()`):
   - Retrieves reflection prompt template from MongoDB (or uses embedded default)
   - Fills prompt with user query, summary prompt, and summary output
   - Calls PepXLlama service with strict JSON output requirements
   - Parses LLM response and handles markdown code block removal
   - Returns quality assessment with `issue_found` boolean and comment

3. **Result Integration** (`_combine_reflection_results()`):
   - Merges endpoint reflections with LLM final reflection
   - Adds metadata (user_id, conversation_id, message_id, timestamp) to all reflections
   - Creates unified reflections object with consistent structure
   - Handles partial failures gracefully (missing data from either source)

4. **MongoDB Persistence** (`_save_reflection_to_chat_history()`):
   - Updates existing assistant message in ChatHistory collection
   - Adds reflections object to `content.summary_response.reflections` path
   - Uses `$set` operation to update specific message in messages array
   - Ensures data persistence before WebSocket notification

5. **WebSocket Notification**:
   - Sends `response_quality_alert` message via ConnectionManager
   - Includes complete reflection data in nested structure
   - Supports local delivery or Redis queue storage for cross-pod scenarios
   - Auto-closes connection after notification delivery (1s + 3s grace period)

#### Key Design Decisions
- **Exception Resilience**: `asyncio.gather()` with `return_exceptions=True` prevents single task failure from breaking entire process
- **Data Persistence First**: MongoDB update occurs before WebSocket notification to ensure data is never lost
- **Graceful Degradation**: Partial failures (e.g., endpoint timeout) don't prevent LLM analysis from completing
- **Non-Blocking Execution**: Background task runs independently, never delays main query response
- **Extensible Design**: Additional parallel tasks can be easily added to `execute_reflection_process()`

---

## Architectural Decisions & Patterns

### Existing Patterns
- **Separation of Concerns**: Routers, services, models, and utilities are modular and decoupled.
- **Batch Processing**: SDVS service processes glossary/domain values in batches for scalability.
- **Strict Authentication**: All endpoints require bearer token and user email.
- **Error Handling**: Centralized, with structured error responses and logging.
- **Extensibility**: New endpoints and business logic can be added with minimal changes.

### New Architectural Patterns

#### Real-Time Communication Layer
- **WebSocket Abstraction**: ConnectionManager provides clean interface for real-time messaging
- **Connection Lifecycle**: Structured connect/disconnect with proper cleanup and monitoring
- **Message Standardization**: Consistent message schemas across all WebSocket communications

#### Background Processing Architecture
- **Non-Blocking Design**: Background tasks (e.g., reflection service) triggered via `asyncio.create_task()` and never impact main query performance
- **Parallel Execution**: Dual-task execution using `asyncio.gather()` with `return_exceptions=True` for resilient parallel processing
  - Task 1: External endpoint call (`_call_get_reflections_endpoint()`) for reflections data from SQL generation service
  - Task 2: LLM-based summary quality analysis (`_perform_summary_reflection()`) using PepXLlama service
- **Result Integration**: Combined reflections stored in MongoDB (assistant message updated with reflections object) and sent via WebSocket
- **Graceful Degradation**: System continues normal operation if background services fail (errors logged, error notifications sent via WebSocket)
- **Feature Toggle Pattern**: Future capability for gradual rollout with runtime configuration (feature flags can be added to control reflection service activation)
- **Storage Strategy**: Reflections saved to MongoDB before WebSocket notification to ensure data persistence even if notification delivery fails

#### Scalability Considerations
- **Connection Pooling**: Efficient WebSocket connection management
- **Memory Management**: Proper cleanup of disconnected WebSocket connections
- **Error Isolation**: Component failures don't cascade to other system parts
- **Resource Monitoring**: Connection limits and health monitoring

---

## Technology Stack
- **Core Framework**: Python 3.10+, FastAPI 0.115.7, Pydantic 2.10.6, Uvicorn 0.34.0 (with 600s keep-alive timeout)
- **WebSocket Support**: `websockets==15.0.1` for real-time bidirectional communication
- **Data Processing**: Pandas 2.2.3, NumPy 2.2.2, NumExpr 2.10.2
- **HTTP & Async**: aiohttp 3.10.11, tenacity 8.3.0
- **Cloud Services**: Azure Key Vault, Azure Storage, Azure Identity
- **Databases**: 
  - MongoDB (Motor 3.4.0 for async operations, PyMongo 4.7.2)
  - Redis 5.2.0 (session caching and WebSocket notification queue)
  - Databricks (Unity Catalog architecture, API-based SQL execution)
- **Background Processing**: FastAPI BackgroundTasks with `asyncio.create_task()` for non-blocking async operations
- **LLM Integration**: PepXLlama service (`app/services/query_llama.py`) for Llama model interaction (llama-3.3-70b-optimized)
- **Logging**: Loguru 0.7.2 (structured logging with file rotation, 50MB size limit, 10-day retention)
- **Configuration**: Pydantic Settings 2.7.1, python-dotenv 1.0.1
- **Testing**: pytest 8.2.1 with pytest-asyncio (async test support via `@pytest.mark.asyncio` decorator)
- **Deployment**: Docker (containerized, non-root user, environment-based configuration)

---

## System Integration Points

### Authentication Integration
- **WebSocket Authentication**: Reuses existing token-based auth patterns via query parameters (`token`, `user_email`)
- **REST API Authentication**: Header-based authentication via `X-Authorization-Token` or `x-authorization-token` and `X-User-Email` or `x-user-email` (case-insensitive)
- **Authentication Dependencies**: Centralized authentication functions in `app/routers/__init__.py`:
  - `get_bearer_token()`: Extracts and validates bearer token from headers (allows empty string in test environments)
  - `get_user_email()`: Extracts and validates user email from headers (allows empty string in test environments)
  - Used across all REST endpoints via FastAPI's `Depends()` mechanism
- **Query Parameter Auth**: WebSocket connections use query parameters for authentication due to browser WebSocket API limitations
- **Consistent Security**: Same authentication flow across REST and WebSocket endpoints with environment-specific validation
- **Token Exchange**: Automatic Okta-to-Microsoft token exchange for Databricks access via `app/utils/exchange_token.py`

### Logging Integration
- **Structured Logging**: WebSocket events integrated with existing logging framework
- **Context Tracking**: Transaction and user context propagated across components
- **Error Monitoring**: Comprehensive error tracking for new components

### Configuration Integration
- **Environment Variables**: New feature toggles integrated with existing config system (see [Configuration Documentation](configuration.md))
- **CORS Configuration**: WebSocket-specific CORS headers added to existing setup in `app/config/app_config.py`
- **Feature Flags**: Runtime configuration for gradual rollout and testing (extensible for background services)
- **Azure Key Vault**: Secure secret management for Redis credentials, MongoDB connection strings, and API tokens

### Redis Integration for WebSocket Notifications
- **Purpose**: Cross-pod notification delivery when WebSocket connection exists on different container instance
- **Implementation**: `RedisAdaptor` in `app/utils/redis_connector.py` with lazy initialization in ConnectionManager
- **Key Methods**:
  - `store_pending_notification()`: Stores notification with TTL-based expiration (2 minutes for reflections, 5 minutes for others)
  - `get_pending_notification()`: Retrieves and optionally deletes pending notification from queue
  - Redis key pattern: `websocket:notification:{user_id}:{conversation_id}` for structured storage
- **TTL Strategy**:
  - Reflection notifications: 2-minute TTL (shorter window for timely quality feedback)
  - Other notifications: 5-minute TTL (general notification delivery window)
- **Delivery Flow**:
  1. Background service attempts local WebSocket delivery via ConnectionManager
  2. If connection not found locally, notification stored in Redis with TTL
  3. During next heartbeat check (5-second interval), ConnectionManager checks Redis
  4. If pending notification found, delivered via local WebSocket and deleted from Redis
  5. TTL ensures stale notifications automatically expire if never delivered
- **Scalability**: Enables horizontal scaling with multiple pod instances without losing notifications

### Data Flow Integration
- **Query Pipeline**: Background reflection integrated without modifying main query flow (triggered after response generation via `asyncio.create_task()` in `query_controller.py`)
- **Message Persistence**: WebSocket events and reflection results stored in MongoDB ChatHistory collection alongside existing chat messages (added to `content.summary_response.reflections` path)
- **Performance Monitoring**: New metrics integrated with existing logging framework (connection counts, reflection task timings, notification delivery success)
- **MongoDB Collections**: Uses existing `ChatHistory` collection structure with reflections as additional field in assistant messages (see [Database Documentation](database.md))
- **Redis Caching**: Extends existing Redis usage for session caching with WebSocket notification queue (separate key pattern: `websocket:notification:{user_id}:{conversation_id}`)
- **Error Handling**: Background service errors logged with existing structured logging (transaction and user context) without impacting main query flow

---

## Performance & Scalability Architecture

### WebSocket Performance
- **Connection Limits**: Configurable maximum concurrent connections (monitored via `get_connection_count()` and `get_user_count()`)
- **Heartbeat Optimization**: Efficient keep-alive mechanism with 5-second intervals and Redis notification check
- **Memory Management**: Automatic cleanup of stale connections via `disconnect()` method with empty user dictionary removal
- **Connection Pooling**: Optimized connection reuse with hierarchical user/conversation mapping structure
- **Redis Fallback**: Cross-pod notification delivery with TTL-based expiration (2 minutes for reflections, 5 minutes for others)

### Background Processing Performance
- **Async Execution**: Non-blocking background task processing via `asyncio.create_task()` and `asyncio.gather()`
- **Parallel Task Execution**: Dual-task execution (external endpoint + LLM analysis) with `return_exceptions=True` for resilient error handling
- **Circuit Breaker**: Prevents resource exhaustion from failed review attempts (individual task failures don't cascade)
- **Timeout Management**: 30-second timeout for external endpoint calls (`aiohttp.ClientTimeout(total=30)`)
- **Resource Isolation**: Review service failures contained within background task, don't impact main query pipeline

### Monitoring & Observability
- **Connection Metrics**: Active connection counts (`get_connection_count()`), user distribution (`get_user_count()`), per-user connection lists
- **Review Performance**: Task execution times, success rates tracked in logs, error frequencies
- **Quality Metrics**: Issue detection via LLM analysis, notification delivery success logged
- **System Health**: WebSocket health endpoint (`/ws/health`) provides real-time metrics (active connections, connected users, configuration)

---

## Security Architecture

### WebSocket Security
- **Authentication**: Token-based authentication via query parameters (`token`, `user_email`) for all WebSocket connections, validated on connection establishment
- **Input Validation**: Sanitization of all incoming WebSocket messages with JSON parsing and type-based routing
- **Rate Limiting**: Protection against connection abuse via connection timeout (300 seconds) and heartbeat interval (5 seconds)
- **Error Handling**: Secure error responses with appropriate WebSocket close codes without information disclosure (1000: normal, 1008: auth failure, 1001: timeout, 1011: internal error)
- **Connection Tracking**: User-specific connection isolation with case-insensitive user ID handling

### Background Task Security
- **Token Propagation**: Secure bearer token handling in background tasks (passed to external endpoint calls and LLM service)
- **Data Isolation**: User data protection in background processing (user_email and conversation_id validated before processing)
- **Error Isolation**: Security failures contained within component boundaries (exceptions caught and logged, error notifications sent via WebSocket)
- **Audit Trail**: Comprehensive logging of security-relevant events with transaction and user context (via `transaction_context` and `user_context` from logger)
- **MongoDB Security**: Reflections stored with user validation to prevent unauthorized data access

---


## Diagrams

### Enhanced System Architecture
```
┌─────────────────────────────┐    ┌──────────────────────────────┐    ┌─────────────────────────┐
│       FastAPI App           │    │     WebSocket Router         │    │   ConnectionManager     │
│                             │────│                              │────│                         │
│  - Query Router             │    │  - /ws/{conv_id}             │    │ - User/Conv Map         │
│  - Chat History Router      │    │  - /ws/status/{conv_id}      │    │ - Redis Queue           │
│  - SDVS Router              │    │  - /ws/health                │    │ - Notifications         │
│  - User Security Router     │    │  - /ws/reconnect/{conv_id}   │    │ - Instance Tracking     │
│  - Middleware & CORS        │    │  - Lifecycle Management      │    │ - Health Monitoring     │
└─────────────────────────────┘    └──────────────────────────────┘    └─────────────────────────┘
         │                                        │                                    │
         │                                        │                                    │
         ▼                                        ▼                                    ▼
┌─────────────────────────────┐    ┌──────────────────────────────┐    ┌─────────────────────────┐
│      Query Service          │    │   Background Reflection      │    │   Data Persistence      │
│                             │────│        Service               │────│                         │
│ - SQL Execution (API)       │    │                              │    │ - MongoDB (Persistent)  │
│ - LLM Summary Generation    │    │ - Parallel Tasks:            │    │ - Redis (Cache + Queue) │
│ - Text Scaling Service      │    │   • External Endpoint Call   │    │ - Collection Enums      │
│ - Response Formatting       │    │   • LLM Quality Analysis     │    │ - WebSocket Queues      │
│ - Warehouse Management      │    │ - Result Combination         │    │ - Chat History          │
│                             │    │ - MongoDB Storage            │    │                         │
└─────────────────────────────┘    └──────────────────────────────┘    └─────────────────────────┘
```

### Data Flow Diagram
```
User Query
    │
    ▼
Execute Query Endpoint (/api/v2/execute_query)
    │
    ├──→ Warehouse State Check (parallel asyncio.create_task)
    │
    ▼
Generate SQL & Execute → Format Results → LLM Summary (with Text Scaling)
    │                                               │
    │                                               │
    ▼                                               ▼
Return Response to User                  Background Reflection Task
                                                    │
                                                    │
                                         ┌──────────┴──────────┐
                                         │                     │
                                         ▼                     ▼
                              External Endpoint      LLM Quality Analysis
                              Reflections Call       (PepXLlama Service)
                                         │                     │
                                         └──────────┬──────────┘
                                                    │
                                                    ▼
                                         Combine Results & Store in MongoDB
                                                    │
                                                    ▼
                                         Send via ConnectionManager
                                                    │
                                    ┌───────────────┴───────────────┐
                                    │                               │
                                    ▼                               ▼
                            Local Connection                Redis Queue Storage
                            (Immediate Delivery)            (Cross-pod Delivery)
                                    │                               │
                                    │                               │
                                    ▼                               ▼
                            WebSocket Message              Heartbeat Check Delivery
                            (4s grace period)              (Next 5s interval)
                                    │                               │
                                    └───────────────┬───────────────┘
                                                    │
                                                    ▼
                                         Client Receives Notification
                                                    │
                                                    ▼
                                         Connection Auto-Close (1s + 3s delay)
```

---

_Last updated: October 23, 2025 - Enhanced WebSocket Architecture with Multi-Pod Support_
