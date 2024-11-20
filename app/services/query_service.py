import json
import time
import os
from fastapi import HTTPException
import httpx
from app.models.query import QueryPayload

# Fetch secrets during initialization (or pass them as arguments for modularity)
from app.utils.keyvault_init import azure_keyvault_connector
from app.utils.keyvault_secrets import EnvironmentVariables

secrets = azure_keyvault_connector.fetch_secrets([
    EnvironmentVariables.QA_BACKEND_HOSTNAME,
    EnvironmentVariables.SQL_EXEC_HOSTNAME,
    EnvironmentVariables.SUMMARY_SERVICE_HOSTNAME
])

# Extract secrets into variables
BACKEND_API_URL = secrets.get(EnvironmentVariables.QA_BACKEND_HOSTNAME) + '/api/v2/process_query'
SQL_EXEC_API_URL = secrets.get(EnvironmentVariables.SQL_EXEC_HOSTNAME) + '/api/v2/query'
SUMMARY_API_URL = secrets.get(EnvironmentVariables.SUMMARY_SERVICE_HOSTNAME) + '/api/v2/query'


async def timed_request(method, url, headers=None, payload=None):
    start_time = time.time()
    async with httpx.AsyncClient(verify=False) as client:
        response = await client.request(method, url, headers=headers, json=payload)
    elapsed_time = time.time() - start_time

    if response.status_code != 200:
        raise HTTPException(
            status_code=response.status_code,
            detail=f"Error calling {url}: {response.text}"
        )
    return response.json(), elapsed_time


async def execute_query_logic(payload: QueryPayload, user_email: str):
    # Call Backend API
    backend_headers = {"X-User-Email": user_email}
    print('the backend urls are', BACKEND_API_URL, SQL_EXEC_API_URL, SUMMARY_API_URL)
    print('the response and headers are', backend_headers, payload)
    backend_response, backend_time = await timed_request(
        "POST", BACKEND_API_URL, headers=backend_headers, payload=payload.dict()
    )

    sql_queries = backend_response.get('data').get("sql_queries", [])
    glossary = backend_response.get('data').get("glossary", [])
    terms = backend_response.get('data').get("terms", [])
    intent = backend_response.get('data').get("intent", "")

    sql_outputs = []
    sql_time_total = 0
    summary_time = 0
    summary_response = []

    if sql_queries:
        for query in sql_queries:
            for question, sql in query.items():
                sql_response, sql_time = await timed_request(
                    "POST", SQL_EXEC_API_URL, payload={"sql_query": sql}
                )
                sql_outputs.append({
                    "user_query": question,
                    "sql_query": sql,
                    "response": sql_response.get('data')[0][0]
                })
                sql_time_total += sql_time

        prompt = (
            f"You are an intelligent assistant capable of providing insightful and context-aware responses. "
            f"Below is the detailed information provided for generating the best possible answer. Use this information "
            f"to craft a well-organized, clear, and comprehensive response:\n\n"
            f"### User Query\n"
            f"{payload.query}\n\n"
            f"### Intent\n"
            f"{intent}\n\n"
            f"### Terms\n"
            f"{', '.join(terms)}\n\n"
            f"### Glossary\n"
            f"{json.dumps(glossary, indent=4)}\n\n"
            f"### SQL Outputs (if any)\n"
            f"{json.dumps(sql_outputs, indent=4) if sql_outputs else 'No SQL outputs available'}\n\n"
            f"### Instructions for the Response\n"
            f"1. Summarize key insights...\n\n"
        )

        llm_payload = {
            "prompt": prompt,
            "Deployment ID": "meta-llama-3-1-70b-instruct-3",
            "temperature": 0,
            "max_tokens": 3000,
            "top_p": 0.95,
            "frequency_penalty": 0,
            "presence_penalty": 0
        }

        summary_response, summary_time = await timed_request(
            "POST", SUMMARY_API_URL, payload=llm_payload
        )

    time_taken = {
        "backend_api_time": backend_time,
        "sql_exec_time": sql_time_total,
        "summary_api_time": summary_time
    }

    return {
        "backend_response": backend_response,
        "sql_outputs": sql_outputs,
        "summary_response": summary_response,
        "time_taken": time_taken
    }
