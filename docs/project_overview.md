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
- **Extensible API**: Modular FastAPI routers for queries, chat history, SDVS operations, and user security profiles, supporting future feature expansion.
- **Robust Error Handling**: Comprehensive error responses, logging, and fallback mechanisms for resilience.

## Architecture Summary
- **FastAPI Application**: Modular routers for `/api/v2/execute_query`, `/api/v2/conversations`, `/api/v2/sdvs`, `/api/v2/user-security-profile`, and health check endpoints.
- **Service Layer**: Encapsulates business logic for query execution, SDVS workflows, chat history, user security profiles, and LLM orchestration.
- **Models & Schemas**: Pydantic models for request/response validation, including QueryPayload, FinalResponse, and domain-specific schemas.
- **Data Layer**: MongoDB for persistent chat history storage, Redis for session caching and message history, Databricks for analytical data queries.
- **External Integrations**: Azure Key Vault for secret management, PepGenX for LLM services, Knowledge Graph for glossary and metadata.
- **Utilities**: Helpers for logging, key vault integration, dataframe conversion, token exchange, and markdown formatting.
- **Configuration**: Centralized app configuration, environment variable management, and CORS setup.
- **Deployment**: Dockerized for production, with non-root user, environment-based config, and Azure Key Vault integration.

## Key Modules
- `app/routers/queries.py`: Handles query execution, warehouse state management, and response formatting.
- `app/services/query_service.py`: Core business logic for query parsing, SQL orchestration, LLM prompt generation, and summary response.
- `app/services/sdvs_service.py`: SDVS workflow for schema/domain/glossary sync, batch processing, and error handling.
- `app/services/query_llama.py`: LLM integration, prompt construction, and response parsing.
- `app/services/user_security_profile.py`: User security profile retrieval and hierarchical access control processing.
- `app/services/chat_history.py`: Chat history management for MongoDB and Redis persistence.
- `app/models/query.py`: Pydantic models for all major API payloads and responses.
- `app/config/app_config.py`: App configuration, logging, and middleware setup.
- `app/utils/`: Utility functions for logging, key vault, dataframe ops, and more.

## Recent Changes & Updates
- **User Security Profile Service**: New hierarchical access control system with geography-based permissions (Global > MU > BU > OU/Country > Region) and dynamic category access management.
- **Chat History Management**: Implemented dual-persistence architecture with MongoDB for persistent storage and Redis for session caching, including conversation retrieval and message tracking APIs.
- **SDVS Validation Service**: Added comprehensive validation endpoint (`/api/v2/sdvs/validate`) to verify synchronization between Databricks and Knowledge Graph for both domain values and schema metadata.
- **Warehouse Management**: Automated warehouse state monitoring and startup capabilities to ensure data availability before query execution.
- **Enhanced LLM Prompting**: Improved prompt templates for summary generation, strict JSON/Markdown formatting, and business context.
- **Batch Processing in SDVS**: SDVS service now processes glossary terms in batches of 5 for scalability and API protection.
- **Expanded Error Handling**: More granular error responses and logging in both query and SDVS flows.
- **Improved DataFrame Handling**: Tabular data is now consistently returned in Markdown tables, with sorting and formatting rules.
- **Authentication Updates**: All endpoints require bearer token and user email; stricter header validation with Okta-to-Microsoft token exchange.
- **Advanced Logging**: Enhanced logging system with file rotation (50MB), 10-day retention, thread-safe operations, and structured format including transaction and user context.
- **Deployment Security**: Updated Docker configuration for non-root user execution, Azure Key Vault integration, and environment-based configuration management.

## Technology Stack
- **Python 3.10+**
- **FastAPI**
- **Pydantic**
- **Uvicorn**
- **Pandas, NumPy**
- **aiohttp, tenacity**
- **Azure Key Vault, Azure Storage**
- **MongoDB, Redis**
- **Motor, PyMongo**
- **Docker**

## How It Works (High-Level Flow)
1. **User submits a query** via `/api/v2/execute_query` with required headers.
2. **Warehouse state is checked**; if not running, it is started automatically.
3. **Query is parsed and orchestrated**: SQL queries are generated, executed, and results are grouped.
4. **LLM prompt is constructed** with business context, glossary, and results.
5. **LLM generates a summary** in strict JSON/Markdown, including tables and narrative.
6. **Response is returned** to the user, with all timings and logs for traceability.
7. **SDVS service** can be triggered to sync schema/domain/glossary as needed.

## Security & Compliance
- All API calls require authentication.
- Sensitive config and secrets are managed via Azure Key Vault.
- All actions are logged with user and transaction context.

## Extensibility
- Modular service and router design for easy addition of new endpoints and business logic.
- Utility layer for common operations and integrations.

## For More Information
- See `docs/api_reference.md` for detailed API documentation.
- See `docs/architecture.md` for system architecture.
- See `docs/configuration.md` for configuration details.
- See `docs/sdvs_service.md` for SDVS workflow and technical details.

---
_Last updated: July 17, 2025_
