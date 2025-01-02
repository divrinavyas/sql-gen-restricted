import json
import time
import traceback
import aiohttp
import string
import asyncio
from fastapi import HTTPException
from app.models.query import QueryPayload
from app.utils.keyvault_secrets import get_settings
from app.utils.logger import get_logger
from app.services.query_llama import PepXLlama
from app.services.universal_data_analyzer import UniversalDataAnalyzer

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
    async with aiohttp.ClientSession() as session:
        async with session.request(method, url, headers=headers, json=payload, ssl=False) as response:
            response_json = await response.json()
            logger.info(f"Response received from service: {url}")
            if response.status != 200:
                status_code = response_json['status_code'] if "status_code" in response_json.keys() else 500
                tb = ""
                if "detail" in response_json.keys() and isinstance(response_json['detail'], dict):
                    details = response_json.get("detail")
                    message = details.get('message', "")
                    tb = details.get('traceback', "")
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
        terms_and_types = backend_response.get('data').get("terms_and_types", [])
        intent = backend_response.get('data').get("intent", "")
        framed_query = backend_response.get('data').get("framed_question", "")

        sql_outputs = []
        sql_time_total = 0
        summary_time = 0
        calculation_time = 0
        summary_response = {}
        calculation_queries = []
        calculations_results=[]
        start_time = time.time()
        if sql_queries:
            results = await asyncio.gather(*[process_sql_query(query_object) for query_object in sql_queries.get('sql_responses', [])])
            for outputs, calculations in results:
                sql_outputs.extend(outputs)
                calculation_queries.extend(calculations)
            sql_time_total = time.time() - start_time
            start_time = time.time()
            # Create prompt for the LLM

            data={}
            for sql in sql_outputs:
                data[sql.get('user_query')]=sql.get('response')
            if any(item.get('values') for item in data.values() if isinstance(item, dict)):
                for query in calculation_queries:
                    calculation_result = await analyzer.analyze_data(auth_token, data, query)
                    calculations_results.append(calculation_result)
            print('calculations_results',calculations_results)
            calculation_time = time.time() - start_time

            start_time = time.time()

            calculation_section =  (
                f"Additionally, following calculation is based on the SQL outputs:\n"
                f"{', '.join(calculation_result)}\n\n" if calculations_results else ""
            ) if calculation_queries else ""

            response_prefix = ""
            if payload.query.strip().lower().rstrip(string.punctuation) != framed_query.strip().lower().rstrip(string.punctuation):
                print('inside of differ user queries')
                response_prefix = (
                    f"Explicitly mention the below statment in the response:\n"
                    f"This response is based on the framed query:{framed_query}\n"
                    )
            prompt = (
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
                f"7. **Scale large absolute numbers accurately without errors**:\n"
                f"   - **≥ 1 billion**: Divide by **1,000,000,000**, round to **two decimal places**, and append **'B'**.\n"
                f"     - Example: $1,234,567,890 → $1.23B\n"
                f"   - **1 million ≤ value < 1 billion**: Divide by **1,000,000**, round to **two decimal places**, and append **'M'**.\n"
                f"     - Example: $456,789,123 → $456.79M\n"
                f"   - **1,000 ≤ value < 1 million**: Divide by **1,000**, round to **two decimal places**, and append **'K'**.\n"
                f"     - Example: $123,456 → $123.46K\n"
                f"   - **< 1,000**: Retain the value as is without scaling.\n"
                f"     - Example: $789 → $789\n"
                f"   - **Validation Step**: Double-check scaled values:\n"
                f"     - Confirm the range matches expectations after scaling:\n"
                f"       - $65,795,610 → $65.80M (not $65.80B).\n"
                f"       - $558,000,000 → $558.00M (not $5.58B).\n"
                f"     - Verify significant figures and decimal placement to ensure correct results:\n"
                f"       - Example: $91,618,135.60800464 → $91.62M.\n"
                f"       - Example: $149,994,553.38166454 → $149.99M.\n"
                f"   - Emphasize correctness over speed in calculations; accuracy is critical.\n"
                f"8. Use **tables** only if necessary to clearly present data. Tables should have headers and align data properly for easy readability.\n"
                f"9. Ensure your response is concise, clear, and strictly follows the provided details.\n"
                f"10. Avoid phrases like 'Based on the provided user query.' Instead, use conversational phrasing like 'To answer your query' or 'In regard to your question' or 'Based on the query you asked.'\n"
            )

            llama = PepXLlama(
                bearer_token=auth_token,
                model="llama-3.1-70b-instruct",
                max_token=500,
                temperature=0.7,
                top_n=1,
            )
            summary_response = await llama.invoke(prompt)   
            summary_time = time.time() - start_time

        exec_time = backend_response.get('data').get("exec_time", {})
        exec_time["total_backend_time"] = backend_time
        exec_time['sql_exec_time'] = sql_time_total
        exec_time['calculation_time'] = calculation_time
        exec_time['summary_api_time'] = summary_time
        return {
            "backend_response": backend_response,
            "sql_outputs": sql_outputs,
            "summary_response": summary_response,
            "time_taken": exec_time,
            "calculations":calculations_results 
        }
    except Exception as e:
        tb = traceback.format_exc()
        if len(e.args) > 1:
            status_code = e.args[0]
            message = str(e.args[1])
            tb = e.args[2] if len(e.args) > 2 else ""
        else:
            status_code=500
            message = str(e)
        raise HTTPException(
            status_code=status_code,
            detail=(
                f"Code: {status_code}\n"
                f"Response: {json.dumps([])}\n"  
                f"Message: {message}\n"
                f"Traceback: {tb}"
            )
        )
