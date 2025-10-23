# Project Overview: Cockpit GenAI Restricted Query Service

## Introduction
Cockpit GenAI Restricted Query is a production-grade, secure, and extensible FastAPI-based backend service designed to enable natural language querying and analytics for PepsiCo's Cockpit platform. The system leverages advanced LLMs, robust data orchestration, and strict access controls to deliver business insights from enterprise data sources while ensuring compliance and auditability.

## Core Features
- **Natural Language Querying**: Users can submit business questions in plain English and receive structured, context-aware answers, including tabular data and narrative summaries.
- **LLM Integration**: Utilizes advanced LLMs (e.g., Llama via PepGenX) for query understanding, summarization, and response generation, with prompt engineering for business context.
- **SQL Orchestration**: Dynamically generates, executes, and aggregates SQL queries across multiple data sources (Databricks), supporting group-level and sub-query analytics.
- **Glossary & Knowledge Graph**: Integrates with a business glossary and knowledge graph for term disambiguation, metadata enrichment, and domain value management.
- **SDVS Service**: Automated synchronization of schema, domain values, and glossary terms between databases and the knowledge graph, with batch processing and deduplication.
- **User Security & Access Control**: Hierarchical user access management based on geography (Global, MU, BU, OU, Country, Region) and category permissions, with dynamic profile retrieval.
- **Chat History Management**: Persistent conversation storage using MongoDB and Redis for chat history, message tracking, and user session management.
- **Warehouse Management**: Automated warehouse state monitoring and startup capabilities to ensure data availability for query execution.
- **Authentication & Security**: Enforces strict authentication via bearer tokens and user email headers, with Okta-to-Microsoft token exchange for Databricks access.
- **WebSocket Support**: Real-time bidirectional communication for background process notifications, response review results, and system updates with lifecycle management and reconnection support.
- **Background Reflection Service**: Asynchronous quality analysis of query responses using LLM-based evaluation, with WebSocket notifications for detected issues.
- **Intelligent Text Scaling**: Smart numeric value formatting in summary responses with time value protection, glossary-based scaling, and metadata tracking for unscaled data preservation.
- **Extensible API**: Modular FastAPI routers for queries, chat history, SDVS operations, user security profiles, and WebSocket connections, supporting future feature expansion.
- **Robust Error Handling**: Comprehensive error responses, logging, and fallback mechanisms for resilience.

## Architecture Summary
- **FastAPI Application**: Modular routers for `/api/v2/execute_query`, `/api/v2/conversations`, `/api/v2/sdvs`, `/api/v2/user-security-profile`, WebSocket endpoints (`/ws/{conversation_id}`, `/ws/status/{conversation_id}`, `/ws/health`, `/ws/reconnect/{conversation_id}`), and health check endpoint (`/alive_check`).
- **Service Layer**: Encapsulates business logic for query execution, SDVS workflows, chat history, user security profiles, LLM orchestration, background reflection analysis, and text scaling.
- **Models & Schemas**: Pydantic models for request/response validation, including QueryPayload, FinalResponse, WebSocket message formats, and domain-specific schemas.
- **Data Layer**: MongoDB for persistent chat history storage, Redis for session caching and message history, Databricks for analytical data queries via API (no direct SQL connector).
- **External Integrations**: Azure Key Vault for secret management, PepGenX for LLM services, Knowledge Graph for glossary and metadata.
- **Utilities**: Helpers for logging, key vault integration, dataframe conversion, token exchange, markdown formatting, and WebSocket connection management.
- **Configuration**: Centralized app configuration, environment variable management, CORS setup, and feature toggles.
- **Deployment**: Dockerized for production, with non-root user, environment-based config, and Azure Key Vault integration.

## Key Modules
- `app/routers/queries.py`: Handles query execution, warehouse state management, and response formatting.
- `app/routers/websockets.py`: WebSocket endpoint for real-time notifications with connection lifecycle management, heartbeat, and reconnection support.
- `app/services/query_service.py`: Core business logic for query parsing, SQL orchestration, LLM prompt generation, and summary response.
- `app/services/sdvs_service_v2.py`: SDVS workflow for schema/domain/glossary sync, batch processing, and error handling.
- `app/services/query_llama.py`: LLM integration with PepGenX, prompt construction, and response parsing.
- `app/services/background_reflection_service.py`: Background quality analysis service with parallel reflection tasks, external endpoint calls, and WebSocket notifications.
- `app/services/text_scaling_service.py`: Intelligent text scaling for numeric values with time protection, glossary-based scaling, and metadata generation.
- `app/services/summary_service.py`: Summary generation orchestration with text scaling integration and raw data preservation.
- `app/services/user_security_profile.py`: User security profile retrieval and hierarchical access control processing.
- `app/services/chat_history.py`: Chat history management for MongoDB and Redis persistence.
- `app/models/query.py`: Pydantic models for all major API payloads and responses.
- `app/config/app_config.py`: App configuration, logging, middleware setup, and WebSocket CORS configuration.
- `app/utils/websocket_manager.py`: Centralized WebSocket connection management with user/conversation mapping and lifecycle handling.
- `app/utils/`: Utility functions for logging, key vault, dataframe ops, and more.

## Recent Changes & Updates
- **WebSocket Infrastructure**: Real-time bidirectional communication system with connection lifecycle management (connect/disconnect cleanup, 300s timeout, max 5 reconnection attempts with 2s delay), heartbeat mechanisms (5-second intervals with Redis-based notification delivery), and health monitoring for background notifications.
- **Background Reflection Service (Response Quality Analysis)**: Automated response quality analysis that runs asynchronously after query execution, performing parallel dual-task execution (LLM-based evaluation and external endpoint calls), with Redis-based notification persistence and WebSocket notifications sent to users when issues are detected.
- **Intelligent Text Scaling System**: Smart numeric value formatting that scales only the final answer text while preserving raw data for calculations and visualizations and protecting time-based values (years, quarters, months) from scaling; includes glossary-based scaling rules and comprehensive metadata tracking.
- **User Security Profile Service**: New hierarchical access control system with geography-based permissions (Global > MU > BU > OU/Country > Region) and dynamic category access management.
- **Chat History Management**: Implemented dual-persistence architecture with MongoDB for persistent storage and Redis for session caching (including WebSocket notification storage with TTL), conversation retrieval and message tracking APIs.
- **SDVS Validation Service**: Added comprehensive validation endpoint (`/api/v2/sdvs/validate`) to verify synchronization between Databricks and Knowledge Graph for both domain values and schema metadata.
- **Warehouse Management**: Automated warehouse state monitoring and startup capabilities with parallel execution (`asyncio.create_task()` for concurrent warehouse check + query execution) to ensure data availability before query execution.
- **Enhanced LLM Prompting**: Improved prompt templates for summary generation, strict JSON/Markdown formatting, business context enrichment, and conditional critical analysis inclusion.
- **Batch Processing in SDVS**: SDVS service now processes glossary terms in batches of 5 for scalability and API protection.
- **Expanded Error Handling**: More granular error responses and logging in both query and SDVS flows with structured error formats.
- **Improved DataFrame Handling**: Tabular data is now consistently returned in Markdown tables, with sorting and formatting rules.
- **Authentication Updates**: All endpoints require bearer token and user email (case-insensitive); stricter header validation with Okta-to-Microsoft token exchange for Databricks access.
- **Advanced Logging**: Enhanced logging system with file rotation (50MB), 10-day retention, thread-safe operations, and structured format including transaction and user context.
- **Deployment Security**: Updated Docker configuration for non-root user execution, Azure Key Vault integration, and environment-based configuration management.
- **API-based SQL Execution**: Databricks queries executed via API endpoints (no direct Databricks SQL Connector) with proper authentication and error handling.

## Technology Stack

### Core Framework & Web Server
- **Python 3.10+**
- **FastAPI 0.115.7**
- **Uvicorn 0.34.0** with 600s keep-alive timeout
- **Pydantic 2.10.6** with Pydantic Settings 2.7.1

### Data Processing & Analysis
- **Pandas 2.2.3**, NumPy 2.2.2, NumExpr 2.10.2

### HTTP & Async Operations
- **aiohttp 3.10.11**, tenacity 8.3.0
- **websockets 15.0.1**

### Cloud Services & Storage
- **Azure Key Vault, Azure Storage, Azure Identity**
- **MongoDB (Motor 3.4.0, PyMongo 4.7.2)**
- **Redis 5.2.0**

### Logging & Configuration
- **Loguru 0.7.2**
- **python-dotenv 1.0.1**

### Testing & Quality Assurance
- **pytest 8.2.1** with pytest-asyncio (async test support)

### Deployment & Infrastructure
- **Docker** (containerized deployment with non-root user)
- **Environment-specific configurations** (`overrides-dev.yml`, `overrides-prod.yml`, `overrides-qa.yml`)

## How It Works (High-Level Flow)
1. **User submits a query** via `/api/v2/execute_query` with required authentication headers (`X-Authorization-Token`, `X-User-Email`).
2. **(Optional) WebSocket connection established** via `/ws/{conversation_id}` with authentication query parameters (`token`, `user_email`) for real-time notifications.
3. **Token exchange performed** automatically (Okta-to-Microsoft) for Databricks access.
4. **Warehouse state is checked** in parallel with query parsing; if not running, it is started automatically via concurrent execution.
5. **Query is parsed and orchestrated**: Backend service processes natural language, generates SQL queries, executes them via Databricks API, and groups results.
6. **LLM prompt is constructed** with business context, glossary, and query results.
7. **LLM generates a summary** in strict JSON/Markdown format, with intelligent text scaling applied only to the answer field while preserving raw data and protecting time-based values.
8. **(Optional) Background reflection process initiated**: Parallel quality analysis runs asynchronously with dual-task execution (LLM-based evaluation + external endpoint calls).
9. **Response is returned** to the user with scaled summary, unscaled raw data, timings, and metadata.
10. **(Optional) WebSocket notification sent** via active connection or stored in Redis with TTL for heartbeat delivery if issues are detected, containing reflection results and quality analysis.
11. **Chat history persisted** in MongoDB and cached in Redis for future reference.
12. **SDVS service** can be triggered independently to sync schema/domain/glossary data as needed.

## Security & Compliance
- All API calls require authentication via custom headers (`X-Authorization-Token`, `X-User-Email`).
- Sensitive config and secrets are managed via Azure Key Vault with environment-based prefixes.
- All actions are logged with user and transaction context for full auditability.
- Hierarchical access control ensures users only access data within their permissions.
- Token exchange (Okta-to-Microsoft) performed automatically for secure Databricks access.
- Docker deployment uses non-root user for enhanced security.
- No direct SQL connector - all database operations via secure API endpoints.
- WebSocket connections require authentication via query parameters (`token` and `user_email`).

## Extensibility
- Modular service and router design for easy addition of new endpoints and business logic.
- WebSocket infrastructure supports multiple notification types and custom message formats (example: extend message schemas in `app/models/` for new notification types).
- Utility layer for common operations and integrations.
- Pydantic models enable strong typing and easy schema evolution.
- Configuration-driven features via environment variables, Azure Key Vault, and environment-specific override files.
- Background service framework allows adding new async analysis tasks (example: add parallel tasks in `BackgroundReflectionService`).
- Text scaling system can be extended with new scale types and rules (example: add custom scale patterns in `TextScalingService`).

## For More Information
- See `docs/api_reference.md` for detailed API documentation including WebSocket endpoints.
- See `docs/architecture.md` for system architecture and WebSocket infrastructure details.
- See `docs/schemas.md` for Pydantic models and WebSocket message formats.
- See `docs/database.md` for data layer architecture (MongoDB, Redis, Databricks).
- See `docs/configuration.md` for configuration and environment setup details.
- See `docs/sdvs.md` for SDVS workflow and technical details.
- See `docs/scaling_system.md` for intelligent text scaling system documentation.
- See `docs/frontend_websocket_guide.md` for WebSocket client integration guidance.

---
_Last updated: October 23, 2025_
