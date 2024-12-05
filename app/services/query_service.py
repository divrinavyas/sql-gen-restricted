import json
import time

import aiohttp
from fastapi import HTTPException
from aiohttp import ClientResponseError
from app.models.query import QueryPayload
from app.utils.keyvault_init import azure_keyvault_connector
from app.utils.keyvault_secrets import EnvironmentVariables
from app.utils.logger import get_logger

secrets = azure_keyvault_connector.fetch_secrets([
    EnvironmentVariables.QA_BACKEND_HOSTNAME,
    EnvironmentVariables.SQL_EXEC_HOSTNAME,
    EnvironmentVariables.SUMMARY_SERVICE_HOSTNAME
])

# Extract secrets into variables
BACKEND_API_URL = secrets.get(EnvironmentVariables.QA_BACKEND_HOSTNAME) + '/api/v2/process_query'
SQL_EXEC_API_URL = secrets.get(EnvironmentVariables.SQL_EXEC_HOSTNAME) + '/api/v2/query'
SUMMARY_API_URL = secrets.get(EnvironmentVariables.SUMMARY_SERVICE_HOSTNAME) + '/api/v2/query'

logger = get_logger()


async def timed_request(method, url, headers=None, payload=None):
    start_time = time.time()
    async with aiohttp.ClientSession() as session:
        try:
            async with session.request(method, url, headers=headers, json=payload, ssl=False) as response:
                elapsed_time = time.time() - start_time
                response_json = await response.json()
                if response.status != 200:
                    raise HTTPException(
                        status_code=response.status,
                        detail=f"Reason: {response_json.get('detail', {}).get('message', 'Something wrong')}, url: {url}"
                    )
            return response_json, elapsed_time
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Error: Reason {str(e)}"
            )


async def execute_query_logic(payload: QueryPayload, auth_token: str, user_email: str):
    backend_headers = {"x-authorization-token": auth_token, "x-user-email": user_email}
    backend_response, backend_time = await timed_request(
        "POST", BACKEND_API_URL, headers=backend_headers, payload=payload.dict()
    )
    sql_queries = backend_response.get('response').get('data').get("sql_query", [])
    glossary = backend_response.get('response').get('data').get("glossary", [])
    terms = backend_response.get('response').get('data').get("terms", [])
    intent = backend_response.get('response').get('data').get("intent", "")

    sql_outputs = []
    sql_time_total = 0
    summary_time = 0
    summary_response = {}
    calculation_queries = []
    if sql_queries:
        for query_object in sql_queries.get('sql_responses'):
            question = query_object.get("subquery")
            query_type = query_object.get("type")
            sql = query_object.get("sql")

            if query_type == "sql" and sql:
                sql_response, sql_time = await timed_request(
                    "POST", SQL_EXEC_API_URL, payload={"sql_query": sql}
                )
                sql_outputs.append({
                    "user_query": question,
                    "sql_query": sql,
                    "response": sql_response.get('data', [[None]])[0][0]
                })
                sql_time_total += sql_time
                
            elif query_type == "calculation":
                # Add the calculation query details for the LLM to handle
                calculation_queries.append(question)

        # Create prompt for the LLM
        calculation_section =  (
            f"Additionally, perform the following calculation based on the SQL outputs:\n"
            f"{', '.join(calculation_queries)}\n\n" if calculation_queries else ""
        ) if calculation_queries else ""

        prompt = (
            f"You are an intelligent assistant capable of providing insightful and context-aware responses. "
            f"Below is the detailed information provided for generating the best possible answer. Use this information "
            f"to craft a well-organized, clear, and comprehensive response in Markdown format. Be specific and base your response strictly "
            f"on the provided details without introducing any additional information.\n\n"
            f"### User Query\n"
            f"{payload.query}\n\n"
            f"### Intent\n"
            f"{intent}\n\n"
            + (f"### Terms\n{', '.join(terms)}\n\n" if terms else '')
            + (f"### Glossary\n{json.dumps(glossary, indent=4)}\n\n" if glossary else '')
            + f"### SQL Outputs (if any)\n"
            f"{json.dumps(sql_outputs, indent=4) if sql_outputs else 'No SQL outputs available'}\n\n"
            f"{calculation_section if calculation_section else ''}"
            f"### Additional Instructions\n"
            f"1. Generate your response strictly in **Markdown format**.\n"
            f"2. Explicitly mention that the following extracted terms and glossary (if provided) were used to provide the response and don't mention about the SQL outputs (if provided).\n"
            f"3. Use only the provided terms, glossary, and intent as the foundation of your response. Do not include any additional, unrelated information.\n"
            f"4. When presenting large numerical values, round them off to two decimal places and scale them appropriately. For example, display $352.81m instead of $352812894.1822.\n"
            f"5. Use **tables** only if necessary to clearly present data. Tables should have headers and align data properly for easy readability.\n"
            f"6. Ensure your response is concise, clear, and strictly follows the provided details.\n"
            f"7. Avoid phrases like 'Based on the provided user query.' Instead, use conversational phrasing like 'To answer your query' or 'In regard to your question' or 'Based on the query you asked.'\n"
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

        logger.info(f"Summary response in {summary_time}s: . Response {summary_response}")
        summary_response, summary_time = await timed_request(
            "POST", SUMMARY_API_URL, payload=llm_payload
        )

    exec_time = backend_response.get('response').get('data').get("exec_time", {})
    exec_time['sql_exec_time'] = sql_time_total
    exec_time['summary_api_time'] = summary_time

    return {
        "backend_response": backend_response.get('response'),
        "sql_outputs": sql_outputs,
        "summary_response": summary_response,
        "time_taken": exec_time
    }
