---
applyTo: "**"
---

# PEP FPA Cockpit GenAI Restricted Query Service - Copilot Development Instructions

## 🚨 MANDATORY WORKFLOW - READ FIRST

**ALWAYS check the `docs/` folder before starting ANY task. This contains all project context and requirements.**

## 📁 Required Documentation Review

Before starting any work, review these files in order:

1. **`docs/project_overview.md`** - High-level project architecture and overview
2. **`docs/architecture.md`** - Technical architecture details
3. **`docs/api_reference.md`** - API documentation
4. **`docs/schemas.md`** - Pydantic schemas and data structures
5. **`docs/configuration.md`** - Configuration and setup details

## 🎯 Development Workflow

### 1. Task Selection
- Focus on improving and maintaining the existing PEP FPA Cockpit GenAI Restricted Query Service
- Work systematically on enhancements, bug fixes, and feature additions
- Understand the current codebase before making changes

### 2. Pre-Development Checklist
- [ ] Read the task description and requirements carefully
- [ ] Review any relevant existing code and architecture
- [ ] Understand how the changes fit into the overall system
- [ ] Consider impact on existing functionality and integrations

### 3. Development Standards
- **Security First**: Implement secure coding practices at all times
- **Performance Optimized**: Code must be efficient for low-resource environments (1-2 vCPU, 2-4GB RAM)
- **Pydantic Models**: Use Pydantic classes for all data models and validation
- **Error Handling**: Implement comprehensive error handling with user-friendly messages
- **Documentation**: Include docstrings and comments for complex logic

### 4. Technology Stack (Mandatory)
- **Backend**: FastAPI 0.115.7 with Python 3.10+
- **Web Server**: Uvicorn 0.34.0 with 600s keep-alive timeout
- **Database Connectivity**: API-based SQL execution (no direct Databricks SQL Connector)
- **Models**: Pydantic 2.10.6 classes for data validation and serialization
- **Cloud Services**: Azure (Key Vault, Identity, Storage Blob)
- **Authentication**: Custom header-based authentication (`x-authorization-token` or `X-Authorization-Token`, `x-user-email` or `X-User-Email`)
- **Logging**: Loguru 0.7.2 for structured logging
- **HTTP Client**: aiohttp 3.10.11 for async operations
- **Data Processing**: pandas 2.2.3 for query result handling
- **Database Storage**: MongoDB (Motor 3.4.0, PyMongo 4.7.2) and Redis 5.2.0
- **Configuration**: Pydantic Settings 2.7.1 with python-dotenv 1.0.1
- **Testing**: pytest 8.2.1 with pytest-asyncio (asyncio support)
- **Additional Libraries**: tenacity 8.3.0, numexpr 2.10.2, numpy 2.2.2
- **Deployment**: Docker (non-root user, Azure Key Vault integration)
- **CI/CD**: Azure Pipelines

### 5. Post-Development Requirements (ALWAYS REQUIRED)

After completing ANY subtask, you MUST update these files:

#### A. Update `docs/schemas.md`:
- Document any new Pydantic schemas, API endpoints, or data structures
- Include Pydantic model definitions
- Document relationships between models

#### B. Update `docs/api_reference.md`:
- Document new API endpoints and their purposes
- Include request/response examples
- Document authentication and authorization requirements

## 🏗️ Application Context

### Core Functionality
This is a **Natural Language Query Service** for PepsiCo's Cockpit platform with these key capabilities:
- **Query Execution**: `/api/v2/execute_query` - Process natural language business questions
- **Chat History**: `/api/v2/conversations` - Manage conversation history (MongoDB + Redis)
- **SDVS Service**: `/api/v2/sdvs` - Synchronize schema/domain/glossary data with Knowledge Graph
- **User Security**: `/api/v2/user-security-profile` - Hierarchical access control management
- **Health Check**: `/alive_check` - Service health monitoring

### Key Integrations
- **LLM Services**: PepGenX (Llama models) for query understanding and summarization
- **Data Sources**: Databricks (via API) for analytical data
- **Knowledge Graph**: Schema metadata and business glossary management
- **Token Exchange**: Okta-to-Microsoft token exchange for Databricks access
- **Storage**: Dual persistence with MongoDB (persistent) and Redis (cache)

### Business Logic Patterns
- **Query Pipeline**: Natural language → SQL generation → Data retrieval → LLM summarization
- **SDVS Workflow**: Schema extraction → Domain value sync → Knowledge graph updates → Validation
- **User Security**: Token validation → Profile retrieval → Hierarchical access evaluation
- **Chat Management**: Conversation creation → Message persistence → History retrieval

## 🔒 Security Requirements

### Authentication & Authorization
- All API endpoints require custom header-based authentication:
  - `X-Authorization-Token` or `x-authorization-token`: Bearer token (can be empty string in test environments)
  - `X-User-Email` or `x-user-email`: User's email address (can be empty string)
- Token exchange: Automatic Okta-to-Microsoft token exchange for Databricks access
- Use `get_bearer_token` and `get_user_email` dependencies from `app/routers/__init__.py`
- Validate all user inputs with Pydantic models

### API Security
- Input validation and sanitization
- Rate limiting
- CSRF protection
- Proper error handling without information disclosure

## 🚀 Performance Requirements

### Resource Optimization
- Optimize for 1-2 vCPU, 2-4GB RAM environments (dev: up to 16GB memory, prod: up to 3GB memory)
- Efficient API-based SQL execution with proper query validation
- Async operations where beneficial
- MongoDB/Redis dual-storage optimization

### Response Times
- API responses < 2 seconds
- Background processing for heavy tasks
- Efficient warehouse management and state monitoring

## 📝 Code Quality Standards

### Structure

- Use clear, descriptive function and variable names
- ALWAYS keep code modular and organized. Separate concerns into distinct modules (classes/python files).
- Implement proper error handling with try/catch blocks
- Add comprehensive docstrings for all functions/classes
- Follow PEP 8 style guidelines
- Use type hints throughout the codebase
- Refactor large functions into smaller, testable units
- Reuse code whereever possible to avoid duplication
- Avoid global variables; use class attributes or function parameters
- Use async/await for all I/O operations
- Use a consistent logging framework
- Utilize relevant design patterns (e.g., Repository, Service Layer)
- Use decorators for common functionality (e.g., authentication, logging)
- Create middlewares for cross-cutting concerns (e.g., logging, error handling)

### Testing
- Write unit tests for all new functionality using `pytest`
- Use `pytest-asyncio` for async code testing (asyncio decorators used in tests)
- Include integration tests for API endpoints
- Test error conditions and edge cases
- Maintain test coverage above 80%
- Follow the testing patterns in `tests/test_queries.py`:
  - Use `@pytest.mark.asyncio` for async tests
  - Mock dependencies with `unittest.mock.AsyncMock` and `patch`
  - Test authentication with required headers (`X-Authorization-Token`, `X-User-Email`)
  - Use FastAPI `TestClient` for endpoint testing

## Common Patterns

### Pydantic Model Example
```python
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime

class UserCreate(BaseModel):
    email: str = Field(..., pattern=r'^[^@]+@[^@]+\.[^@]+$')
    password: str = Field(..., min_length=8)
    
    @field_validator('password')
    @classmethod
    def validate_password(cls, v):
        # Add password strength validation
        return v

class UserResponse(BaseModel):
    id: int
    email: str
    created_at: datetime
    
    class Config:
        from_attributes = True
```

### Error Handling Pattern
```python
from fastapi import HTTPException
from app.utils.logger import get_logger

logger = get_logger()

async def safe_operation():
    try:
        # Operation logic
        pass
    except SpecificException as e:
        logger.error(f"Specific error: {e}")
        raise HTTPException(status_code=400, detail="User-friendly message")
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
```

## 🎯 Success Criteria

A subtask is complete when:
- [ ] All acceptance criteria met
- [ ] Code follows security and performance standards
- [ ] Documentation updated in all required files
- [ ] Tests written and passing

## � Project Structure & Common Tasks

### Key Directories
- `app/routers/` - FastAPI endpoint definitions (queries.py, chat_history.py, sdvs.py, user_security_profile.py)
- `app/services/` - Business logic (query_service.py, sdvs_service.py, chat_history.py, query_llama.py, user_security_profile.py, etc.)
- `app/models/` - Pydantic schemas (query.py, chat_history.py, tokens.py)
- `app/controller/` - Pipeline orchestration (query_controller.py)
- `app/utils/` - Utilities (mongo_connector.py, redis_connector.py, keyvault_connector.py, keyvault_secrets.py, etc.)
- `app/config/` - Application configuration (app_config.py)
- `tests/` - Test suite with async test support
- `docs/` - Comprehensive documentation (ALWAYS read before starting tasks)

### Common Development Tasks
- **Adding API Endpoints**: Create router in `app/routers/`, add to `run.py`, update API docs
- **Database Operations**: Use `MongoAdapter` and `RedisAdaptor` classes for data persistence
- **LLM Integration**: Use `PepXLlama` class in `app/services/query_llama.py`
- **Authentication**: Use `get_bearer_token` and `get_user_email` dependencies from `app/routers/__init__.py`
- **Configuration**: Add settings to `keyvault_secrets.py` with Azure Key Vault integration
- **Error Handling**: Follow centralized error patterns with structured logging

## �🚨 Final Reminders

1. **ONE TASK AT A TIME** - Focus on one improvement at a time for quality results
2. **DOCUMENTATION IS MANDATORY** - Always update the required documentation files
3. **SECURITY FIRST** - Never compromise on security for convenience
4. **OPEN SOURCE READY** - Code must be production-ready for public release
5. **CHECK DOCS FIRST** - Always review documentation before starting

---

*This instruction file ensures consistent, high-quality development that produces a secure, performant, and well-documented open-source application.*
