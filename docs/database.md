# Database Documentation

## Overview
This document describes the comprehensive database architecture, models, and data flow for the Cockpit GenAI Restricted Query Service. The service implements a multi-layered data architecture combining MongoDB for persistent storage, Redis for session caching, Databricks for analytical data, and a Knowledge Graph for metadata management.

## Data Architecture Overview
The service leverages multiple data storage systems:
- **MongoDB**: Persistent chat history and conversation storage
- **Redis**: Session caching, fast message retrieval, and WebSocket notification queue
- **Databricks**: Enterprise data warehouse for analytical queries (Unity Catalog architecture)
- **Knowledge Graph**: Glossary, schema metadata, and domain value management
- **Azure Key Vault**: Secure credential and configuration storage

## MongoDB Collections & Models

### Chat History Collections
- **Collection**: `ChatHistory` (via `MongoCollections.CHAT_HISTORY_COLLECTION` enum)
- **Managed by**: `ChatHistoryManager` in `app/services/chat_history.py`
- **Document Model**: `MongoDBChatHistory` Pydantic model
- **Primary Index**: `conversationId` (ascending, unique identifier)
- **Secondary Indexes**: 
  - `userId` (ascending, for user-based queries)
  - Compound index: `userId` + `dateCreated` (for chronological retrieval)

#### ChatHistoryManager Role Enum
The service defines message roles via an enum in `ChatHistoryManager`:
```python
class Role(Enum):
    USER = "user"
    ASSISTANT = "assistant"
    REFLECTIONS = "reflections"
```

These roles are used when persisting messages to both MongoDB and Redis.

#### MongoDB Collection Constants
The service uses an enum to define collection names consistently:
```python
class MongoCollections(Enum):
    GLOSSARY_COLLECTION_O = "Glossary-o"
    CHAT_HISTORY_COLLECTION = "ChatHistory"
    PROMPT_TEMPLATE_COLLECTION = "PromptTemplates"
```

#### MongoDB Collection Constants
The service uses an enum to define collection names consistently across the application:
```python
class MongoCollections(Enum):
    GLOSSARY_COLLECTION_O = "Glossary-o"
    CHAT_HISTORY_COLLECTION = "ChatHistory"
    PROMPT_TEMPLATE_COLLECTION = "PromptTemplates"
```

This enum is defined in `app/utils/mongo_connector.py` and should be used whenever referencing collection names to ensure consistency and prevent typos.

#### MongoDB Chat History Models (app/models/chat_history.py)
```python
# Core MongoDB Message Structure
class MongoDBMessage(BaseModel):
    message_id: str
    role: str  # "user", "assistant", or "reflections"
    content: dict  # Structured dictionary
    schema_name: Optional[str]  # Target schema name
    sentAt: datetime

# Complete Conversation Structure
class MongoDBChatHistory(BaseModel):
    conversationId: str
    userId: str
    chatTitle: Optional[str] = None
    messages: List[MongoDBMessage] = []
    dateCreated: datetime
    is_pinned: bool = False  # Pin status flag
    is_deleted: bool = False  # Soft delete flag
```

### Additional MongoDB Collections
- **Glossary-o**: Business glossary terms and definitions
- **PromptTemplates**: LLM prompt templates for different query types

## Redis Data Structures

### Session Cache Models
Redis is used for fast session data access. The service uses simplified message structures for caching:

```python
# Redis Message Format
class RedisMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str  # Serialized message content as string
```

**Important:** Unlike MongoDB, Redis does not store full message metadata. It maintains a lightweight cache of conversation messages for quick retrieval.

### Redis Connection Management
- **Service**: `RedisAdaptor` in `app/utils/redis_connector.py`
- **Configuration**: Via Azure Key Vault secrets (`redis_hostname`, `redis_port`, `redis_access_key`)
- **Usage**: Session caching, temporary message storage, performance optimization, WebSocket notification queue
- **Key Patterns**: 
  - `conversation:{conversationId}:messages` - Chat history messages
  - `websocket:pending:{userId}:{conversationId}` - Pending WebSocket notifications
- **Data Format**: Messages stored as JSON strings in Redis lists
- **Connection Pool**: Async Redis client with configurable timeouts (default: 500ms)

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
- **Identifier Security**: All catalog/schema/config names validated against security allowlist regex (see [SDVS Service Documentation](./sdvs.md))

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
    query: str
    chat_title: str
    conversation_id: str
    message_id: str
    show_summary: bool = True
    is_test_suite: bool = False
    schema_name: Optional[str] = "sem_glbl_fincl_cpgpt_dev"

class FinalResponse(BaseModel):
    backend_response: BackendResponse
    sql_outputs: Optional[list] = Field(default_factory=list)
    summary_response: SummaryResponse
    time_taken: Optional[dict] = Field(default_factory=dict)

class SQLQueryResult(BaseModel):
    user_query: str
    sql_query: str
    response: Optional[Union[Dict, List, None]] = None
    assumptions: Optional[Dict] = Field(default_factory=dict)
    status: Optional[str] = None
    error: Optional[str] = None
```

### Token Management Models (app/models/tokens.py)
```python
class TokenExchangeRequest(BaseModel):
    okta_token: str

class TokenExchangeResponse(BaseModel):
    microsoft_token: str
```

### SDVS Models (app/models/sdvs.py)
```python
class CatalogSchemaConfig(BaseModel):
    catalog_name: str
    schema_name: str
    config_name: str

class SchemaConfigPayload(BaseModel):
    schemas: List[CatalogSchemaConfig]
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
- **Key Pattern**: `conversation:{conversationId}:messages`
- **Expiration**: Session-based TTL (configurable via `redis_history_expiry` setting from Azure Key Vault)
- **Memory Optimization**: LRU eviction policy
- **Max History**: Configurable maximum message count per conversation (via `redis_max_history_length` setting from Azure Key Vault)
- **Connection**: Async Redis client with connection pooling (socket_timeout=500ms, socket_connect_timeout=500ms)
- **WebSocket Integration**: Stores pending notifications for delivery via WebSocket connections

### Databricks Optimization
- **Partitioning**: Date-based partitions for large fact tables
- **Clustering**: Business unit and geography clustering
- **Caching**: Query result caching for frequently accessed data
- **Connection Management**: API-based connections with proper timeout settings (30s default)

---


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
- **Pin/Delete Flags**: Soft delete and pin functionality via `is_deleted` and `is_pinned` boolean flags
- **Content Structure**: MongoDB stores structured dictionaries; Redis stores serialized strings

---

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
- **WebSocket Connections**: Managed by `ConnectionManager` in `app/utils/websocket_manager.py`
  - Active connection tracking per user and conversation
  - Heartbeat monitoring (5-second intervals)
  - Notification delivery status
  - Connection lifecycle management

### Logging & Audit Trail
- **Chat History**: All conversation operations logged with user context
- **SDVS Operations**: Batch processing status, sync validation results
- **User Access**: Security profile retrievals and access decisions
- **Database Operations**: Connection status, query performance, error tracking
- **WebSocket Events**: Connection establishment, message delivery, disconnections

## Related Documentation

For detailed schema definitions, see [Schemas Documentation](./schemas.md).

For API endpoint specifications, see [API Reference](./api_reference.md).

For SDVS workflow details, see [SDVS Service Documentation](./sdvs.md).

For WebSocket integration, see [Frontend WebSocket Guide](./frontend_websocket_guide.md).

For configuration details, see [Configuration Documentation](./configuration.md).

---

## Common Database Issues & Troubleshooting

### MongoDB Connection Issues
- **Symptom**: "Connection pool timeout" errors
- **Solution**: Check connection pool settings (maxPoolSize, minPoolSize) and network connectivity
- **Prevention**: Monitor active connections and implement proper connection lifecycle management

### Redis Connection Issues
- **Symptom**: "Redis connection refused" or timeout errors
- **Solution**: Verify `redis_hostname`, `redis_port`, and `redis_access_key` in Azure Key Vault
- **Prevention**: Implement connection retry logic with exponential backoff

### Databricks Query Failures
- **Symptom**: "SQL execution failed" errors
- **Solution**: Validate schema names, check Databricks access token validity, verify SQL syntax
- **Prevention**: Use parameterized queries, implement proper error handling, log failed queries

### WebSocket Notification Delivery Issues
- **Symptom**: Notifications not received by client
- **Solution**: Check Redis for pending notifications, verify ConnectionManager active connections
- **Prevention**: Implement heartbeat monitoring, log notification delivery attempts

---
_Last updated: January 23, 2025 - Enhanced with configuration details, troubleshooting, and WebSocket architecture_
