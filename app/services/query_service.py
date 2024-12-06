import json
import time
import traceback
import aiohttp
from fastapi import HTTPException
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
    async with aiohttp.ClientSession() as session:
        async with session.request(method, url, headers=headers, json=payload, ssl=False) as response:
            response_json = await response.json()
            logger.info(f"Response from {url}: {response}")
            if response.status != 200:
                status_code = response_json['status_code'] if "status_code" in response_json.keys() else 500
                tb = ""
                if "detail" in response_json.keys() and isinstance(response_json['detail'], dict):
                    details = response_json.get("detail")
                    message = details.get('message', "")
                    tb = details('traceback', "")
                elif "message" in response_json.keys():
                    message = response_json.get("message", "")
                raise Exception(status_code, message, tb)
        return response_json


async def execute_query_logic(payload: QueryPayload, auth_token: str, user_email: str):
    try:
        backend_headers = {"x-authorization-token": auth_token, "x-user-email": user_email}
        start_time = time.time()
        backend_response = await timed_request(
            "POST", BACKEND_API_URL, headers=backend_headers, payload=payload.dict()
        )
        backend_time = time.time() - start_time
        backend_response = backend_response.get('response')
        sql_queries = backend_response.get('data').get("sql_query", [])
        glossary = backend_response.get('data').get("glossary", [])
        terms = backend_response.get('data').get("terms", [])
        intent = backend_response.get('data').get("intent", "")

        sql_outputs = []
        sql_time_total = 0
        summary_time = 0
        summary_response = {}
        calculation_queries = []
        start_time = time.time()
        if sql_queries:
            for query_object in sql_queries.get('sql_responses'):
                question = query_object.get("subquery")
                query_type = query_object.get("type")
                sql = query_object.get("sql")

                if query_type == "sql" and sql:
                    sql_response = await timed_request(
                        "POST", SQL_EXEC_API_URL, payload={"sql_query": sql}
                    )

                    response_data = sql_response.get('data', [])
                    processed_output = {}

                    if response_data:
                        first_entry = response_data[0]

                        # Case: Each entry has a category and a value
                        if isinstance(first_entry, list) and len(first_entry) > 1 and isinstance(first_entry[0], str):
                            processed_output = {entry[0]: entry[1] for entry in response_data if len(entry) > 1}

                        # Case: Each entry is a single value
                        elif isinstance(first_entry, list) and len(first_entry) == 1:
                            processed_output = {"values": [entry[0] for entry in response_data]}

                        # Handle any unexpected structure
                        else:
                            processed_output = {"raw_data": response_data}

                    sql_outputs.append({
                        "user_query": question,
                        "sql_query": sql,
                        "response": processed_output,
                        "assumptions": query_object.get("assumptions")
                    })
                elif query_type == "calculation":
                    # Add the calculation query details for the LLM to handle
                    calculation_queries.append(question)
            sql_time_total = time.time() - start_time

            start_time = time.time()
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
                + (
                    '\n'.join(
                        f"Subquery: {item['user_query']}\n"
                        f"Assumptions: {item['assumptions']}\n"
                        f"Response: {item['response']}\n"
                        for item in sql_outputs
                    ) if sql_outputs else 'No SQL outputs available'
                )
                + "\n\n"
                + f"{calculation_section if calculation_section else ''}"
                f"### Additional Instructions\n"
                f"1. Generate your response strictly in **Markdown format**.\n"
                f"2. Use the following extracted terms, glossary, and assumptions (if any) to provide the response.\n"
                f"   - If terms do not have corresponding data or full forms, do not abbreviate or shorten them.\n"
                f"   - Mention assumptions provided in the sub_query, and ensure they are explained in detail.\n"
                f"3. Explicitly mention that the following extracted terms and glossary (if provided) were used to provide the response without referencing the SQL outputs or mentioning SQL details explicitly.\n"
                f"4. Do not include any mention of unavailable, missing, or `None` data in your response.\n"
                f"5. Use only the provided terms, glossary, intent, and assumptions as the foundation of your response. Do not include any additional, unrelated information.\n"
                f"6. Ensure that absolute numerical values are **correctly scaled and formatted** as follows:\n"
                f"   - For values greater than or equal to 1 billion, divide by 1,000,000,000 and round to two decimal places, appending 'B'.\n"
                f"   - For values between 1 million and 1 billion, divide by 1,000,000 and round to two decimal places, appending 'M'.\n"
                f"   - Ensure no incorrect scaling, such as $5.58B for $558 million (should be $558M).\n"
                f"   - For values between 1,000 and 1 million, divide by 1,000 and round to two decimal places, appending 'K'.\n"
                f"   - For numbers less than 1,000, retain the value as is without scaling.\n"
                f"7. Use **tables** only if necessary to clearly present data. Tables should have headers and align data properly for easy readability.\n"
                f"8. Ensure your response is concise, clear, and strictly follows the provided details.\n"
                f"9. Avoid phrases like 'Based on the provided user query.' Instead, use conversational phrasing like 'To answer your query' or 'In regard to your question' or 'Based on the query you asked.'\n"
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
            summary_response = await timed_request(
                "POST", SUMMARY_API_URL, payload=llm_payload
            )
            summary_time = time.time() - start_time

        exec_time = backend_response.get('data').get("exec_time", {})
        exec_time["total_backend_time"] = backend_time
        exec_time['sql_exec_time'] = sql_time_total
        exec_time['summary_api_time'] = summary_time
        return {
            "backend_response": backend_response,
            "sql_outputs": sql_outputs,
            "summary_response": summary_response,
            "time_taken": exec_time
        }
    except Exception as e:
        tb = traceback.format_exc()
        if len(e.args) > 1:
            status_code = e.args[0]
            message = str(e.args[1])
            tb = e.args[2]
        else:
            status_code=500
            message = str(e)
        raise HTTPException(
            status_code=status_code,
            detail={
                "code": status_code,
                "response": [],
                "message": message,
                "traceback": tb
            }
        )
