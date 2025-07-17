# Database Documentation

## Overview
This document describes the comprehensive database architecture, models, and data flow for the Cockpit GenAI Restricted Query Service. The service implements a multi-layered data architecture combining MongoDB for persistent storage, Redis for session caching, Databricks for analytical data, and a Knowledge Graph for metadata management.

## Data Architecture Overview
The service leverages multiple data storage systems:
- **MongoDB**: Persistent chat history and conversation storage
- **Redis**: Session caching and fast message retrieval
- **Databricks**: Enterprise data warehouse for analytical queries
- **Knowledge Graph**: Glossary, schema metadata, and domain value management
- **Azure Key Vault**: Secure credential and configuration storage

## MongoDB Collections & Models

### Chat History Collections
- **Collection**: `chat_history` (via `MongoCollections.CHAT_HISTORY_COLLECTION`)
- **Managed by**: `ChatHistoryManager` in `app/services/chat_history.py`

#### MongoDB Chat History Models (app/models/chat_history.py)
```python
# Core MongoDB Message Structure
class MongoDBMessage(BaseModel):
    messageId: str
    role: str  # "user" or "assistant"
    content: str
    timestamp: datetime
    metadata: Optional[Dict[str, Any]] = None

# Complete Conversation Structure
class MongoDBChatHistory(BaseModel):
    conversationId: str
    userId: str
    title: Optional[str] = None
    messages: List[MongoDBMessage] = []
    createdAt: datetime
    updatedAt: datetime
    metadata: Optional[Dict[str, Any]] = None
```

### Additional MongoDB Collections
- **Glossary-o**: Business glossary terms and definitions
- **PromptTemplates**: LLM prompt templates for different query types

## Redis Data Structures

### Session Cache Models
Redis is used for fast session data access with dual-model support:

```python
# Redis Message Format
class RedisMessage(BaseModel):
    messageId: str
    role: str
    content: str
    timestamp: datetime

# Redis Conversation Cache
class RedisChatHistory(BaseModel):
    conversationId: str
    userId: str
    messages: List[RedisMessage] = []
    metadata: Optional[Dict[str, Any]] = None
```

### Redis Connection Management
- **Service**: `RedisAdaptor` in utilities
- **Configuration**: Via Azure Key Vault secrets
- **Usage**: Session caching, temporary message storage, performance optimization

## Databricks Schema Architecture

### Core Data Catalogs
The service connects to structured Databricks catalogs with specific schemas:

#### Primary Data Schema
- **Catalog**: Configured via `CATALOG_NAME` environment variable
- **Schemas**: Multiple business unit schemas (e.g., regional, product-specific)
- **Tables**: Fact and dimension tables for business analytics

#### Configuration Schema
- **Schema**: `CFG_SCHEMA` (configuration metadata)
- **Key Tables**:
  - `schemametadata`: Table and column definitions, relationships, descriptions
  - `attributedomaintypes`: Domain type mappings and actions
  - `attributedomains`: Domain values for controlled vocabularies

#### User Security Schema
- **Schema**: `SECURITY_SCHEMA` 
- **Key Table**: `user_security_mapping`
- **Purpose**: Hierarchical access control (Global > MU > BU > OU/Country > Region)

### User Security Profile Data Model
```sql
-- user_security_mapping table structure
CREATE TABLE user_security_mapping (
    user_email VARCHAR(255),
    user_access_level VARCHAR(50),  -- Global, MU, BU, OU, Country, Region, Category
    user_access VARCHAR(255),       -- Specific access value or "*" for wildcard
    -- Additional metadata columns
);
```

### SDVS Data Synchronization
The SDVS (Schema Domain Value Sync) service manages:
- **Domain Values**: `attributedomains` table with TABLE_NM, COLUMN_NM, COLUMN_VALUE
- **Schema Metadata**: Complete table/column definitions with relationships
- **Validation**: Bi-directional sync validation between Databricks and Knowledge Graph

## Knowledge Graph Integration

### Graph Database Schema
The Knowledge Graph service manages:
- **Terms**: Business glossary with definitions and synonyms
- **Domain Values**: Controlled vocabularies linked to database columns  
- **Schema Metadata**: Table/column relationships and descriptions
- **Type Mappings**: Data type and action associations

### API Integration Points
- **Base URL**: `POST_KG_API_URL` environment variable
- **Key Endpoints**:
  - `/api/v1/db/schema`: Schema retrieval
  - `/api/v1/db/{schema}/update-tables-columns`: Schema updates
  - `/api/v1/db/{schema}/update-domain-values`: Domain value sync
  - `/api/v1/terms`: Glossary term management

## Pydantic Data Models

### Core Query Models (app/models/query.py)
```python
class QueryPayload(BaseModel):
    question: str
    conversation_id: Optional[str] = None
    # Additional query parameters

class FinalResponse(BaseModel):
    backend_response: Dict[str, Any]
    sql_response: List[SQLQueryResult]
    summary_response: str
    timings: Dict[str, float]

class SQLQueryResult(BaseModel):
    sql_query: str
    response: Dict[str, Any]
    assumptions: List[str]
    status: str
```

### Token Management Models (app/models/tokens.py)
```python
class TokenExchangeRequest(BaseModel):
    original_token: str
    target_service: str
    user_email: str

class TokenExchangeResponse(BaseModel):
    access_token: str
    expires_in: int
    token_type: str
```

## Data Relationships & Flow

### Conversation Flow
1. **User Query** → MongoDB conversation creation
2. **Message Storage** → Dual persistence (MongoDB + Redis)
3. **Query Processing** → Databricks data retrieval
4. **Response Generation** → LLM processing with Knowledge Graph context
5. **Response Storage** → MongoDB conversation update

### SDVS Synchronization Flow
1. **Schema Detection** → Databricks schema analysis
2. **Domain Extraction** → Domain value collection from `attributedomains`
3. **Knowledge Graph Sync** → Batch term and schema updates
4. **Validation** → Bi-directional sync verification

### User Security Flow
1. **Authentication** → Bearer token validation
2. **Profile Retrieval** → Databricks `user_security_mapping` query
3. **Hierarchy Processing** → Geographic access level determination
4. **Category Access** → Category permission evaluation

## Database Connection Configuration

### MongoDB Configuration
```python
# Connection via MongoConnector
MONGO_URI = "mongodb://[credentials]@[host]:[port]/[database]"
DATABASE_NAME = os.getenv("MONGO_DATABASE_NAME")
COLLECTION_PREFIX = "chat_"
```

### Redis Configuration  
```python
# Connection via RedisAdaptor
REDIS_HOST = os.getenv("REDIS_HOST")
REDIS_PORT = os.getenv("REDIS_PORT", 6379)
REDIS_PASSWORD = "[from Azure Key Vault]"
```

### Databricks Configuration
```python
# API-based connection
SQL_EXEC_API_URL = os.getenv("SQL_EXEC_API_URL")
DATABRICKS_ACCESS_TOKEN = "[from Azure Key Vault]"
CATALOG_NAME = os.getenv("CATALOG_NAME")
```

### Azure Key Vault Integration
- **Service**: `KeyVaultConnector` in `app/utils/keyvault_connector.py`
- **Secrets Management**: Database credentials, API tokens, connection strings
- **Configuration**: Environment-based key vault selection

## Indexes & Performance Optimization

### MongoDB Indexes
- **Primary**: `conversationId` (unique identifier)
- **Secondary**: `userId` (user-based queries)
- **Compound**: `userId + createdAt` (chronological user conversations)
- **TTL**: Optional time-to-live for conversation cleanup

### Redis Performance
- **Key Pattern**: `chat:{userId}:{conversationId}`
- **Expiration**: Session-based TTL
- **Memory Optimization**: LRU eviction policy

### Databricks Optimization
- **Partitioning**: Date-based partitions for large fact tables
- **Clustering**: Business unit and geography clustering
- **Caching**: Query result caching for frequently accessed data

## Migration & Schema Evolution

### MongoDB Schema Evolution
- **Versioning**: Document-level schema version fields
- **Backward Compatibility**: Optional field handling in Pydantic models
- **Migration Strategy**: Lazy migration during document access

### Databricks Schema Management
- **SDVS-Driven**: Schema changes synchronized via SDVS service
- **Validation**: Pre-deployment schema validation
- **Rollback**: Schema versioning for rollback capability

### Knowledge Graph Evolution
- **API Versioning**: Versioned API endpoints for backward compatibility
- **Batch Updates**: Large-scale updates via batch processing
- **Validation**: Cross-system validation via SDVS service

## Business Logic & Data Constraints

### Data Validation Rules
- **Pydantic Models**: Strong typing and validation for all data structures
- **User Access**: Hierarchical security validation before data access
- **Query Constraints**: Geography and category-based data filtering
- **Conversation Integrity**: Message ordering and conversation continuity

### SDVS Business Rules
- **Batch Processing**: Terms processed in batches of 5 for API protection
- **Deduplication**: Case-insensitive term matching and deduplication
- **Domain Validation**: Controlled vocabulary enforcement
- **Schema Consistency**: Cross-system schema validation and sync

### Chat History Constraints
- **Message Immutability**: Historical messages preserved for audit
- **Conversation Limits**: Maximum message count per conversation
- **User Isolation**: Strict user-based data segregation
- **Retention Policy**: Configurable conversation retention periods

## Data Flow Diagrams

### Chat History Data Flow
```
User Request → FastAPI Router → ChatHistoryService → MongoDB (persistent) + Redis (cache)
                                     ↓
Response ← JSON Formatting ← Conversation Retrieval ← Dual Storage Access
```

### Query Execution Data Flow  
```
Natural Language Query → Query Service → Databricks SQL → Knowledge Graph Context
            ↓                              ↓                    ↓
    MongoDB Storage ← LLM Processing ← Result Aggregation ← Glossary Enrichment
```

### SDVS Synchronization Flow
```
Databricks Schema → SDVS Service → Knowledge Graph
        ↓              ↓                ↓
Domain Values → Batch Processing → Term Management
        ↓              ↓                ↓ 
Validation ← Sync Status ← Bi-directional Check
```

### User Security Data Flow
```
Bearer Token → Token Exchange → Databricks Security Query → Profile Processing
     ↓              ↓                      ↓                      ↓
Access Control ← Geography Rules ← Hierarchy Evaluation ← Category Assignment
```

## Monitoring & Observability

### Database Health Monitoring
- **MongoDB**: Connection pool monitoring, document count tracking
- **Redis**: Memory usage, hit/miss ratios, connection health
- **Databricks**: Query performance, warehouse status, connection latency
- **Knowledge Graph**: API response times, sync status, error rates

### Logging & Audit Trail
- **Chat History**: All conversation operations logged with user context
- **SDVS Operations**: Batch processing status, sync validation results
- **User Access**: Security profile retrievals and access decisions
- **Database Operations**: Connection status, query performance, error tracking

---
_Last updated: January 2025 - Comprehensive database architecture documentation_
