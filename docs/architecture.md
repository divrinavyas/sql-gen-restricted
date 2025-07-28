# System Architecture Documentation

## Overview
This document describes the high-level architecture, main modules, and data flow of the Cockpit GenAI Restricted Query Service. The system is designed for extensibility, security, and robust analytics using FastAPI, LLMs, and Azure services.

---

## High-Level Architecture
- **FastAPI Application**: Entry point for all API requests, with modular routers for queries, chat history, and SDVS operations.
- **Service Layer**: Encapsulates business logic for query execution, SDVS workflows, chat history, and LLM orchestration.
- **Models & Schemas**: Pydantic models for request/response validation and internal data handling.
- **Utilities**: Logging, key vault integration, dataframe conversion, and markdown formatting.
- **Configuration**: Centralized app configuration, environment variable management, and CORS setup.
- **Deployment**: Dockerized, non-root user, Azure Key Vault integration, environment-based config.

---

## Main Modules & Interactions
- `run.py`: Application entrypoint, loads config, includes routers.
- `app/routers/queries.py`: Handles `/api/v2/execute_query` endpoint, manages warehouse state, and response formatting.
- `app/routers/chat_history.py`: Manages chat history endpoints.
- `app/routers/sdvs.py`: Exposes SDVS sync and validation endpoints.
- `app/services/query_service.py`: Orchestrates query parsing, SQL execution, LLM prompt generation, and summary response.
- `app/services/sdvs_service.py`: Handles SDVS workflow for schema/domain/glossary sync, batch processing, and error handling.
- `app/services/query_llama.py`: Integrates with LLMs, constructs prompts, parses responses.
- `app/models/query.py`, `app/models/chat_history.py`: Pydantic models for all major API payloads and responses.
- `app/config/app_config.py`: App configuration, logging, and middleware setup.
- `app/utils/`: Utility functions for logging, key vault, dataframe ops, and more.

---

## Data Flow
1. **User submits query** → FastAPI router → Query service parses and orchestrates SQL → Results grouped and formatted → LLM prompt constructed → LLM generates summary → Response returned to user.
2. **SDVS workflow**: Triggered via API, synchronizes schema/domain/glossary between SQL sources and knowledge graph.
3. **Chat history**: Managed in MongoDB/Redis, accessible via API.

---

## Architectural Decisions & Patterns
- **Separation of Concerns**: Routers, services, models, and utilities are modular and decoupled.
- **Batch Processing**: SDVS service processes glossary/domain values in batches for scalability.
- **Strict Authentication**: All endpoints require bearer token and user email.
- **Error Handling**: Centralized, with structured error responses and logging.
- **Extensibility**: New endpoints and business logic can be added with minimal changes.

---

## Technology Stack
- Python 3.10+, FastAPI, Pydantic, Uvicorn
- Pandas, NumPy, aiohttp, tenacity
- Azure Key Vault, Azure Storage, MongoDB, Redis
- Docker

---

## Diagrams
*Add system architecture or data flow diagrams here if needed.*

---
_Last updated: July 7, 2025_
