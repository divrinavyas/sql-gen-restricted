# SDVS Service Documentation

## Overview

The SDVS (Structured Data Verification Service) is a specialized component of the Cockpit-GenAI-Query system. It provides advanced data verification, validation, and structuring capabilities for specific query types, supporting robust and reliable data workflows in financial analytics and reporting.

---

## Purpose
- **Data Verification:** Ensures that incoming or processed data meets required standards and business rules.
- **Data Structuring:** Transforms and organizes data into formats suitable for downstream analytics or reporting.
- **Integration:** Acts as a supporting service for the main query pipeline, enabling additional checks or transformations as needed.
- **Glossary Management:** Maintains business terminology by syncing domain values with a glossary service.
- **Schema Management:** Synchronizes database schema metadata with knowledge graph services.
- **Domain Value Management:** Tracks and manages valid domain values for fields across database schemas.

---

## API Endpoint

- **Path:** `/api/v2/sdvs`
- **Method:** `GET`
- **Authentication:**
  - Requires `x-authorization-token` (bearer token) and `x-user-email` headers.
  - Requests without these headers will receive a `401 Unauthorized` error.

---

## Request

- **Headers:**
  - `x-authorization-token`: Bearer token for authentication (required)
  - `x-user-email`: User email for identification (required)
- **Query Parameters:** None
- **Request Body:** None (GET request)

---

## Response

- **Success (200 OK):**
  - Returns a JSON object containing the results of the SDVS logic, which may include verification status, structured data, and any relevant metadata.
  - The exact structure of the response depends on the SDVS logic and the data being processed.

- **Error Responses:**
  - `400 Bad Request`: Invalid or missing parameters.
  - `401 Unauthorized`: Missing or invalid authentication headers.
  - `404 Not Found`: Resource not found.
  - `500 Internal Server Error`: Processing error, with details in the `detail` field.

---

## Example Success Response
```json
{
  "status": "success",
  "verification": {
    "passed": true,
    "details": [
      {"field": "amount", "valid": true},
      {"field": "date", "valid": true}
    ]
  },
  "structured_data": {
    "normalized_amount": 12345.67,
    "date_iso": "2025-04-28"
  }
}
```

---

## Data Flow
The following steps describe the detailed data flow for a typical SDVS service request:

1. **Client Request Initiation**
   - A client (such as a web frontend, API consumer, or integration service) sends a GET request to the `/api/v2/sdvs` endpoint.
   - The request must include the `x-authorization-token` (bearer token) and `x-user-email` headers for authentication and user identification.

2. **API Layer Authentication & Routing**
   - The FastAPI router (`app/routers/sdvs.py`) receives the request.
   - Authentication dependencies validate the presence and validity of the required headers.
   - If authentication fails, a `401 Unauthorized` error is returned immediately.
   - If authentication succeeds, the request is routed to the SDVS service logic.

3. **Request Logging**
   - The system logs the incoming request, including user context, transaction ID, and action type, for traceability and auditing.

4. **SDVS Service Logic Execution**
   - The SDVS service (`app/services/sdvs_service.py`) is invoked.
   - The service performs structured data verification and/or transformation according to business rules or configuration.
   - This may include:
     - Validating required fields and data types
     - Checking business rule compliance (e.g., value ranges, formats)
     - Normalizing or restructuring data for downstream use
     - Interacting with other backend services or data sources if needed
   - The service assembles a response object containing verification results, structured data, and any relevant metadata.

5. **Response Logging**
   - The system logs the outcome of the SDVS operation, including the response or any errors encountered.

6. **Error Handling**
   - If an error occurs during processing (e.g., invalid input, backend failure), the service logs the error with full context and returns a standardized error response (with traceback in non-production environments).

7. **Response Delivery**
   - On success, a `200 OK` response is returned to the client, containing the verification results and structured data.
   - On error, an appropriate error response (`400`, `401`, `404`, or `500`) is returned with details for troubleshooting.

8. **Audit Trail**
   - All actions, including both successful and failed requests, are logged with user and transaction context, supporting compliance and operational monitoring.

---

## Error Handling
- All errors are returned in a consistent JSON format, with details for debugging (in non-production environments).
- Tracebacks are included in 500 errors for easier troubleshooting.
- All errors are logged with full context.

---

## Extensibility
- The SDVS service is designed to be modular and extensible:
  - New verification rules or structuring logic can be added in `app/services/sdvs_service.py`.
  - The API can be extended to support additional endpoints or request types as needed.
- For more details on extending SDVS, see the code in `app/services/sdvs_service.py`.

---

## Technical Implementation

### Core Functionality
The SDVS service implements several key operations:

1. **Schema Synchronization**
   - Fetches database schemas from source systems
   - Synchronizes schema metadata with knowledge graph services
   - Maintains table and column definitions with descriptions

2. **Domain Value Management**
   - Extracts domain values from database tables
   - Categorizes values by business type
   - Maintains domain value dictionaries for data validation

3. **Glossary Integration**
   - Adds new business terms to the glossary based on domain values
   - Updates existing glossary terms with new business types
   - Removes obsolete terms or business type associations
   - Maintains term case sensitivity through name updates

4. **Knowledge Graph Operations**
   - Updates table-column relationships in knowledge graph
   - Creates and maintains edges between domain values
   - Supports business metadata enrichment

### Key Methods

- `fetch_sql_data_domain()` - Retrieves domain data from SQL databases
- `fetch_sql_data()` - General SQL data retrieval with retry logic
- `fetch_existing_terms()` - Retrieves existing glossary terms in efficient chunks
- `post_terms()` - Adds new terms to the glossary
- `update_terms()` - Updates existing terms with new metadata
- `update_terms_name()` - Updates term names while preserving case sensitivity
- `delete_terms()` - Removes terms from the glossary
- `remove_duplicates_by_term()` - Deduplicates terms based on action type
- `update_table_column_schema()` - Synchronizes table/column schema with knowledge graph
- `update_domain_values_schema()` - Updates domain value relationships
- `get_schema()` - Retrieves available database schemas
- `sdvs_logic()` - Main orchestration method for the entire workflow

---

## Data Processing Workflow

The SDVS service follows a multi-stage workflow to synchronize metadata between database schemas, knowledge graphs, and glossaries:

### 1. Schema Discovery and Extraction
- Retrieves available database schemas from the knowledge graph service
- For each schema, processes table and column metadata
- Identifies domain types and their attributes through reference queries
- Extracts metadata including descriptions, column types, and relationships

### 2. Domain Value Processing
- Extracts domain values from database tables based on configured column types
- Maps domain values to business types based on attribute domain types configuration
- Categorizes values according to their action reference (Create, Update, Delete)
- Builds a comprehensive domain reference dictionary for further processing

### 3. Glossary Management
- Performs chunked retrieval of existing glossary terms to handle large datasets efficiently
- Compares database domain values with existing glossary terms
- Prepares batches of terms for addition, update, or deletion
- Processes terms in small batches (5 at a time) to prevent API overload
- Handles case sensitivity through specialized name update operations

### 4. Knowledge Graph Synchronization
- Converts extracted schema data into a structured JSON representation
- Updates table and column metadata in the knowledge graph
- Creates and maintains relationships between domain values
- Ensures referential integrity across the knowledge domain

### 5. Error Handling and Resilience
- Implements retry logic for database queries (up to 3 attempts)
- Provides detailed logging at each processing stage
- Captures and reports errors with full context
- Prevents partial updates by using atomic batch operations where possible

---

## Specific API Response

The API response from the SDVS service is more specific than the general example provided earlier. Based on the actual implementation, a successful response will have the following structure:

```json
{
  "post_terms_response": "success",
  "update_terms_response": "success",
  "update_terms_response_for_delete": "success",
  "delete_terms_response": "success"
}
```

This response indicates successful completion of all four major glossary operations performed during the synchronization process.

---

## Configuration and Dependencies

The SDVS service relies on several configuration parameters and external services:

### Environment Variables and Settings
- `KG_HOSTNAME` - Knowledge Graph service hostname (can be overridden via environment variable)
- `INGESTION_HOSTNAME` - Term/glossary ingestion service hostname
- `SQL_EXEC_HOSTNAME` - SQL execution service hostname

### External Service Dependencies
- **SQL Execution Service** - For querying database schemas and domain values
- **Knowledge Graph Service** - For updating schema metadata and domain value relationships
- **Term/Glossary Management Service** - For managing business terminology

### Key API Endpoints Used
- `/api/v1/tlm/terms_for_business_types` - Retrieves terms by business type
- `/api/v1/tlm/terms` - Retrieves or deletes glossary terms
- `/api/v1/tlm/insert_glossary_term` - Adds new terms to the glossary
- `/api/v1/tlm/term/update` - Updates existing terms
- `/api/v1/tlm/term_name/update` - Updates term names
- `/api/v1/db/schema` - Retrieves available database schemas
- `/api/v1/db/{schema}/update-tables-columns` - Updates table and column metadata
- `/api/v1/db/{schema}/update-domain-values` - Updates domain value relationships

### Processing Parameters
- `MAX_RETRIES` - Maximum number of retries for database queries (3)
- `RETRY_DELAY` - Initial delay in seconds before retrying (not used in current implementation)
- `batch_size` - Number of terms processed in each batch (5)

---
