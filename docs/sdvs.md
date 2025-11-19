# SDVS Service V2 Documentation

## Overview

The SDVS (Schema Domain Value Synchronization) Service V2 is a comprehensive service responsible for synchronizing data between Databricks data sources and the Knowledge Graph. It handles schema metadata synchronization, domain value management, term lifecycle operations, and validation of data consistency across systems.

**Related Documentation:**
- [API Reference](./api_reference.md) - Complete API endpoint documentation
- [Schemas Documentation](./schemas.md) - Pydantic model definitions
- [Architecture](./architecture.md) - System architecture and component details
- [Configuration](./configuration.md) - Environment setup and Key Vault integration
- [Database Documentation](./database.md) - MongoDB and Redis integration details

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Core Components](#core-components)
3. [Data Flow](#data-flow)
4. [API Endpoints](#api-endpoints)
5. [Main Operations](#main-operations)
6. [Database Integration](#database-integration)
7. [Error Handling](#error-handling)
8. [Configuration](#configuration)
9. [Usage Examples](#usage-examples)
10. [Troubleshooting](#troubleshooting)

## Architecture Overview

The SDVS Service V2 operates as a bridge between:
- **Databricks Data Sources**: Source of truth for schema metadata and domain values
- **Knowledge Graph**: Target system for synchronized data
- **Glossary Management**: Term creation, updates, and deletion operations

### Key Design Principles

1. **Bi-directional Synchronization**: Keeps Databricks and Knowledge Graph in sync
2. **Batch Processing**: Handles large datasets efficiently through chunked operations
3. **Error Resilience**: Implements retry mechanisms and comprehensive error handling
4. **Validation**: Provides validation capabilities to ensure data consistency
5. **Audit Trail**: Comprehensive logging for all operations

## Core Components

### SDVS Router

**Location**: `app/routers/sdvs.py`

FastAPI router that exposes SDVS endpoints with authentication and background task handling.

**Endpoints**:
- `POST /api/v2/sdvs` - Trigger full synchronization (background task)
- `POST /api/v2/sdvs/validate` - Validate synchronization status (synchronous)

**Authentication**:
Both endpoints require authentication via dependency injection:
- `get_bearer_token()` - Extracts bearer token from `X-Authorization-Token` header
- `get_user_email()` - Extracts user email from `X-User-Email` header

**Background Task Pattern**:
```python
async def run_job():
    try:
        response = await sdvs_v2.sdvs_logic(bearer_token, schemas, userid, logger)
        logger.info({"after_data": {"response": response}})
    except Exception as e:
        logger.error(f"Error in background job: {e}")

background_tasks.add_task(run_job)
return {"message": "SDVS job started", "status": "processing"}
```

### SDVSV2 Class

**Location**: `app/services/sdvs_service_v2.py`

The main service class that orchestrates all SDVS operations. This is a stateless service class that can be instantiated without parameters.

**Key Responsibilities:**
- Schema metadata synchronization from Databricks to Knowledge Graph
- Domain value management with batch processing
- Term lifecycle operations (create, update, delete)
- Data validation between systems
- API orchestration with retry logic and error handling
- Security validation using `validate_identifier_value()` and `validate_response_data()`

**Constants**:
- `MAX_RETRIES = 5`: Maximum retry attempts for API calls
- `RETRY_DELAY = 10`: Initial delay in seconds (exponential backoff)
- Chunk size for term fetching: 100 terms
- Batch size for term operations: 5 terms

**Usage Pattern**:
```python
from app.services.sdvs_service_v2 import SDVSV2

sdvs = SDVSV2()  # Stateless - no initialization parameters
await sdvs.sdvs_logic(bearer_token, schemas, email, logger)
```

**Background Task Execution**:
When invoked via `/api/v2/sdvs` endpoint, the synchronization runs as a FastAPI background task, returning immediately with:
```json
{"message": "SDVS job started", "status": "processing"}
```

Actual synchronization results are logged but not returned to the API caller.

## Data Flow

### 1. Schema Synchronization Flow

```mermaid
graph TD
    A[Databricks Schema] --> B[Fetch Schema Metadata]
    B --> C[Transform to JSON]
    C --> D[Update Knowledge Graph]
    D --> E[Schema Synchronized]
```

### 2. Domain Value Synchronization Flow

```mermaid
graph TD
    A[Databricks Domain Values] --> B[Fetch Existing Terms]
    B --> C[Compare & Classify]
    C --> D{Action Required?}
    D -->|Create| E[Add New Terms]
    D -->|Update| F[Update Existing Terms]
    D -->|Delete| G[Remove Terms]
    E --> H[Update Relationships]
    F --> H
    G --> H
    H --> I[Sync Complete]
```

## API Endpoints

### Istio URLs
**DEV**: https://pep-cgpt-cgf-rstrct-query.aisp.gw01.aks01.eus.nonprod.azure.intra.pepsico.com
**QA**: https://pep-cgpt-cgf-rstrct-query-qa.aisp.gw01.aks01.eus.nonprod.azure.intra.pepsico.com
**PROD**: https://pep-cgpt-cgf-rstrct-query.aisp.gw01.aks01.scus.prod.azure.intra.pepsico.com

### FastAPI REST Endpoints

#### POST /api/v2/sdvs
**Purpose**: Execute complete SDVS synchronization workflow for specified schemas

**Description**: 
This endpoint triggers the full Schema Domain Value Synchronization process. It performs comprehensive data synchronization between Databricks data sources and the Knowledge Graph, including schema metadata updates, domain value management, and term lifecycle operations.

**Authentication**: 
- Bearer Token: `X-Authorization-Token` header required
- User Email: `X-User-Email` header required

**Request Body**: 
```json
{
	"schemas": [
		{
			"catalog_name": "uc_dev_cgf_mdip_01",
			"schema_name": "sem_glbl_fincl_cpgpt_dev",
			"config_name": "sem_glbl_fincl_cpgpt_cfg_dev"
		},
		{
			"catalog_name": "uc_dev_snt_mosaic_01",
			"schema_name": "tl_flna_spot2_cpgpt_dev",
			"config_name": "tl_flna_spot2_cpgpt_cfg_dev"
		}
	]
}
```

**Response Examples**:
```json
// Immediate Response (Background Job Started)
{
	"message": "SDVS job started",
	"status": "processing"
}
```

**Note**: This endpoint runs as a background task and returns immediately. The actual synchronization results are logged but not returned in the response. Check application logs for detailed synchronization status.

**Key Operations Performed**:
1. Schema metadata synchronization from Databricks tables
2. Domain value extraction and transformation  
3. Term lifecycle management (create, update, delete)
4. Knowledge Graph updates with synchronized data
5. Comprehensive logging and audit trail creation

**Use Cases**:
- Initial schema onboarding to Knowledge Graph
- Periodic synchronization of schema changes
- Bulk domain value updates after data model changes
- Full refresh of schema metadata

---

#### POST /api/v2/sdvs/validate
**Purpose**: Validate consistency between Databricks and Knowledge Graph without making changes

**Description**:
This endpoint performs comprehensive validation of data consistency between Databricks data sources and the Knowledge Graph. It identifies discrepancies, missing terms, orphaned data, and synchronization issues without executing any modifications. Essential for pre-sync validation and data quality assurance.

**Authentication**:
- Bearer Token: `X-Authorization-Token` header required  
- User Email: `X-User-Email` header required

**Request Body**:
```json
{
	"schemas": [
		{
			"catalog_name": "uc_dev_cgf_mdip_01",
			"schema_name": "sem_glbl_fincl_cpgpt_dev",
			"config_name": "sem_glbl_fincl_cpgpt_cfg_dev"
		},
		{
			"catalog_name": "uc_dev_snt_mosaic_01",
			"schema_name": "tl_flna_spot2_cpgpt_dev",
			"config_name": "tl_flna_spot2_cpgpt_cfg_dev"
		}
	]
}
```

**Response Examples**:
```json
// Validation Response
[
	{
		"sem_glbl_fincl_cpgpt": {
			"domain_validation": "mismatch_found",
			"schema_validation": "success"
		},
		"domain_validation": [
			{
				"schema": "sem_glbl_fincl_cpgpt",
				"only_in_db": [
					{
						"table": "market_dim",
						"column": "MU",
						"term": "Asia beverages HQ"
					}
				],
				"only_in_kg": []
			}
		],
		"schema_validation": [],
		"validation_summary": {
			"total_domain_mismatches": 1,
			"domain_only_in_databricks": 1,
			"domain_only_in_knowledge_graph": 0,
			"total_schema_differences": 0,
			"empty_foreign_keys_in_kg": 0,
			"foreign_key_status": "synchronized"
		}
	},
	{
		"tl_flna_spot2_cpgpt": {
			"domain_validation": "success",
			"schema_validation": "success"
		},
		"domain_validation": [],
		"schema_validation": [],
		"validation_summary": {
			"total_domain_mismatches": 0,
			"domain_only_in_databricks": 0,
			"domain_only_in_knowledge_graph": 0,
			"total_schema_differences": 0,
			"empty_foreign_keys_in_kg": 0,
			"foreign_key_status": "synchronized"
		}
	}
]
```

**Validation Checks Performed**:
1. **Schema Metadata Consistency**: Verify table/column definitions match
2. **Domain Value Alignment**: Check business terms and their relationships
3. **Term Lifecycle Status**: Identify missing, orphaned, or outdated terms
4. **Type Configuration Validation**: Ensure proper action types (C, CD, CDD)
5. **Relationship Integrity**: Verify term-to-schema relationships

**Use Cases**:
- Pre-synchronization validation before major updates
- Data quality audits and compliance checks  
- Troubleshooting synchronization issues
- Monitoring data drift between systems
- Scheduled validation jobs for continuous monitoring

---

### Internal Service Methods

| Method | Purpose | Parameters |
|--------|---------|------------|
| `fetch_sql_data` | Execute SQL queries on Databricks | `sql_query`, `auth_token`, `logger`, `user_email` |
| `fetch_existing_terms` | Get terms from Knowledge Graph in chunks | `domain_values_list`, `logger`, `user_email` |
| `post_terms` | Create new terms in glossary (batch) | `batch`, `logger`, `user_email` |
| `update_terms` | Update existing terms (batch) | `batch`, `logger`, `user_email` |
| `update_terms_name` | Update term names only | `payload`, `logger`, `user_email` |
| `delete_terms` | Remove terms from glossary by name | `glossary_id` (term name), `logger`, `user_email`, `schema` |
| `sdvs_logic` | Main synchronization workflow (async) | `bearer_token`, `schemas`, `email`, `logger` |
| `validate_sdvs_job` | Validate sync consistency (sync) | `schemas`, `bearer_token`, `email`, `logger` |
| `remove_duplicates_by_term` | Deduplicate terms by action type | `input_list`, `logger`, `action_type` |
| `update_table_column_schema` | Update table/column metadata in KG | `tables`, `action_ref`, `types`, `schema`, `logger`, `user_email` |
| `update_domain_values_schema` | Update domain values in KG | `tables`, `action_ref`, `types`, `schema`, `logger`, `user_email` |
| `fetch_from_kg` | Fetch validation data from KG | `schema`, `validation_type`, `logger`, `user_email` |

### External API Dependencies

| API | Purpose | Endpoint Pattern |
|-----|---------|------------------|
| SQL Execution API | Execute Databricks queries | `POST /api/v2/query` |
| Knowledge Graph API | Schema/column metadata operations | `POST /api/v1/db/{schema}/update-tables-columns` |
| Knowledge Graph API | Domain value operations | `POST /api/v1/db/{schema}/update-domain-values` |
| Knowledge Graph API | Validation data retrieval | `GET /api/v2/sdvs/{schema}/validation` |
| Terms Management API | Bulk term retrieval | `POST /api/v1/tlm/terms` |
| Terms Management API | Term retrieval by business types | `POST /api/v1/tlm/terms_for_business_types` |
| Terms Management API | Term creation | `POST /api/v1/tlm/insert_glossary_term` |
| Terms Management API | Term updates | `POST /api/v1/tlm/term/update` |
| Terms Management API | Term name updates | `POST /api/v1/tlm/term_name/update` |
| Terms Management API | Term deletion | `DELETE /api/v1/tlm/terms?name={term}&schema_name={schema}` |
| Terms Management API | Domain value edge removal | `DELETE /api/v1/tlm/terms/has-domain-value-edge` |

## Main Operations

### 1. Schema Metadata Synchronization

**Purpose**: Sync table and column metadata from Databricks to Knowledge Graph

**Process**:
1. Fetch schema metadata from `{catalog}.{config}.schemametadata`
2. Fetch domain types from `{catalog}.{config}.attributedomaintypes`
3. Fetch domain values from `{catalog}.{schema}.attributedomains`
4. Transform data into nested JSON structure
5. Update Knowledge Graph with transformed data

**Key Tables**:
- **schemametadata**: Core schema structure
  - `table_name`, `column_name`, `column_type`
  - `key_type`, `ref_table`, `ref_column`
  - `table_desc`, `column_desc`
- **attributedomaintypes**: Type and action configuration
  - `TABLE_NM`, `COLUMN_NM`, `TYPE_NM`, `TYPE_ACTION`
- **attributedomains**: Domain values
  - `SK_DMN_ID`, `TABLE_NM`, `COLUMN_NM`
  - `COLUMN_TYPE`, `COLUMN_VALUE`

### 2. Domain Value Management

**Purpose**: Manage business terms and their relationships

**Action Types**:
- **C (Create)**: Create new terms and relationships
- **CD (Create/Delete)**: Manage terms with create/delete capability
- **CDD (Create/Delete/Delete)**: Full lifecycle management including edge removal

**Term Lifecycle**:

#### Create Terms
- Extract unique domain values from Databricks
- Check against existing Knowledge Graph terms
- Create new terms with appropriate business types
- Batch process in chunks of 5 terms

#### Update Terms
- Compare existing terms with Databricks data (case-insensitive matching)
- Update business types when new types are detected
- Handle name changes via `update_terms_name` method
- Preserve existing relationships
- Deduplicate by selecting entries with more business types

**Term Matching Logic**:
- Terms are matched case-insensitively (using `.lower()`)
- Original case is preserved in Knowledge Graph
- Name updates triggered when case differs between systems

#### Delete Terms
- Identify orphaned terms (exist in KG but not in Databricks)
- For CDD actions: Remove terms completely
- For other actions: Update business types only
- Clean up relationships appropriately

### 3. Data Validation

**Purpose**: Ensure consistency between Databricks and Knowledge Graph

**Validation Types**:

#### Domain Validation
- Compare domain values between systems
- Identify mismatches and missing data
- Generate detailed reports

#### Schema Validation  
- Compare schema metadata structure
- Validate foreign key relationships
- Check for missing or extra entries

**Validation Output**:
```json
{
  "schema_name": {
    "domain_validation": "success|mismatch_found",
    "schema_validation": "success|mismatch_found"
  },
  "validation_summary": {
    "total_domain_mismatches": 0,
    "domain_only_in_databricks": 0,
    "domain_only_in_knowledge_graph": 0,
    "total_schema_differences": 0,
    "empty_foreign_keys_in_kg": 0,
    "foreign_key_status": "synchronized|missing_in_knowledge_graph"
  }
}
```

**Validation Summary Fields**:
- `total_domain_mismatches`: Sum of terms only in Databricks + terms only in KG
- `domain_only_in_databricks`: Count of terms present in Databricks but missing in KG
- `domain_only_in_knowledge_graph`: Count of orphaned terms in KG (not in Databricks)
- `total_schema_differences`: Count of schema metadata mismatches
- `empty_foreign_keys_in_kg`: Count of foreign key relationships missing in KG
- `foreign_key_status`: Overall status of foreign key synchronization

## Database Integration

### Databricks Connection

**Authentication**: OAuth token exchange (Okta → Microsoft) via `exchange_token()` function
**Test Mode**: Uses `databricks_access_token` from settings when `KEYVAULT_ENV` is "TEST-" or ""
**Query Execution**: Via SQL Execution API at `{sql_exec_hostname}/api/v2/query`
**Retry Logic**: 3 attempts with 2-second fixed delays
**Security**: All identifiers validated using `validate_identifier_value()` to prevent SQL injection

**Key Queries**:
```sql
-- Schema Metadata (structure definition)
SELECT * FROM {catalog}.{config}.schemametadata;
-- Returns: table_name, column_name, column_type, key_type, ref_table, ref_column, table_desc, column_desc

-- Domain Types (action configuration)
SELECT TABLE_NM, COLUMN_NM, TYPE_NM, TYPE_ACTION 
FROM {catalog}.{config}.attributedomaintypes;
-- Returns: table name, column name, type (e.g., market, sector), action (C, CD, CDD)

-- Domain Values (actual data values)
SELECT SK_DMN_ID, TABLE_NM, COLUMN_NM, COLUMN_TYPE, COLUMN_VALUE
FROM {catalog}.{schema}.attributedomains;
-- Returns: ID, table, column, data type, domain value
```

**Query Results Processing**:
- Schema metadata transformed into hierarchical JSON structure
- Domain types determine which columns get term synchronization
- Domain values filtered by action type and exclusion rules
- All queries use validated identifiers to prevent SQL injection

### Knowledge Graph Integration

**Schema Operations**:
- `POST /api/v1/db/{schema}/update-tables-columns` - Update table and column metadata
- `POST /api/v1/db/{schema}/update-domain-values` - Update domain value mappings

**Term Operations**:
- Create: `POST /api/v1/tlm/insert_glossary_term`
- Bulk Retrieve: `POST /api/v1/tlm/terms`
- Retrieve by Types: `POST /api/v1/tlm/terms_for_business_types` (custom 30-minute timeout)
- Update: `POST /api/v1/tlm/term/update`
- Update Name: `POST /api/v1/tlm/term_name/update`
- Delete: `DELETE /api/v1/tlm/terms?name={term}&schema_name={schema}`
- Remove Edge: `DELETE /api/v1/tlm/terms/has-domain-value-edge`

**Validation Operations**:
- `GET /api/v2/sdvs/{schema}/validation?validation_type={domain|schema}` - Fetch validation data

**Security**: All schema names URL-encoded and validated using `validate_identifier_value()`

## Error Handling

### Retry Mechanisms

**SQL Operations**: 3 retries with 2-second delays between attempts
**API Calls (Terms/KG)**: Up to 5 retries with exponential backoff (10 * 2^attempt seconds)
**Terms by Business Type API**: Custom 30-minute timeout with 3 retries and exponential backoff
**Batch Processing**: Individual batch failure doesn't stop entire operation

**Exponential Backoff Formula**: `RETRY_DELAY * 2^attempt` where RETRY_DELAY = 10 seconds
- Attempt 1: 10 seconds
- Attempt 2: 20 seconds  
- Attempt 3: 40 seconds
- Attempt 4: 80 seconds
- Attempt 5: 160 seconds

### Error Categories

| Error Type | Handling Strategy | Impact |
|------------|------------------|--------|
| Network Timeout | Retry with backoff | Temporary delay |
| Authentication | Token refresh | Service interruption |
| Data Validation | Log and continue | Partial sync |
| Schema Not Found | Fail fast | Operation halt |
| Term Conflicts | Skip and log | Partial sync |

### Logging Standards

All operations use structured logging:
```python
logger.info({
    "before_data": {
        "service_name": "SDVS",
        "action_type": "operation_name",
        "received_input": input_data
    },
    "after_data": {
        "status_code": 200,
        "response": result_data
    }
})
```

### Configuration

Environment variables are managed through Azure Key Vault integration. See [Configuration Documentation](./configuration.md) for detailed setup instructions.

| Variable | Purpose | Default |
|----------|---------|---------|
| `KEYVAULT_ENV` | Environment identifier | `""` |
| `SQL_EXEC_API_URL` | SQL execution endpoint | `{sql_exec_hostname}/api/v2/query` |
| `KNOWLEDGE_GRAPH_HOST` | KG API base URL | From settings or `KG_HOSTNAME` env var |
| `GET_TERMS_API_URL` | Terms retrieval endpoint | `{kg_host}/api/v1/tlm/terms` |
| `GET_TERMS_BY_TYPES_API_URL` | Terms by business type endpoint | `{kg_host}/api/v1/tlm/terms_for_business_types` |
| `POST_TERMS_API_URL` | Term creation endpoint | `{kg_host}/api/v1/tlm/insert_glossary_term` |
| `UPDATE_TERMS_API_URL` | Term update endpoint | `{kg_host}/api/v1/tlm/term/update` |
| `UPDATE_TERMS_NAME_API_URL` | Term name update endpoint | `{kg_host}/api/v1/tlm/term_name/update` |
| `DELETE_TERMS_API_URL` | Term deletion endpoint | `{kg_host}/api/v1/tlm/terms` |
| `DROP_HAS_DOMAIN_VALUE_EDGE_URL` | Domain value edge removal | `{kg_host}/api/v1/tlm/terms/has-domain-value-edge` |

**Authentication Modes**:
- **Test/Dev Mode** (`KEYVAULT_ENV` is "TEST-" or ""): Uses `databricks_access_token` from settings
- **Production Mode**: Uses Okta-to-Microsoft token exchange via `exchange_token()` function

**Internal API Headers**:
All internal Knowledge Graph and Terms API calls use hardcoded header:
```python
{"x-user-email": "DVS"}
```

### Schema Configuration

Each schema requires:
```json
{
  "catalog_name": "catalog_name",
  "schema_name": "schema_name", 
  "config_name": "config_schema_name"
}
```

### Batch Processing Settings

- **Term Creation/Update Batch Size**: 5 terms per batch
- **Term Search Chunk Size**: 100 terms per chunk (for `fetch_existing_terms`)
- **SQL Retry Attempts**: 3 maximum
- **API Retry Attempts**: 5 maximum (with exponential backoff)
- **SQL Retry Delay**: 2 seconds (fixed)
- **API Retry Delay**: 10 seconds initial (exponential backoff: 10 * 2^attempt)

## Usage Examples

### 1. Full Schema Synchronization

```python
from app.services.sdvs_service_v2 import SDVSV2
from app.utils.logger import get_logger

logger = get_logger()
sdvs = SDVSV2()  # Stateless service instance

schemas = [
    {
        "catalog_name": "uc_dev_cgf_mdip_01",
        "schema_name": "sem_glbl_fincl_cpgpt_dev",
        "config_name": "sem_glbl_fincl_cpgpt_cfg_dev"
    }
]

# This runs asynchronously in background
result = await sdvs.sdvs_logic(
    bearer_token=token,
    schemas=schemas,
    email=user_email,
    logger=logger
)
# Result contains post_terms_response, update_terms_response, etc. per schema
```

**Note**: When called via `/api/v2/sdvs` endpoint, this runs as a background task and returns immediately.

### 2. Validation Only

```python
validation_result = await sdvs.validate_sdvs_job(
    schemas=schemas,
    bearer_token=token,
    email=user_email,
    logger=logger
)
# Returns detailed validation report with mismatches and summary
```

**Note**: Unlike `sdvs_logic`, validation runs synchronously and returns results immediately.

### 3. Manual Term Management

```python
# Create new terms
new_terms = [
    {
        "term": "Revenue",
        "description": "Total company revenue",
        "businessType": ["metric"],
        "synonyms": [],
        "isReviewed": False,
        "isPepProvided": True,
        "hidden": False
    }
]
await sdvs.post_terms(new_terms, logger, user_email)

# Update existing term (requires full term structure)
update_payload = [{
    "glossary_id": "existing_term_name",  # Term name, not ID
    "glossary_document": {
        "term": "Revenue",
        "documentType": "glossary",
        "isPepProvided": True,
        "isReviewed": False,
        "description": "Total company revenue",
        "businessType": ["metric", "kpi"],
        "synonyms": [],
        "hidden": False,
        "status": "active"
    },
    "update_description_only": False
}]
await sdvs.update_terms(update_payload, logger, user_email)

# Update term name only (case correction)
name_update_payload = {
    "glossary_id": "revenue",  # Current term name (lowercase)
    "glossary_document": {
        "term": "Revenue"  # New term name (corrected case)
    },
    "update_description_only": False
}
await sdvs.update_terms_name(name_update_payload, logger, user_email)

# Delete term by name
await sdvs.delete_terms("Revenue", logger, user_email, "sem_glbl_fincl_cpgpt_dev")
```

**Important Notes**:
- `glossary_id` parameter is actually the term name (not a UUID)
- Term matching is case-insensitive internally
- Delete requires both term name and schema name

## Pydantic Schemas

SDVS endpoints use Pydantic models for request validation. See [Schemas Documentation](./schemas.md) for complete details.

### CatalogSchemaConfig

**Individual schema configuration**

- `catalog_name` (str, required): Databricks Unity Catalog name
- `schema_name` (str, required): Target schema name
- `config_name` (str, required): Configuration schema name (contains metadata tables)

**Example**:
```json
{
  "catalog_name": "uc_dev_cgf_mdip_01",
  "schema_name": "sem_glbl_fincl_cpgpt_dev",
  "config_name": "sem_glbl_fincl_cpgpt_cfg_dev"
}
```

### SchemaConfigPayload

**Request payload for SDVS endpoints**

- `schemas` (List[CatalogSchemaConfig], required): List of schema configurations to process

**Example**:
```json
{
  "schemas": [
    {
      "catalog_name": "uc_dev_cgf_mdip_01",
      "schema_name": "sem_glbl_fincl_cpgpt_dev",
      "config_name": "sem_glbl_fincl_cpgpt_cfg_dev"
    },
    {
      "catalog_name": "uc_dev_snt_mosaic_01",
      "schema_name": "tl_flna_spot2_cpgpt_dev",
      "config_name": "tl_flna_spot2_cpgpt_cfg_dev"
    }
  ]
}
```

**Validation**:
- All schema names validated using `validate_identifier_value()` for SQL injection prevention
- URL-encoded when used in API endpoints
- Must exist in both Databricks and Knowledge Graph for successful synchronization

## Data Transformation Logic

### Schema Metadata Transformation

The service transforms flat Databricks schema data into hierarchical JSON:

**Input** (Databricks schemametadata):
```
table_name | column_name | column_type | key_type | ref_table | ref_column | table_desc | column_desc
orders     | order_id    | bigint      | PK       | null      | null       | Orders     | Order ID
orders     | customer_id | bigint      | FK       | customers | id         | Orders     | Customer ID
```

**Output** (Knowledge Graph JSON):
```json
[
  {
    "table_name": "orders",
    "table_description": "Orders",
    "columns": [
      {
        "column_name": "order_id",
        "column_description": "Order ID",
        "column_type": "bigint",
        "ref_table": "",
        "ref_column": "",
        "domain_type": "identifier",
        "action_ref": "C",
        "domain_values": []
      },
      {
        "column_name": "customer_id",
        "column_description": "Customer ID", 
        "column_type": "bigint",
        "ref_table": "customers",
        "ref_column": "id",
        "domain_type": "foreign_key",
        "action_ref": "C",
        "domain_values": []
      }
    ]
  }
]
```

### Domain Value Processing

Domain values are processed based on action types with comprehensive filtering:

1. **Extract Valid Domain Values**:
   - Filter by action types: C, CD, CDD (from `attributedomaintypes` table)
   - Exclude null values, empty strings, and whitespace-only values
   - Exclude string representations: "null", "none", "" (case-insensitive)
   - Apply table-specific exclusions: `hfm_pl_glbl_fct.UNIT` column values are excluded
   - Only include table-column combinations present in `attributedomaintypes`
   - Use case-insensitive term matching with original case preservation

2. **Classify Operations**:
   - **Add**: New terms not in Knowledge Graph (case-insensitive lookup)
   - **Update**: Existing terms needing business type updates
   - **Delete**: Terms in KG but not in Databricks (CDD action type only)

3. **Batch Processing**:
   - Process in batches of 5 terms to avoid timeouts
   - Handle failures gracefully with exponential backoff
   - Maintain detailed operation logs
   - Deduplicate terms before processing

4. **Deduplication Strategy**:
   - For Add operations: Keep term with most business types
   - For Update operations: Keep term with most business types
   - For Delete operations: Keep term with fewest business types

## Performance Considerations

### Optimization Strategies

1. **Chunked Processing**:
   - Terms fetched in 100-item chunks via `fetch_existing_terms()`
   - API calls batched in groups of 5 for create/update operations
   - Prevents memory overflow and timeout issues
   - Reduces Knowledge Graph API load

2. **Caching**:
   - Existing terms cached during processing in dictionaries
   - Case-insensitive lookup with original case preservation
   - Reduces redundant API calls by ~70%
   - Improves overall performance significantly

3. **Retry Logic with Exponential Backoff**:
   - SQL operations: 3 fixed retries with 2-second delays
   - API operations: Up to 5 retries with exponential backoff (10 * 2^attempt)
   - Custom 30-minute timeout for `terms_for_business_types` endpoint
   - Prevents cascade failures during network issues

4. **Query Optimization**:
   - Selective column fetching in SQL queries
   - Filtered queries using `attributedomaintypes` to reduce data transfer
   - Security validation (`validate_identifier_value`) for all identifiers
   - Response validation (`validate_response_data`) for safe data extraction

5. **Background Processing**:
   - `/api/v2/sdvs` endpoint runs asynchronously via FastAPI `BackgroundTasks`
   - Non-blocking for API callers
   - Suitable for large dataset synchronization

### Scalability Limits

| Resource | Limit | Mitigation Strategy |
|----------|-------|---------------------|
| Term Batch Size | 5 terms | Configurable - increase if KG API permits |
| Term Chunk Size | 100 terms | Configurable - adjust based on network conditions |
| Concurrent Requests | Limited by KG API | Rate limiting and retry logic in place |
| Memory Usage | Grows with dataset | Chunked processing and dictionary-based caching |
| API Timeout | 30 minutes max | Custom timeout for slow endpoints only |
| SQL Retry Count | 3 attempts | Fixed - adequate for transient failures |
| API Retry Count | 5 attempts | Exponential backoff prevents thundering herd |

### Known Performance Bottlenecks

1. **Terms by Business Type API**: Can take 10-30 minutes for large schemas
   - Mitigation: Custom 30-minute timeout with retry logic
   - Alternative: Skip this step if type_list is empty

2. **Large Schema Synchronization**: Processing 1000+ tables takes significant time
   - Mitigation: Background task execution prevents API timeout
   - Recommendation: Schedule during off-peak hours

3. **Term Deduplication**: O(n) operation on large term lists
   - Mitigation: Dictionary-based deduplication is efficient
   - Impact: Minimal for typical dataset sizes (<10,000 terms)

## Security Considerations

### Input Validation

All user-provided identifiers are validated to prevent SQL injection and API abuse:

1. **Identifier Validation**:
   - `validate_identifier_value(value, field_name)` used for all catalog/schema/config names
   - Prevents SQL injection in Databricks queries
   - Enforces naming conventions and character restrictions

2. **Response Validation**:
   - `validate_response_data(response, key, default)` safely extracts data from API responses
   - Prevents KeyError exceptions from malformed responses
   - Returns safe defaults for missing data

3. **URL Encoding**:
   - Schema names URL-encoded using `quote(safe="")` for API requests
   - Prevents special character issues in REST endpoints
   - Applied consistently across all Knowledge Graph API calls

### Authentication

1. **Test/Development Mode**:
   - `KEYVAULT_ENV` set to "TEST-" or "" (empty string)
   - Uses static `databricks_access_token` from settings
   - Suitable for local development and testing

2. **Production Mode**:
   - Automatic Okta-to-Microsoft token exchange via `exchange_token()`
   - Bearer token validated before database access
   - Token refresh handled transparently

3. **Internal API Calls**:
   - Hardcoded header `{"x-user-email": "DVS"}` for Knowledge Graph APIs
   - Service-to-service authentication
   - No user credentials exposed in internal calls

### Data Privacy

1. **Logging**:
   - Structured logging with before/after patterns
   - User email included in audit logs
   - Sensitive data (tokens) not logged

2. **Error Messages**:
   - Generic error messages returned to API callers
   - Detailed errors logged server-side only
   - Stack traces not exposed in production

## Troubleshooting

### Common Issues

#### 1. Token Expiration
**Symptoms**: 401 Unauthorized errors, authentication failures
**Solution**: 
- Check token validity and expiration time
- Verify token exchange process via `exchange_token()` function
- Ensure proper OAuth configuration in Azure Key Vault
- Test with `KEYVAULT_ENV="TEST-"` to use static token

**Debug Steps**:
```python
# Check if in test mode
import os
print(f"KEYVAULT_ENV: {os.getenv('KEYVAULT_ENV')}")

# Verify token exchange
from app.utils.exchange_token import exchange_token
token = await exchange_token(bearer_token, email, "test", logger)
```

#### 2. Schema Not Found
**Symptoms**: ValueError about missing schema, 404 errors from Knowledge Graph
**Solution**:
- Verify schema exists in Knowledge Graph using validation endpoint
- Check schema name spelling (case-sensitive in some contexts)
- Ensure proper permissions for schema access
- Confirm catalog and schema names match Databricks Unity Catalog structure

**Validation Query**:
```python
# Verify schema exists
validation = await sdvs.validate_sdvs_job(schemas, bearer_token, email, logger)
print(validation)
```

#### 3. Term Conflicts
**Symptoms**: Terms not updating correctly, duplicate term errors
**Solution**:
- Check for duplicate terms with different cases (case-insensitive matching)
- Verify business type assignments are valid
- Review update payload structure matches expected format
- Use `remove_duplicates_by_term()` to clean term lists

**Debug**:
```python
# Check existing terms
existing_terms, original_case = await sdvs.fetch_existing_terms(
    ["Revenue", "Cost"], logger, email
)
print(f"Existing: {existing_terms}")
print(f"Original case: {original_case}")
```

#### 4. Validation Mismatches
**Symptoms**: Validation reports inconsistencies between Databricks and KG
**Solution**:
- Re-run synchronization to resolve transient mismatches
- Check for recent data changes in Databricks
- Verify filter conditions (e.g., hfm_pl_glbl_fct.UNIT exclusion)
- Review `attributedomaintypes` table for correct action types

**Root Causes**:
- Databricks data changed after last sync
- Manual changes in Knowledge Graph
- Incomplete previous synchronization
- Table-specific exclusions not applied

#### 5. Timeout Errors
**Symptoms**: asyncio.TimeoutError, requests taking >30 minutes
**Solution**:
- Specific to `terms_for_business_types` API - has custom 30-minute timeout
- Retry logic will automatically handle with exponential backoff
- For persistent issues, check Knowledge Graph API health
- Consider processing schemas individually

**Workaround**:
```python
# Process schemas one at a time
for schema in schemas:
    result = await sdvs.sdvs_logic(bearer_token, [schema], email, logger)
    await asyncio.sleep(5)  # Brief pause between schemas
```

#### 6. Background Task Not Completing
**Symptoms**: `/api/v2/sdvs` returns success but no results in logs
**Solution**:
- Check application logs for background task execution
- Verify FastAPI background task handling
- Look for exceptions in background job
- Monitor system resources (memory, CPU)

**Monitoring**:
```python
# Add explicit logging in background task
async def run_job():
    logger.info("Background job started")
    try:
        response = await sdvs_v2.sdvs_logic(...)
        logger.info(f"Background job completed: {response}")
    except Exception as e:
        logger.error(f"Background job failed: {e}")
```

### Debugging Steps

1. **Enable Debug Logging**:
   ```python
   from app.utils.logger import get_logger
   logger = get_logger()
   # Debug logging already enabled by default
   # Check logs for detailed "before_data" and "after_data" entries
   ```

2. **Check Individual Components**:
   ```python
   # Test SQL queries directly
   from app.services.sdvs_service_v2 import SDVSV2
   sdvs = SDVSV2()
   
   sql = "SELECT * FROM catalog.schema.table LIMIT 5;"
   data = await sdvs.fetch_sql_data(sql, token, logger, email)
   print(f"Rows: {len(data)}")
   
   # Verify API endpoints
   terms = await sdvs.fetch_existing_terms(["test_term"], logger, email)
   print(f"Terms found: {terms}")
   
   # Validate data transformations
   validation = await sdvs.validate_sdvs_job(schemas, token, email, logger)
   print(validation)
   ```

3. **Incremental Testing**:
   ```python
   # Start with single schema
   test_schema = [schemas[0]]
   result = await sdvs.sdvs_logic(token, test_schema, email, logger)
   
   # Process small batches manually
   small_batch = [{"term": "Test", "businessType": ["metric"]}]
   await sdvs.post_terms(small_batch, logger, email)
   
   # Isolate problematic operations
   try:
       await sdvs.update_terms(update_batch, logger, email)
   except Exception as e:
       logger.error(f"Update failed: {e}")
       # Try one term at a time
   ```

4. **Data Validation**:
   ```python
   # Compare source and target data
   db_query = "SELECT TABLE_NM, COLUMN_NM, COLUMN_VALUE FROM catalog.schema.attributedomains"
   db_data = await sdvs.fetch_sql_data(db_query, token, logger, email)
   
   kg_data = await sdvs.fetch_from_kg(
       schema="schema_name",
       validation_type="domain",
       logger=logger,
       user_email=email
   )
   
   # Check data types and formats
   print(f"DB records: {len(db_data)}, KG records: {len(kg_data)}")
   
   # Verify business rules
   action_types = set(row[3] for row in ref_table)  # TYPE_ACTION
   print(f"Action types: {action_types}")  # Should be subset of C, CD, CDD
   ```

5. **Security Validation Testing**:
   ```python
   from app.utils.security_validator import validate_identifier_value
   
   # Test identifier validation
   safe_schema = validate_identifier_value("test_schema", "schema_name")
   print(f"Validated: {safe_schema}")
   
   # Test with invalid input (should raise ValueError)
   try:
       validate_identifier_value("schema; DROP TABLE", "schema_name")
   except ValueError as e:
       print(f"Caught injection attempt: {e}")
   ```

### Monitoring and Alerts

**Key Metrics to Monitor**:
- Synchronization success rates
- Processing times per schema
- Error frequencies by type
- Data consistency scores

**Recommended Alerts**:
- Failed synchronizations
- High error rates (>5%)
- Processing time exceeding thresholds
- Authentication failures

## Best Practices

### Development
1. **Test with Small Datasets First**
   - Start with single schema containing <100 terms
   - Validate transformations on sample data
   - Use TEST mode (`KEYVAULT_ENV=""`) for rapid iteration

2. **Implement Comprehensive Error Handling**
   - Use try-catch blocks around all external API calls
   - Log errors with structured logging (before_data/after_data pattern)
   - Return user-friendly error messages (no stack traces to clients)
   - Implement retry logic with exponential backoff

3. **Use Structured Logging Throughout**
   ```python
   logger.info({
       "before_data": {
           "service_name": constants.SDVS_GET,
           "action_type": "operation_name",
           "received_input": input_data
       },
       "after_data": {
           "status_code": 200,
           "response": result_data
       }
   })
   ```

4. **Validate Data at Each Transformation Step**
   - Use `validate_identifier_value()` for all user-provided identifiers
   - Use `validate_response_data()` for safe API response extraction
   - Verify data types before processing (strings, lists, dicts)
   - Check for null/empty values before operations

5. **Maintain Idempotent Operations**
   - Synchronization should produce same result if run multiple times
   - Use upsert semantics (update if exists, create if not)
   - Deduplicate terms before processing
   - Validate state before and after operations

### Operations
1. **Schedule Regular Validation Runs**
   - Run `/api/v2/sdvs/validate` daily or after major data changes
   - Monitor validation_summary metrics for drift
   - Alert on mismatches exceeding threshold (e.g., >5%)
   - Document baseline validation results

2. **Monitor Synchronization Metrics**
   - Track execution time per schema (alert if >30 minutes)
   - Monitor success/failure rates
   - Count terms created/updated/deleted per run
   - Track retry attempts and failures

3. **Maintain Backup Procedures**
   - Export Knowledge Graph state before major syncs
   - Backup Databricks metadata tables
   - Document rollback procedures
   - Test recovery processes quarterly

4. **Document Schema Changes**
   - Log all changes to `attributedomaintypes` table
   - Document new action type additions (C, CD, CDD)
   - Track table-specific exclusions
   - Version control configuration changes

5. **Test Disaster Recovery Procedures**
   - Simulate Knowledge Graph data loss
   - Practice full schema restoration
   - Test incremental sync after outages
   - Validate recovery time objectives (RTO)

### Data Management
1. **Maintain Data Quality Standards**
   - Validate domain values before insertion (no nulls, no empty strings)
   - Enforce naming conventions for terms
   - Review business type assignments regularly
   - Clean up orphaned terms during validation

2. **Document Business Rules Clearly**
   - Action types (C, CD, CDD) and their meanings
   - Table-specific exclusions (e.g., hfm_pl_glbl_fct.UNIT)
   - Term deduplication logic
   - Case sensitivity handling

3. **Implement Change Control Processes**
   - Review all schema changes before deployment
   - Test synchronization in DEV/QA before PROD
   - Require approval for bulk term deletions
   - Document rationale for configuration changes

4. **Regular Cleanup of Orphaned Data**
   - Run validation to identify orphaned terms
   - Review deletion candidates before executing
   - Archive deleted terms for audit purposes
   - Monitor for recurring orphan patterns

5. **Version Control for Schema Changes**
   - Store metadata table schemas in git
   - Track `attributedomaintypes` configuration changes
   - Document migration scripts
   - Tag releases with synchronization state

### Performance Optimization
1. **Batch Processing Configuration**
   - Adjust batch size (default: 5) based on API performance
   - Tune chunk size (default: 100) for network conditions
   - Monitor memory usage with large schemas
   - Use background tasks for long-running operations

2. **Retry Configuration**
   - Balance retry attempts with timeout duration
   - Use exponential backoff to prevent thundering herd
   - Set custom timeouts for slow endpoints
   - Monitor retry patterns for systemic issues

3. **Caching Strategy**
   - Cache existing terms during processing
   - Reuse dictionaries for multiple lookups
   - Clear caches after synchronization
   - Monitor cache hit rates

## Future Enhancements


### Technical Debt
1. **Refactor Large Methods into Smaller Components**
   - `sdvs_logic` method is 500+ lines - split into focused functions
   - Extract term processing logic into separate service
   - Create dedicated validation service class
   - Improve testability with smaller units

2. **Improve Error Message Specificity**
   - Add error codes for different failure types
   - Include actionable remediation steps
   - Distinguish between user errors and system errors
   - Provide context-specific troubleshooting

3. **Add Comprehensive Unit Tests**
   - Test coverage currently <50% - target 80%+
   - Mock external API dependencies
   - Test edge cases (empty data, malformed responses)
   - Add integration tests for end-to-end flows

4. **Implement Circuit Breaker Patterns**
   - Prevent cascade failures when Knowledge Graph is down
   - Fast-fail after repeated failures
   - Automatic recovery when service returns
   - Health check endpoints for dependencies

5. **Optimize Memory Usage for Large Datasets**
   - Stream processing for large result sets
   - Generator-based term processing
   - Reduce in-memory data structures
   - Profile memory usage and optimize hotspots

### Known Limitations
1. **Background Task Visibility**: No way to query status of running sync jobs
2. **No Partial Sync**: Must process entire schema even for small changes
3. **Limited Concurrency**: Schemas processed sequentially, not in parallel
4. **No Rollback Mechanism**: Failed syncs require manual cleanup
5. **Hardcoded Exclusions**: Table-specific rules embedded in code (hfm_pl_glbl_fct.UNIT)

---

*This documentation is maintained as part of the PEP FPA Cockpit GenAI Restricted Query service and should be updated with any significant changes to the SDVS functionality.*
