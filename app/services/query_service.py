import json
import time
import traceback
import aiohttp
import string
import ssl
import os
import asyncio
from fastapi import HTTPException
from app.models.query import QueryPayload
from app.utils.keyvault_secrets import get_settings
from app.utils.logger import get_logger, transaction_context
from app.services.query_llama import PepXLlama
from app.services.universal_data_analyzer import UniversalDataAnalyzer
from app.services import get_ssl_context
settings = get_settings()
# Extract secrets into variables
BACKEND_API_URL = settings.qa_backend_hostname + '/api/v2/process_query'
SQL_EXEC_API_URL = settings.sql_exec_hostname + '/api/v2/query'


analyzer = UniversalDataAnalyzer()
logger = get_logger()

async def process_sql_query(query_object):
    """Process individual SQL queries concurrently."""
    question = query_object.get("subquery")
    query_type = query_object.get("type")
    sql = query_object.get("sql")
    processed_output = {}
    sql_outputs = []
    calculation_queries = []

    if query_type == "sql" and sql:
        sql_response = await timed_request(
            "POST", SQL_EXEC_API_URL, payload={"sql_query": sql}
        )
        response_data = sql_response.get('data', [])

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
        calculation_queries.append(question)

    # Ensure consistent return of two elements
    return sql_outputs, calculation_queries

async def timed_request(method, url, headers=None, payload=None):
 
    ssl_context = get_ssl_context()

    async with aiohttp.ClientSession() as session:
        async with session.request(method, url, headers=headers, json=payload, ssl=ssl_context) as response:
            response_json = await response.json()
            logger.info(f"Response received from service: {url}")
            if response.status != 200:
                status_code = response_json['status_code'] if "status_code" in response_json.keys() else 500
                tb = ""
                message = ""
                if "detail" in response_json.keys() and isinstance(response_json['detail'], dict):
                    details = response_json.get("detail")
                    message = details.get('message', "")
                    tb = details.get('traceback', "")
                elif "message" in response_json.keys():
                    message = response_json.get("message", "")
                raise Exception(status_code, message, tb)
        return response_json

def format_large_number(num):
    if abs(num) >= 1_000_000_000:
        return f"{round(num / 1_000_000_000, 3):.2f}B"  # Round after dividing by a billion
    elif abs(num) >= 1_000_000:
        return f"{round(num / 1_000_000, 3):.2f}M"  # Round after dividing by a million
    elif abs(num) >= 1_000:
        return f"{round(num / 1_000, 3):.2f}K"  # Round after dividing by a thousand
    else:
        return f"{round(num, 3):.2f}"  # Round to 2 decimal points for smaller numbers

async def execute_query_logic(payload: QueryPayload, auth_token: str, user_email: str):
    transaction_context.set(payload.conversation_id)
    backend_headers = {"x-authorization-token": auth_token, "x-user-email": user_email}
    exec_time = {}
    try:
        backend_response, backend_time = await fetch_backend_response(payload, backend_headers)
        logger.debug(f"execute_query_logic - backend_response is: {backend_response}")
        
        sql_outputs, calculation_queries, sql_time_total = await process_sql_queries(backend_response)
        logger.debug(f"execute_query_logic - sql_outputs is: {sql_outputs}")
        
        # Process SQL outputs to scale large numbers directly
        if sql_outputs:
            for sql in sql_outputs:
                response = sql.get('response', {})
                if 'values' in response and isinstance(response['values'], list):
                    # Format large numbers in response values
                    response['values'] = [format_large_number(val) for val in response['values'] if val is not None and isinstance(val, (int, float))]
                
                # Check if response is a dictionary and format its values
                elif isinstance(response, dict):
                    sql['response'] = {
                        key: format_large_number(value) if isinstance(value, (int, float)) else value
                        for key, value in response.items()
                    }

        calculations_results, calculation_time = await process_calculations(auth_token, sql_outputs, calculation_queries)
        logger.debug(f"execute_query_logic - calculations_results is: {calculations_results}")
        
        summary_response, summary_time = await generate_summary_response(
            payload, auth_token, backend_response, sql_outputs, calculations_results
        )
        logger.debug(f"execute_query_logic - summary_response is: {summary_response}")
        
        exec_time = backend_response.get('data').get("exec_time", {})
        exec_time.update({
            "total_backend_time": backend_time,
            "sql_exec_time": sql_time_total,
            "calculation_time": calculation_time,
            "summary_api_time": summary_time,
        })
        return build_response(backend_response, sql_outputs, summary_response, exec_time, calculations_results)
    except Exception as e:
        logger.error(f"Error in executing query logic {str(e)}")
        raise handle_exception(e)

async def fetch_backend_response(payload: QueryPayload, backend_headers: dict):
    start_time = time.time()
    backend_response = await timed_request(
        "POST", BACKEND_API_URL, headers=backend_headers, payload=payload.dict()
    )
    backend_time = time.time() - start_time
    return backend_response.get('response'), backend_time

async def process_sql_queries(backend_response):
    sql_queries = backend_response.get('data', {}).get("sql_query", [])
    sql_outputs = []
    calculation_queries = []
    if not sql_queries:
        return sql_outputs, calculation_queries, 0

    start_time = time.time()
    results = await asyncio.gather(*[process_sql_query(query_object) for query_object in sql_queries.get('sql_responses', [])])
    for outputs, calculations in results:
        sql_outputs.extend(outputs)
        calculation_queries.extend(calculations)
    sql_time_total = time.time() - start_time
    return sql_outputs, calculation_queries, sql_time_total

async def process_calculations(auth_token: str, sql_outputs: list, calculation_queries: list):
    calculations_results = []
    if not calculation_queries:
        return calculations_results, 0

    start_time = time.time()
    data = {sql.get('user_query'): sql.get('response') for sql in sql_outputs}
    for query in calculation_queries:
        calculation_result = await analyzer.analyze_data(auth_token, data, query)
        calculations_results.append(calculation_result)
    calculation_time = time.time() - start_time
    return calculations_results, calculation_time

async def generate_summary_response(
    payload: QueryPayload, auth_token: str, backend_response: dict, sql_outputs: list, calculations_results: list
):
    if not sql_outputs:
        return {}, 0

    start_time = time.time()
    calculation_section = generate_calculation_section(calculations_results)
    response_prefix = generate_response_prefix(payload.query, backend_response.get('data').get("framed_question", ""))
    prompt = create_summary_prompt(payload, backend_response, sql_outputs, calculation_section, response_prefix)
    
    llama = PepXLlama(
        bearer_token=auth_token,
        model="llama-3.1-70b-instruct",
        max_token=500,
        temperature=0.7,
        top_n=1,
    )
    summary_response = await llama.invoke(prompt)
    summary_time = time.time() - start_time
    return summary_response, summary_time

def build_response(backend_response, sql_outputs, summary_response, exec_time, calculations_results):
    return {
        "backend_response": backend_response,
        "sql_outputs": sql_outputs,
        "summary_response": summary_response,
        "time_taken": exec_time,
        "calculations": calculations_results,
    }

def handle_exception(e):
    tb = traceback.format_exc()
    status_code, message = (500, str(e))
    if len(e.args) > 1:
        status_code = e.args[0]
        message = str(e.args[1])
        tb = e.args[2] if len(e.args) > 2 else tb
    return HTTPException(
        status_code=status_code,
        detail=(
            f"Code: {status_code}\n"
            f"Response: {json.dumps([])}\n"
            f"Message: {message}\n"
            f"Traceback: {tb}"
        )
    )

def generate_calculation_section(calculations_results):
    if not calculations_results:
        return ""
    return (
        "Additionally, use this calculation value provided based on the SQL outputs:\n"
        + "\n\n".join(
            format_large_number(item["mathematical_analysis"]["calculations"]["custom_expression"])
            for item in calculations_results
            if item and "mathematical_analysis" in item and "calculations" in item["mathematical_analysis"]
            and "custom_expression" in item["mathematical_analysis"]["calculations"]
        )
        + "\n\n"
    )

def generate_response_prefix(user_query, framed_query):
    if user_query.strip().lower().rstrip(string.punctuation) != framed_query.strip().lower().rstrip(string.punctuation):
        return (
            f"Explicitly mention the below statement in the response:\n"
            f"This response is based on the framed query: {framed_query}\n"
        )
    return ""

def create_summary_prompt(payload, backend_response, sql_outputs, calculation_section, response_prefix):
    terms_and_types = backend_response.get('data', {}).get("terms_and_types", [])
    glossary = backend_response.get('data', {}).get("glossary", [])
    intent = backend_response.get('data', {}).get("intent", "")
    return (
            f"You are an intelligent assistant capable of providing insightful and context-aware responses. "
            f"Below is the detailed information provided for generating the best possible answer. Use this information "
            f"to craft a well-organized, clear, and comprehensive response in Markdown format. Be specific and base your response strictly "
            f"on the provided details without introducing any additional information.\n\n"
            f"### User Query\n"
            f"{payload.query}\n\n"
            f"### Intent\n"
            f"{intent}\n\n"
            + (
                f"### Terms and Types\n"
                f"{json.dumps(terms_and_types, indent=4)}\n\n"
                if terms_and_types else ''
            )
            + (f"### Glossary\n{json.dumps(glossary, indent=4)}\n\n" if glossary else '')
            + "### SQL Outputs (if any)\n"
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
            f"2. Always place the **answer** at the very top of your response, followed by the subsequent sections.\n"
            f"   - All currencies should always be in US Dollars.\n"
            + f"{response_prefix if response_prefix else ''}"
            f"3. Use the following extracted **terms and types**, glossary, and assumptions (if any) to provide the response. If a term has multiple types, select the type explicitly mentioned in the User Query ({payload.query}).\n"
            f"   - If terms do not have corresponding data or full forms, do not abbreviate or shorten them.\n"
            f"   - Mention assumptions provided in the subquery, and ensure they are explained in detail.\n"
            f"4. Explicitly mention that the following extracted terms with their type and glossary (if provided) were used to provide the response without referencing the SQL outputs or mentioning SQL details explicitly.\n"
            f"   - Do not include multiple types for a term in the response. Always select a single type that aligns with the User Query.\n"
            f"5. Do not include any mention of unavailable, missing, or `None` data in your response.\n"
            f"6. Use only the provided terms, glossary, intent, and assumptions as the foundation of your response. Do not include any additional, unrelated information.\n"
            f"7. Use **tables** only if necessary to clearly present data. Tables should have headers and align data properly for easy readability.\n"
            f"8. Ensure your response is concise, clear, and strictly follows the provided details.\n"
            f"9. Avoid phrases like 'Based on the provided user query.' Instead, use conversational phrasing like 'To answer your query' or 'In regard to your question' or 'Based on the query you asked.'\n"
        )
