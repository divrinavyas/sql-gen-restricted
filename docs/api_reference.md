# API Reference Documentation

## Overview

This document provides a comprehensive reference for all public API endpoints exposed by the Cockpit GenAI Restricted Query Service. All endpoints require authentication via bearer token and user email headers.

---

## Authentication

- **Headers Required:**
  - `X-Authorization-Token`: Bearer token for authentication (can be empty string in test environments)
  - `X-User-Email`: User's email address (can be empty string)
- **All endpoints require these headers.**
- **Token Exchange:** The service performs automatic Okta-to-Microsoft token exchange for Databricks access

---

## Endpoints

### 1. Execute Query

- **POST** `/api/v2/execute_query`
- **Description:** Submit a natural language business query and receive structured results and summaries.
- **Request Body:**
  - `query` (str, required): User's business question
  - `chat_title` (str, required): Title for the chat session
  - `conversation_id` (str, required): Conversation identifier
  - `message_id` (str, required): Message identifier
  - `show_summary` (bool, optional, default: false): Whether to return a narrative summary
  - `is_test_suite` (bool, optional, default: false): For test automation
  - `schema_name` (str, optional, default: "sem_glbl_fincl_cpgpt_dev"): Target schema
- **Response:**
  - `backend_response`: Backend processing details (BackendResponse object)
    - `status` (str): Response status
    - `data` (BackendData): Contains message_id, question, framed_question, intent, glossary, answer, dashboards, sql_query, exec_time, etc.
  - `sql_outputs`: List of SQL query results grouped by sub-master **with comprehensive critical analysis**
    - Each group contains `group_label` (str) and `queries` array with SQLQueryResult objects
    - SQLQueryResult includes: user_query, sql_query, response, assumptions, status, error (if any), is_empty flag
    - **ENHANCED:** `critical_analysis` field in each query now contains:
      - `sql_generation_analysis`: Analysis of SQL query adherence to requirements
        - `adherence_score`: "PASS", "PARTIAL", "FAIL", "UNKNOWN", or "ERROR"
        - `analysis_details`: Detailed explanation of SQL quality assessment
        - `issues_found`: Array of specific issues identified
        - `recommendations`: Array of improvement suggestions
        - `scenario`: Business scenario context
        - `report_type`: Report type context
      - `sql_execution_analysis`: Analysis of SQL execution output errors
        - `has_errors`: Boolean indicating presence of errors
        - `error_types`: Array of error categories (EXECUTION_FAILURE, SYNTAX_ERROR, etc.)
        - `error_details`: Comprehensive explanation of issues identified
        - `impact_assessment`: How errors affect business results and reliability
        - `status`: Execution status
        - `is_empty`: Whether the result set is empty
  - `summary_response`: LLM-generated summary with intelligent scaling (SummaryResponse object)
    - `answer`: User-facing text with intelligently scaled numeric values (preserves years/quarters/months)
    - `calculations`, `chart_data`: Raw unscaled data for accuracy
    - `scaling_metadata`: Details about what scaling was applied
    - `raw_data`: Original unscaled content for follow-up processing
    - `critical_analysis`: **CONDITIONAL** Overall critical analysis summary text - **only included when issues are detected** in SQL generation (FAIL/PARTIAL/ERROR/UNKNOWN adherence) or SQL execution (has_errors=true)
  - `time_taken`: Timing metrics including total execution time, backend time, SQL execution time, LLM time, token exchange time, **and critical analysis time**
- **Authentication:** Required
- **Error Codes:** 400 (Bad Request), 404 (Not Found), 500 (Internal Error)
- **Special Features:**
  - Automatic warehouse state monitoring and startup via parallel execution
  - DataFrame to JSON conversion for tabular data
  - Parallel warehouse and query execution for performance
  - Follow-up query detection and context bundle processing
  - Token exchange (Okta-to-Microsoft) for Databricks access
  - Fallback responses for authentication failures
  - **Conditional Critical Analysis:** The `critical_analysis` field in `summary_response` is only included when issues are detected (SQL adherence failures, execution errors, or warnings). When all queries pass without issues, this field is omitted to keep the response payload clean.
  - **Persistent Critical Analysis:** The `critical_analysis` field in each query within `sql_outputs` is always present regardless of issues, providing detailed per-query analysis for debugging and monitoring.
- **Example Request:**

```json
{
  "query": "What is the growth of NR in Europe sector in Dec YTD 2024?",
  "chat_title": "Q4 Analysis",
  "conversation_id": "abc123",
  "message_id": "msg001",
  "show_summary": true,
  "schema_name": "sem_glbl_fincl_cpgpt_dev"
}
```

- **Example Response (Partial):**
```json
{
  "backend_response": {
    "status": "success",
    "data": {
      "message_id": "msg001",
      "question": "What is the growth of NR in Europe sector in Dec YTD 2024?",
      "framed_question": "Retrieve Net Revenue growth for Europe sector in December YTD 2024",
      "intent": "analytics",
      "scenario": "Financial Analysis",
      "answer": "Query processed successfully"
    }
  },
  "sql_outputs": [
    {
      "group_label": "1",
      "queries": [
        {
          "sql_query_label": "1.1",
          "user_query": "Retrieve Net Revenue for Europe sector in Dec YTD 2024",
          "sql_query": "SELECT SUM(AMT) as net_revenue FROM fact_table WHERE geography='Europe' AND period='Dec YTD 2024'",
          "status": "success",
          "response": {...},
          "is_empty": false,
          "critical_analysis": {
            "adherence_score": "PASS",
            "analysis_details": "Query effectively addresses the business requirements with appropriate filtering and aggregation for Net Revenue in Europe sector for Dec YTD 2024.",
            "issues_found": [],
            "recommendations": ["Consider adding an index on geography and period columns for better performance"],
            "scenario": "Financial Analysis",
            "report_type": "Analytics"
          }
        }
      ]
    }
  ],
  "summary_response": {
    "answer": "Net Revenue in Europe sector for Dec YTD 2024 shows...",
    "calculations": "Raw calculation data...",
    "assumptions": "Assumed Dec YTD 2024 period...",
    "critical_analysis": "=== CRITICAL ANALYSIS SUMMARY ===\n\nOverall Assessment: System has minor issues that should be addressed\n\nKey Metrics:\n• Critical Issues: 1\n• Warnings: 1\n• Queries Analyzed: 2\n• Outputs Analyzed: 2\n\nSQL Query Analysis:\n  1. Retrieve Net Revenue for Europe sector in Dec YTD 2024...\n     Status: PARTIAL\n     Details: Query mostly correct but missing optimal date filtering\n     Issues: Missing index optimization\n\nRecommendations:\n  1. Optimize 1 SQL queries with partial adherence\n  2. Consider adding date range indexes for better performance\n\nAnalysis completed in 2.34s using llama-3.3-70b-optimized"
  },
  "time_taken": {
    "total_backend_time": 1.23,
    "sql_exec_time": 0.45,
    "summary_api_time": 0.67,
    "Critical Analysis": 2.34,
    "token_exchange_time": 0.12
  }
}
```

---

### 2. Get Conversations

- **GET** `/api/v2/conversations`
- **Description:** Retrieve recent user conversations from MongoDB and Redis storage with date filtering.
- **Query Parameters:**
  - `n_conversations` (int, optional): Number of conversations to return (default: 30, minimum: 1)
  - `days_limit` (int, optional): Number of days back to fetch conversations from current date (default: 60, range: 1-365)
- **Response:**
  - `conversations`: List of conversation objects with conversationId, userId, chatTitle, dateCreated
- **Authentication:** Required
- **Notes:**
  - Conversations are filtered by `dateCreated >= (current_date - days_limit)` at the MongoDB query level for optimal performance
  - Results are sorted by pinned status first, then by date created (newest first)

---

### 3. Get Conversation Messages

- **GET** `/api/v2/conversations/{conversation_id}/messages`
- **Description:** Retrieve all messages for a specific conversation.
- **Path Parameters:**
  - `conversation_id` (str, required): Conversation identifier
- **Query Parameters:**
  - `n_messages` (int, optional): Number of recent messages to return (default: 30, minimum: 1)
- **Response:**
  - `userId`: User identifier
  - `conversationId`: Conversation identifier
  - `messages`: List of message objects with message_id, role, content, schema_name, sentAt
- **Authentication:** Required

---

### 4. User Security Profile

- **GET** `/api/v2/user-security-profile`
- **Description:** Retrieve user security profile information including hierarchical geography and category access.
- **Response:**
  - `geography`: Geographic access level (Global, MU, BU, OU/Country, Region)
  - `category`: Category access restrictions or null for unrestricted
  - `is_databricks_available`: Boolean indicating Databricks connectivity status
- **Authentication:** Required
- **Business Logic:** Hierarchical access processing (Global > MU > BU > OU/Country > Region)

---

### 5. SDVS Service

- **GET** `/api/v2/sdvs`
- **Description:** Trigger SDVS workflow to synchronize schema, domain values, and glossary terms between Databricks and Knowledge Graph.
- **Response:**
  - Status of SDVS operations (post_terms_response, update_terms_response, etc.)
  - Batch processing results (processes glossary terms in batches of 5)
- **Authentication:** Required
- **Technical Details:**

  - Performs token exchange (Okta-to-Microsoft) for Databricks access
  - Fetches domain values from `attributedomains` table
  - Synchronizes glossary terms with Knowledge Graph API
  - Handles deduplication and batch processing for API protection

- **GET** `/api/v2/sdvs/validate`
- **Description:** Validate SDVS configuration and connectivity between Databricks and Knowledge Graph.
- **Response:**
  - Validation status for domain values and schema metadata synchronization
  - Connectivity test results for both Databricks and Knowledge Graph endpoints
- **Authentication:** Required
- **Technical Details:**
  - Validates bi-directional sync capabilities
  - Tests SQL execution permissions on security schemas
  - Verifies Knowledge Graph API accessibility

---

### 6. Health Check

- **GET** `/alive_check`
- **Description:** Health check endpoint to verify service availability.
- **Response:**
  - Simple status message confirming service is running
- **Authentication:** Not required

---

## Error Handling

- All endpoints return structured error responses with `error`, `message`, and (for 500) `traceback` fields.
- Common error codes: 400 (validation), 401 (auth), 404 (not found), 500 (internal error)
- **500 Internal Server Error** responses include detailed traceback information for debugging
- **Token Exchange Failures** return fallback responses with authentication_error intent
- **Warehouse Unavailability** is handled gracefully with automated startup attempts
- **SQL Execution Errors** are captured in individual query results with status and error fields

---

## Example Error Response

```json
{
  "error": "Invalid request",
  "message": "Missing required field: query"
}
```

---

## Runnable Scripts

### llama_run.py

- **Location:** `runnables/llama_run.py`
- **Description:** Command-line script to execute a prompt against the Llama model (PepXLlama) using project configuration.
- **Usage:**
  - Run from terminal: `python runnables/llama_run.py "Your prompt here"`
  - Or run and enter a prompt interactively if no argument is provided.
- **Authentication:**
  - Uses bearer token from environment variable `LLAMA_BEARER_TOKEN` (defaults to `test-token` for local testing).
- **Logging:**
  - Uses Loguru logger for structured logging.
- **Output:**
  - Prints the LLM response to the console. The response structure matches the `SummaryResponse` schema documented in `docs/schemas.md`.
- **Error Handling:**
  - Errors are logged and printed in a user-friendly format.

---

_Last updated: July 17, 2025_
