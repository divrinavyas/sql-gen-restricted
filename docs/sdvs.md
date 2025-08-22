# SDVS Service V2 Documentation

## Overview

The SDVS (Schema Domain Value Synchronization) Service V2 is a comprehensive service responsible for synchronizing data between Databricks data sources and the Knowledge Graph. It handles schema metadata synchronization, domain value management, term lifecycle operations, and validation of data consistency across systems.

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

### SDVSV2 Class

The main service class that orchestrates all SDVS operations.

**Key Responsibilities:**
- Schema metadata synchronization
- Domain value management
- Term lifecycle operations (create, update, delete)
- Data validation between systems
- API orchestration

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
// Success Response
{
	"tl_flna_spot2_cpgpt": {
		"post_terms_response": "success",
		"update_terms_response": "success",
		"update_terms_response_for_delete": "success",
		"delete_terms_response": "success"
	}
}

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
| `fetch_existing_terms` | Get terms from Knowledge Graph | `domain_values_list`, `logger`, `user_email` |
| `post_terms` | Create new terms in glossary | `batch`, `logger`, `user_email` |
| `update_terms` | Update existing terms | `batch`, `logger`, `user_email` |
| `delete_terms` | Remove terms from glossary | `glossary_id`, `logger`, `user_email`, `schema` |
| `sdvs_logic` | Main synchronization workflow | `bearer_token`, `schemas`, `email`, `logger` |
| `validate_sdvs_job` | Validate sync consistency | `schemas`, `bearer_token`, `email`, `logger` |

### External API Dependencies

| API | Purpose | Endpoint Pattern |
|-----|---------|------------------|
| SQL Execution API | Execute Databricks queries | `POST /api/execute` |
| Knowledge Graph API | Schema/domain operations | `POST /api/v1/db/{schema}/*` |
| Terms Management API | Glossary operations | Various endpoints |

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
- Compare existing terms with Databricks data
- Update business types when new types are detected
- Handle name changes and synonym updates
- Preserve existing relationships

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
    "total_schema_differences": 0
  }
}
```

## Database Integration

### Databricks Connection

**Authentication**: OAuth token exchange (Okta → Microsoft)
**Query Execution**: Via SQL Execution API
**Retry Logic**: 3 attempts with exponential backoff

**Key Queries**:
```sql
-- Schema Metadata
SELECT * FROM {catalog}.{config}.schemametadata;

-- Domain Types
SELECT TABLE_NM, COLUMN_NM, TYPE_NM, TYPE_ACTION 
FROM {catalog}.{config}.attributedomaintypes;

-- Domain Values
SELECT SK_DMN_ID, TABLE_NM, COLUMN_NM, COLUMN_TYPE, COLUMN_VALUE
FROM {catalog}.{schema}.attributedomains;
```

### Knowledge Graph Integration

**Schema Operations**:
- `POST /api/v1/db/{schema}/update-tables-columns`
- `POST /api/v1/db/{schema}/update-domain-values`

**Term Operations**:
- Create: `POST /api/v1/terms`
- Update: `POST /api/v1/term/update`
- Delete: `DELETE /api/v1/term?name={term}&schema_name={schema}`

## Error Handling

### Retry Mechanisms

**SQL Operations**: 3 retries with 2-second delays
**API Calls**: Built-in retry logic in `timed_request`
**Batch Processing**: Individual batch failure doesn't stop entire operation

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

## Configuration

### Environment Variables

| Variable | Purpose | Default |
|----------|---------|---------|
| `KEYVAULT_ENV` | Environment identifier | `""` |
| `SQL_EXEC_API_URL` | SQL execution endpoint | Required |
| `KNOWLEDGE_GRAPH_HOST` | KG API base URL | Required |
| `GET_TERMS_API_URL` | Terms retrieval endpoint | Required |
| `POST_TERMS_API_URL` | Term creation endpoint | Required |
| `UPDATE_TERMS_API_URL` | Term update endpoint | Required |
| `DELETE_TERMS_API_URL` | Term deletion endpoint | Required |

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

- **Term Batch Size**: 5 terms per batch
- **Search Chunk Size**: 100 terms per chunk
- **Retry Attempts**: 3 maximum
- **Retry Delay**: 2 seconds

## Usage Examples

### 1. Full Schema Synchronization

```python
sdvs = SDVSV2()
schemas = [
    {
        "catalog_name": "uc_dev_cgf_mdip_01",
        "schema_name": "sem_glbl_fincl_cpgpt_dev",
        "config_name": "sem_glbl_fincl_cpgpt_dev_config"
    }
]

result = await sdvs.sdvs_logic(
    bearer_token=token,
    schemas=schemas,
    email=user_email,
    logger=logger
)
```

### 2. Validation Only

```python
validation_result = await sdvs.validate_sdvs_job(
    schemas=schemas,
    bearer_token=token,
    email=user_email,
    logger=logger
)
```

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

# Update existing term
update_payload = [{
    "glossary_id": "existing_term_id",
    "glossary_document": {
        "term": "Updated Revenue",
        "businessType": ["metric", "kpi"],
        # ... other fields
    },
    "update_description_only": False
}]
await sdvs.update_terms(update_payload, logger, user_email)

# Delete term
await sdvs.delete_terms("term_to_delete", logger, user_email, "schema_name")
```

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

Domain values are processed based on action types:

1. **Extract Valid Domain Values**:
   - Filter by action types: C, CD, CDD
   - Exclude null, empty, and whitespace-only values
   - Apply table-specific exclusions (e.g., hfm_pl_glbl_fct.UNIT)

2. **Classify Operations**:
   - **Add**: New terms not in Knowledge Graph
   - **Update**: Existing terms needing business type updates
   - **Delete**: Terms in KG but not in Databricks (CDD only)

3. **Batch Processing**:
   - Process in small batches to avoid timeouts
   - Handle failures gracefully
   - Maintain operation logs

## Performance Considerations

### Optimization Strategies

1. **Chunked Processing**:
   - Terms fetched in 100-item chunks
   - API calls batched in groups of 5
   - Prevents memory overflow and timeout issues

2. **Caching**:
   - Existing terms cached during processing
   - Reduces redundant API calls
   - Improves overall performance

3. **Parallel Processing**:
   - Multiple schemas processed independently
   - Batch operations run in parallel where possible
   - Background processing for large datasets

4. **Query Optimization**:
   - Selective column fetching
   - Filtered queries to reduce data transfer
   - Indexed lookups where possible

### Scalability Limits

| Resource | Limit | Mitigation |
|----------|-------|------------|
| Batch Size | 5 terms | Increase if API permits |
| Chunk Size | 100 terms | Configurable parameter |
| Concurrent Requests | Depends on API | Rate limiting |
| Memory Usage | Grows with dataset | Process in chunks |

## Troubleshooting

### Common Issues

#### 1. Token Expiration
**Symptoms**: 401 Unauthorized errors
**Solution**: 
- Check token validity
- Verify token exchange process
- Ensure proper OAuth configuration

#### 2. Schema Not Found
**Symptoms**: ValueError about missing schema
**Solution**:
- Verify schema exists in Knowledge Graph
- Check schema name spelling
- Ensure proper permissions

#### 3. Term Conflicts
**Symptoms**: Terms not updating correctly
**Solution**:
- Check for duplicate terms
- Verify business type assignments
- Review update payload structure

#### 4. Validation Mismatches
**Symptoms**: Validation reports inconsistencies
**Solution**:
- Re-run synchronization
- Check for recent data changes
- Verify filter conditions

### Debugging Steps

1. **Enable Debug Logging**:
   ```python
   logger.setLevel(logging.DEBUG)
   ```

2. **Check Individual Components**:
   - Test SQL queries directly
   - Verify API endpoints
   - Validate data transformations

3. **Incremental Testing**:
   - Start with single schema
   - Process small batches
   - Isolate problematic operations

4. **Data Validation**:
   - Compare source and target data
   - Check data types and formats
   - Verify business rules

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
1. Always test with small datasets first
2. Implement comprehensive error handling
3. Use structured logging throughout
4. Validate data at each transformation step
5. Maintain idempotent operations

### Operations
1. Schedule regular validation runs
2. Monitor synchronization metrics
3. Maintain backup procedures
4. Document schema changes
5. Test disaster recovery procedures

### Data Management
1. Maintain data quality standards
2. Document business rules clearly
3. Implement change control processes
4. Regular cleanup of orphaned data
5. Version control for schema changes

## Future Enhancements

### Planned Features
1. **Real-time Synchronization**: Event-driven updates
2. **Enhanced Validation**: More granular consistency checks
3. **Performance Optimization**: Parallel processing improvements
4. **Monitoring Dashboard**: Real-time status visualization
5. **Automated Recovery**: Self-healing capabilities

### Technical Debt
1. Refactor large methods into smaller components
2. Improve error message specificity
3. Add comprehensive unit tests
4. Implement circuit breaker patterns
5. Optimize memory usage for large datasets

---

*This documentation is maintained as part of the PEP FPA Cockpit GenAI Restricted Query service and should be updated with any significant changes to the SDVS functionality.*
