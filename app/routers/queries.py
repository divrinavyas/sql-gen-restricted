from fastapi import APIRouter, Depends, Query, Path, Body, HTTPException, Header
from app.models.query import QueryPayload, GatewayResponse, NotFoundResponse, ErrorResponse, SQLQueryRequest, SummaryRequest
from app.utils.logger import get_logger
import os
import time
import httpx
import json
# from app.utils.keyvault_init import azure_keyvault_connector
# from app.utils.keyvault_secrets import EnvironmentVariables

logger = get_logger()

# secret = azure_keyvault_connector.fetch_secrets([EnvironmentVariables.OKTA_APP_TOKEN, EnvironmentVariables.GATEWAY_SERVICE_URL])
# OKTA_APP_TOKEN = secret['OKTA_APP_TOKEN'] if secret['OKTA_APP_TOKEN'] else os.getenv('OKTA_APP_TOKEN')
# GATEWAY_SERVICE_URL = secret['GATEWAY_SERVICE_URL'] if secret['GATEWAY_SERVICE_URL'] else os.getenv('GATEWAY_SERVICE_URL')

router = APIRouter(
    tags=["Query"]
)

BACKEND_API_URL = os.getenv('BACKEND_API_URL')
SQL_EXEC_API_URL = os.getenv('SQL_EXEC_API_URL')
SUMMARY_API_URL = os.getenv('SUMMARY_API_URL')

j = json
async def timed_request(method, url, headers=None, json=None):
    print('the inputs are ',method, url, j.dumps(json))
    start_time = time.time()
    async with httpx.AsyncClient(verify=False) as client:
        response = await client.request(method, url, headers=headers, json=json)
    # res = response.json()
    # print('the response we got is', res)
    elapsed_time = time.time() - start_time
    if response.status_code != 200:
        print('the response is ', response)
        raise HTTPException(
            status_code=response.status_code,
            detail=f"Error calling {url}: {response.text}"
        )
    return response.json(), elapsed_time

@router.post("/process_query", response_model=GatewayResponse, responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}})
async def process_query(payload: QueryPayload, x_user_email: str = Header(...)):
    try:
        # Call Backend API
        backend_headers = {"X-User-Email": x_user_email}
        print('the input and hearder for process query is', payload, backend_headers)
        backend_response, backend_time = await timed_request(
            "POST", BACKEND_API_URL, headers=backend_headers, json=payload.dict()
        )
        
        sql_queries = backend_response.get("sql_queries", [])
        glossary = backend_response.get("glossary", [])
        terms = backend_response.get("terms", [])
        intent = backend_response.get("intent", "")
        user_query = backend_response.get("query", "")

        # Step 2: Execute SQL queries and collect outputs
        sql_outputs = []
        sql_time_total = 0


        if sql_queries:
            for query in sql_queries:
                print('the sql query in query is ', query)
                for question, sql in query.items():
                    print('the question and sql is ', sql)
                    sql_response, sql_time = await timed_request(
                        "POST", SQL_EXEC_API_URL, json={"sql_query": sql}
                    )
                    sql_outputs.append({"user_query":question, "sql_query": sql, "response": sql_response.get('data')[0][0]})
                    sql_time_total += sql_time
        print('the sql output is ', sql_outputs)
        prompt = (
            f"You are an intelligent assistant capable of providing insightful and context-aware responses. "
            f"Below is the detailed information provided for generating the best possible answer. Use this information "
            f"to craft a well-organized, clear, and comprehensive response:\n\n"
            f"### User Query\n"
            f"{user_query}\n\n"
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
            "POST", SUMMARY_API_URL, json=llm_payload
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
    

# @router.post("/sql_query",  responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}})
# async def process_query(query: SQLQueryRequest):
#     try:
#         print('the input payload is', query)
#         # Execute SQL queries and collect outputs
#         sql_outputs = []
#         sql_time_total = 0
#         user_query = "What is the COGS for PBNA in P5"
#         intent = "GetSalesPerformance"
#         terms = ["sales", "performance", "2024"]
#         glossary =  [  
#             {  
#                 "sales": {  
#                 "synonyms": ["revenue", "income", "turnover"],  
#                 "description": "Refers to the total amount of money generated from selling goods or services."  
#                 }  
#             },  
#             {  
#                 "metric": 
#                 {  
#                     "synonyms": ["measure", "indicator", "gauge"],  
#                     "description": "A standard of measurement used to evaluate the performance or success of a business or activity."  
#                 }  
#             },  
#             {  
#                 "KPI": {  
#                 "synonyms": ["key performance indicator"],  
#                 "description": "A measurable value that demonstrates how effectively a company is achieving key business objectives."  
#                 }  
#             },  
#             {  
#                 "performance": 
#                 {  
#                     "synonyms": ["output", "results", "effectiveness"],  
#                     "description": "Refers to how well a business or system is performing relative to expectations or benchmarks."  
#                 }  
#             }  
#         ]
        
#         #  As of now hardcoded the response we will be getting from the cgf-backend api as the api is not ready
#         sql_queries = [{"What is the COGS for PBNA in P5": "SELECT SUM(INT(fct.AMT)) AS COGSAmt FROM uc_dev_cgf_mdip_01.sem_glbl_fincl.hfm_pl_glbl_fct fct INNER JOIN uc_dev_cgf_mdip_01.sem_glbl_fincl.plmetric_dim a ON a.SK_ACC_ID = fct.SK_ACC_ID INNER JOIN uc_dev_cgf_mdip_01.sem_glbl_fincl.period_dim p ON p.SK_PERIOD_ID = fct.SK_PERIOD_ID INNER JOIN uc_dev_cgf_mdip_01.sem_glbl_fincl.scenario_dim s ON s.SK_SCENARIO_ID = fct.SK_SCENARIO_ID INNER JOIN uc_dev_cgf_mdip_01.sem_glbl_fincl.market_dim m ON m.SK_MRKT_ID = fct.SK_MRKT_ID INNER JOIN uc_dev_cgf_mdip_01.sem_glbl_fincl.entity_dim e ON e.SK_ENTITY_ID = fct.SK_ENTITY_ID WHERE fct.UNIT = 'CC' AND e.Pre_alloc_ind = 1 AND a.METRIC_NM = 'COGS' AND p.PERIOD = 'P5' AND p.YEAR_SCENRO_VRSN = '2024' AND s.SCENARIO_VERSION = 'Actual' AND m.SECTOR = 'PBNA';"}]
#         print('the sql query is ', sql_queries)
#         for query in sql_queries:
#             print('the sql query in query is ', query)
#             for question, sql in query.items():
#                 print('the question and sql is ', sql)
#                 sql_response, sql_time = await timed_request(
#                     "POST", SQL_EXEC_API_URL, json={"sql_query": sql}
#                 )
#                 sql_outputs.append({"user_query":question,"sql_query": sql, "response": sql_response.get('data')[0][0]})
#                 sql_time_total += sql_time
#         print('the sql output is ', sql_outputs)

#         # Collect time taken for each API
#         time_taken = {
#             "sql_exec_time": sql_time_total,
#         }

#         # Final response
#         response = {
#             "sql_outputs": sql_outputs,
#             "time_taken": time_taken
#         }

#         return response

#     except Exception as e:
#         raise HTTPException(status_code=500, detail=str(e))
    

# @router.post("/summary_query",  responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}})
# async def process_query(query:SummaryRequest):
    try:

        llm_payload = query.dict()
        # Step 4: Call Summary API
        summary_response, summary_time = await timed_request(
            "POST", SUMMARY_API_URL, json=llm_payload
        )

        # Collect time taken for each API
        time_taken = {
            "summary_api_time": summary_time
        }

        # Final response
        response = {
            "summary_response": summary_response,
            "time_taken": time_taken
        }

        return response

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))