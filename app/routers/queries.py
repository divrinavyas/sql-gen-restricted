from fastapi import APIRouter, HTTPException, Header
from app.models.query import QueryPayload, NotFoundResponse, ErrorResponse
from app.utils.keyvault_init import azure_keyvault_connector
from app.utils.keyvault_secrets import EnvironmentVariables
from app.utils.logger import get_logger
import os
import time
import httpx
import json


logger = get_logger()

router = APIRouter(
    tags=["Query"]
)

# Fetch API URLs from Key Vault
secrets = azure_keyvault_connector.fetch_secrets([EnvironmentVariables.QA_BACKEND_HOSTNAME, 
                                                  EnvironmentVariables.SQL_EXEC_HOSTNAME,
                                                  EnvironmentVariables.SUMMARY_SERVICE_HOSTNAME])

# Extract secrets into variables
BACKEND_API_URL = secrets.get(EnvironmentVariables.QA_BACKEND_HOSTNAME) + '/api/v2/process_query' if secrets.get(EnvironmentVariables.QA_BACKEND_HOSTNAME) else os.getenv('BACKEND_API_URL')
SQL_EXEC_API_URL = secrets.get(EnvironmentVariables.SQL_EXEC_HOSTNAME) + '/api/v2/query' if secrets.get(EnvironmentVariables.SQL_EXEC_HOSTNAME) else os.getenv('SQL_EXEC_API_URL')
SUMMARY_API_URL = secrets.get(EnvironmentVariables.SUMMARY_SERVICE_HOSTNAME) + '/api/v2/query' if secrets.get(EnvironmentVariables.SUMMARY_SERVICE_HOSTNAME) else os.getenv('SUMMARY_API_URL')

async def timed_request(method, url, headers=None, payload=None):
    print('the inputs are ',method, url,headers, json.dumps(payload))
    start_time = time.time()
    async with httpx.AsyncClient(verify=False) as client:
        response = await client.request(method, url, headers=headers, json=payload)
    # res = response.json()
    # print('the response we got is', res)
    elapsed_time = time.time() - start_time
    if response.status_code != 200:
        raise HTTPException(
            status_code=response.status_code,
            detail=f"Error calling {url}: {response.text}"
        )
    return response.json(), elapsed_time

@router.post("/process_query", responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}})
async def process_query(payload: QueryPayload, x_user_email: str = Header(...)):
    try:
        # Call Backend API
        backend_headers = {"X-User-Email": x_user_email}
        backend_response, backend_time = await timed_request(
            "POST", BACKEND_API_URL, headers=backend_headers, payload=payload.dict()
        )
        
        sql_queries = backend_response.get("sql_queries", [])
        glossary = backend_response.get('data').get("glossary", [])
        terms = backend_response.get('data').get("terms", [])
        intent = backend_response.get('data').get("intent", "")

        # Execute SQL queries and collect outputs
        sql_outputs = []
        sql_time_total = 0
        summary_time = 0
        summary_response = []

        if sql_queries:
            for query in sql_queries:
                print('the sql query in query is ', query)
                for question, sql in query.items():
                    print('the question and sql is ', sql)
                    sql_response, sql_time = await timed_request(
                        "POST", SQL_EXEC_API_URL, payload={"sql_query": sql}
                    )
                    sql_outputs.append({"user_query":question, "sql_query": sql, "response": sql_response.get('data')[0][0]})
                    sql_time_total += sql_time
            print('the sql output is ', sql_outputs)

            # Create a prompt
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
                f"{json.dumps(glossary, indent=4)}\n\n"  # Ensures JSON-compatible formatting with proper indentation
                f"### SQL Outputs (if any)\n"
                f"{json.dumps(sql_outputs, indent=4) if sql_outputs else 'No SQL outputs available'}\n\n"
                f"### Instructions for the Response\n"
                f"1. Summarize key insights: Start by addressing the user query directly. Provide insights derived from the SQL outputs, if available.\n"
                f"2. Explain the intent: Link the user's intent to the context of the question.\n"
                f"3. Define key terms: Use the glossary to explain relevant terms.\n"
                f"4. Provide contextual analysis: Offer a broader perspective or trends related to the query.\n"
                f"5. Use clear and friendly language: Ensure the response is easy to understand, avoiding overly technical jargon unless necessary.\n\n"
                f"Generate a helpful and detailed response based on the above information."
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

            # Step 4: Call Summary API
            summary_response, summary_time = await timed_request(
                "POST", SUMMARY_API_URL, payload=llm_payload
            )

        # Collect time taken for each API
        time_taken = {
            "backend_api_time": backend_time,
            "sql_exec_time": sql_time_total,
            "summary_api_time": summary_time
        }

        # Final response
        response = {
            "backend_response": backend_response,
            "sql_outputs": sql_outputs,
            "summary_response": summary_response,
            "time_taken": time_taken
        }

        return response

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    