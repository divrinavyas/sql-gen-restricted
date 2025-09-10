# System Architecture Documentation

## Overview
This document describes the high-level architecture, main modules, and data flow of the Cockpit GenAI Restricted Query Service. The system is designed for extensibility, security, and robust analytics using FastAPI, LLMs, and Azure services.

---

## High-Level Architecture
- **FastAPI Application**: Entry point for all API requests, with modular routers for queries, chat history, SDVS operations, and **WebSocket connections**.
- **Service Layer**: Encapsulates business logic for query execution, SDVS workflows, chat history, LLM orchestration, and **background response review**.
- **Models & Schemas**: Pydantic models for request/response validation, internal data handling, and **WebSocket message formats**.
- **Utilities**: Logging, key vault integration, dataframe conversion, markdown formatting, and **WebSocket connection management**.
- **Configuration**: Centralized app configuration, environment variable management, CORS setup, and **feature toggles for new components**.
- **Deployment**: Dockerized, non-root user, Azure Key Vault integration, environment-based config.

---

## Main Modules & Interactions
- `run.py`: Application entrypoint, loads config, includes routers (including **WebSocket router**).
- `app/routers/queries.py`: Handles `/api/v2/execute_query` endpoint, manages warehouse state, response formatting, and **triggers background review tasks**.
- `app/routers/chat_history.py`: Manages chat history endpoints.
- `app/routers/sdvs.py`: Exposes SDVS sync and validation endpoints.
- **`app/routers/websockets.py`**: **NEW** - Handles WebSocket connections for real-time notifications with lifecycle management, heartbeat, and reconnection support.
- `app/services/query_service.py`: Orchestrates query parsing, SQL execution, LLM prompt generation, and summary response.
- `app/services/sdvs_service.py`: Handles SDVS workflow for schema/domain/glossary sync, batch processing, and error handling.
- `app/services/query_llama.py`: Integrates with LLMs, constructs prompts, parses responses.
- **`app/services/response_review_service.py`**: **NEW** - LLM-based background response analysis with quality issue detection and WebSocket notifications.
- `app/models/query.py`, `app/models/chat_history.py`: Pydantic models for all major API payloads and responses.
- `app/config/app_config.py`: App configuration, logging, middleware setup, and **WebSocket CORS configuration**.
- **`app/utils/websocket_manager.py`**: **NEW** - Centralized WebSocket connection management with user/conversation mapping.
- `app/utils/`: Utility functions for logging, key vault, dataframe ops, and more.

---

## Enhanced Data Flow

### 1. Standard Query Processing (Enhanced)
1. **User submits query** → FastAPI router → Query service parses and orchestrates SQL → Results grouped and formatted → LLM prompt constructed → LLM generates summary → **Response returned to user**.
2. **Background review triggered** → **ResponseReviewService analyzes response quality asynchronously** → **Issues detected** → **WebSocket notification sent to client**.

### 2. WebSocket Communication Flow
1. **Client connects** → WebSocket endpoint `/ws/{conversation_id}` → **Authentication via query parameters** → **ConnectionManager stores connection**.
2. **Connection lifecycle** → **Heartbeat messages (30s intervals)** → **Ping/pong support** → **Graceful disconnect handling**.
3. **Notification delivery** → **Quality issues detected** → **Formatted notification** → **Real-time WebSocket message** → **Client UI update**.

### 3. Existing Flows (Unchanged)
1. **SDVS workflow**: Triggered via API, synchronizes schema/domain/glossary between SQL sources and knowledge graph.
2. **Chat history**: Managed in MongoDB/Redis, accessible via API.

---

## New Architecture Components

### WebSocket Infrastructure

#### ConnectionManager (`app/utils/websocket_manager.py`)
- **Purpose**: Centralized management of WebSocket connections per user and conversation
- **Key Features**:
  - User/conversation mapping: `Dict[user_id, Dict[conversation_id, WebSocket]]`
  - Connection lifecycle management (connect, disconnect, cleanup)
  - Message broadcasting and targeted notifications
  - Connection status monitoring and health checks
- **Integration**: Global singleton instance used by WebSocket router and response review service

#### WebSocket Router (`app/routers/websockets.py`)
- **Purpose**: FastAPI router providing WebSocket endpoints for real-time communication
- **Endpoints**:
  - `GET /ws/{conversation_id}`: Main WebSocket connection with authentication
  - `GET /ws/status/{conversation_id}`: Connection status monitoring
  - `GET /ws/health`: WebSocket service health check
  - `POST /ws/reconnect/{conversation_id}`: Force reconnection trigger
- **Features**:
  - Query parameter authentication (token, user_email)
  - Heartbeat mechanism (30-second intervals)
  - Message handling (ping/pong, connection tests, subscriptions)
  - Reconnection logic (max 5 attempts with exponential backoff)
  - Comprehensive error handling and logging

### Response Review System

#### ResponseReviewService (`app/services/response_review_service.py`)
- **Purpose**: LLM-based background analysis of query responses for quality issues
- **Architecture Components**:
  - **Core Service**: Main review logic with PepXLlama integration
  - **Error Handling**: ReviewErrorType enum (11 categories) and ReviewError exceptions
  - **Circuit Breaker**: ErrorTracker class preventing cascade failures
  - **Service Factory**: Configuration management and feature toggles
- **Quality Assessment Categories**:
  - Factual inconsistencies between data and summary
  - Completeness issues (missing critical information)
  - Clarity issues (unclear explanations)
  - Calculation errors (mathematical mistakes)
  - Context mismatches (response doesn't match query intent)
- **Integration**: Background task execution via FastAPI BackgroundTasks

#### Background Task Integration
- **Integration Point**: `app/routers/queries.py` execute_query endpoint
- **Execution Flow**:
  1. Main query processing completes normally
  2. Response returned to user (no blocking)
  3. Background task registered with ResponseReviewService
  4. Asynchronous review analysis begins
  5. Issues detected → WebSocket notification sent
- **Error Isolation**: Review failures never affect main query response
- **Feature Flags**: `is_response_review_enabled()` allows gradual rollout

### Message Schema Architecture

#### WebSocket Message Types
- **Connection Management**: heartbeat, ping/pong, connection_test, subscription management
- **Quality Notifications**: response_quality_alert with detailed issue breakdown
- **Status Monitoring**: connection status, health checks, reconnection responses
- **Error Handling**: Standardized error messages with codes and context

#### Notification Structure
```
response_quality_alert:
├── metadata (issue_count, severity_breakdown, confidence_level)
├── details (issues array, suggestions, action_items)
├── display_options (priority-based UI configuration)
└── user_context (conversation tracking, timestamps)
```

---

## Architectural Decisions & Patterns (Enhanced)

### Existing Patterns (Maintained)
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
- **Non-Blocking Design**: Background tasks never impact main query performance
- **Graceful Degradation**: System continues normal operation if review service fails
- **Circuit Breaker Pattern**: ErrorTracker prevents cascade failures from review issues
- **Feature Toggle Pattern**: Gradual rollout capability with runtime configuration

#### Quality Assurance Integration
- **Post-Processing Analysis**: Review happens after user receives response
- **Proactive Feedback**: Real-time quality issue notifications
- **LLM Integration**: Reuses existing PepXLlama service for consistency
- **Contextual Analysis**: Review considers original query, data, and generated summary

#### Scalability Considerations
- **Connection Pooling**: Efficient WebSocket connection management
- **Memory Management**: Proper cleanup of disconnected WebSocket connections
- **Error Isolation**: Component failures don't cascade to other system parts
- **Resource Monitoring**: Connection limits and health monitoring

---

## Technology Stack (Enhanced)
- Python 3.10+, FastAPI, Pydantic, Uvicorn
- **WebSocket Support**: `fastapi[websockets]` for real-time communication
- Pandas, NumPy, aiohttp, tenacity
- Azure Key Vault, Azure Storage, MongoDB, Redis
- **Background Processing**: FastAPI BackgroundTasks for async operations
- **LLM Integration**: PepXLlama service for response analysis
- Docker

---

## System Integration Points

### Authentication Integration
- **WebSocket Authentication**: Reuses existing token-based auth patterns
- **Query Parameter Auth**: Token and user_email validation for WebSocket connections
- **Consistent Security**: Same authentication flow across REST and WebSocket endpoints

### Logging Integration
- **Structured Logging**: WebSocket events integrated with existing logging framework
- **Context Tracking**: Transaction and user context propagated across components
- **Error Monitoring**: Comprehensive error tracking for new components

### Configuration Integration
- **Environment Variables**: New feature toggles integrated with existing config system
- **CORS Configuration**: WebSocket-specific CORS headers added to existing setup
- **Feature Flags**: Runtime configuration for gradual rollout and testing

### Data Flow Integration
- **Query Pipeline**: Background review integrated without modifying main flow
- **Message Persistence**: WebSocket events can be logged alongside existing audit trail
- **Performance Monitoring**: New metrics integrated with existing monitoring systems

---

## Performance & Scalability Architecture

### WebSocket Performance
- **Connection Limits**: Configurable maximum concurrent connections
- **Heartbeat Optimization**: Efficient keep-alive mechanism (30-second intervals)
- **Memory Management**: Automatic cleanup of stale connections
- **Connection Pooling**: Optimized connection reuse and lifecycle management

### Background Processing Performance
- **Async Execution**: Non-blocking background task processing
- **Circuit Breaker**: Prevents resource exhaustion from failed review attempts
- **Timeout Management**: 30-second timeout for LLM review calls
- **Resource Isolation**: Review service failures don't impact main system

### Monitoring & Observability
- **Connection Metrics**: Active connection counts, user distribution
- **Review Performance**: Task execution times, success rates, error frequencies
- **Quality Metrics**: Issue detection rates, notification delivery success
- **System Health**: Overall system impact assessment

---

## Security Architecture

### WebSocket Security
- **Authentication**: Token-based authentication for all WebSocket connections
- **Input Validation**: Sanitization of all incoming WebSocket messages
- **Rate Limiting**: Protection against connection abuse and message flooding
- **Error Handling**: Secure error responses without information disclosure

### Background Task Security
- **Token Propagation**: Secure bearer token handling in background tasks
- **Data Isolation**: User data protection in background processing
- **Error Isolation**: Security failures contained within component boundaries
- **Audit Trail**: Comprehensive logging of security-relevant events

---

## Future Architecture Considerations

### Scalability Enhancements
- **WebSocket Clustering**: Multi-instance WebSocket connection management
- **Message Queuing**: External queue system for high-volume notifications
- **Caching Layer**: Response review result caching for similar queries
- **Load Balancing**: WebSocket-aware load balancing strategies

### Feature Extensions
- **Multiple Review Providers**: Support for different LLM review services
- **Custom Review Rules**: User-configurable quality assessment criteria
- **Notification Channels**: Multiple notification delivery methods (email, SMS, etc.)
- **Analytics Dashboard**: Real-time quality metrics and trending analysis

---

## Diagrams

### Enhanced System Architecture
```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   FastAPI App   │    │  WebSocket Router │    │ ConnectionManager│
│                 │────│                  │────│                 │
│  - Routers      │    │  - /ws/{conv_id} │    │ - User/Conv Map │
│  - Middleware   │    │  - Lifecycle Mgmt│    │ - Notifications │
│  - CORS Config  │    │  - Auth & Health │    │ - Health Check  │
└─────────────────┘    └──────────────────┘    └─────────────────┘
         │                        │                        │
         │                        │                        │
         ▼                        ▼                        ▼
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│ Query Service   │    │Response Review   │    │   Background    │
│                 │────│    Service       │────│     Tasks       │
│ - SQL Execution │    │                  │    │                 │
│ - LLM Summary   │    │ - Quality Check  │    │ - Async Review  │
│ - Response Gen  │    │ - Issue Detection│    │ - Error Handling│
└─────────────────┘    └──────────────────┘    └─────────────────┘
```

### Data Flow Diagram
```
User Query ──→ Execute Query ──→ Generate Response ──→ Return to User
                     │                                      │
                     │                                      │
                     ▼                                      │
            Background Task ──→ Review Response ──→ Issues Found?
                     │                                      │
                     │                                      ▼
                     │                             WebSocket Notification
                     │                                      │
                     ▼                                      │
              ResponseReviewService ──→ ConnectionManager ──┘
```

---

_Last updated: September 10, 2025 - Enhanced with WebSocket and Response Review Architecture_
