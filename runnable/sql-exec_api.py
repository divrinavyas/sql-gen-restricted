from fastapi import APIRouter, HTTPException
from app.models.query import NotFoundResponse, ErrorResponse, SQLQueryRequest
from app.utils.keyvault_init import azure_keyvault_connector
from app.utils.keyvault_secrets import EnvironmentVariables
from app.utils.logger import get_logger
import os
from app.routers.queries import timed_request


logger = get_logger()

router = APIRouter(
    tags=["Query"]
)

# Fetch API URLs from Key Vault
secrets = azure_keyvault_connector.fetch_secrets([EnvironmentVariables.SQL_EXEC_HOSTNAME])

# Extract secrets into variables
SQL_EXEC_API_URL = secrets.get(EnvironmentVariables.SQL_EXEC_HOSTNAME) if secrets.get(EnvironmentVariables.SQL_EXEC_HOSTNAME) else os.getenv('SQL_EXEC_API_URL')

@router.post("/sql_query",  responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}})
async def process_query(query: SQLQueryRequest):
    try:
        print('the input payload is', query)
        # Execute SQL queries and collect outputs
        sql_outputs = []
        sql_time_total = 0
        #  As of now hardcoded the response we will be getting from the cgf-backend api as the api is not ready
        sql_queries = [{"What is the COGS for PBNA in P5": "SELECT SUM(INT(fct.AMT)) AS COGSAmt FROM uc_dev_cgf_mdip_01.sem_glbl_fincl.hfm_pl_glbl_fct fct INNER JOIN uc_dev_cgf_mdip_01.sem_glbl_fincl.plmetric_dim a ON a.SK_ACC_ID = fct.SK_ACC_ID INNER JOIN uc_dev_cgf_mdip_01.sem_glbl_fincl.period_dim p ON p.SK_PERIOD_ID = fct.SK_PERIOD_ID INNER JOIN uc_dev_cgf_mdip_01.sem_glbl_fincl.scenario_dim s ON s.SK_SCENARIO_ID = fct.SK_SCENARIO_ID INNER JOIN uc_dev_cgf_mdip_01.sem_glbl_fincl.market_dim m ON m.SK_MRKT_ID = fct.SK_MRKT_ID INNER JOIN uc_dev_cgf_mdip_01.sem_glbl_fincl.entity_dim e ON e.SK_ENTITY_ID = fct.SK_ENTITY_ID WHERE fct.UNIT = 'CC' AND e.Pre_alloc_ind = 1 AND a.METRIC_NM = 'COGS' AND p.PERIOD = 'P5' AND p.YEAR_SCENRO_VRSN = '2024' AND s.SCENARIO_VERSION = 'Actual' AND m.SECTOR = 'PBNA';"}]
        print('the sql query is ', sql_queries)
        for query in sql_queries:
            print('the sql query in query is ', query)
            for question, sql in query.items():
                print('the question and sql is ', sql)
                sql_response, sql_time = await timed_request(
                    "POST", SQL_EXEC_API_URL, payload={"sql_query": sql}
                )
                sql_outputs.append({"user_query":question,"sql_query": sql, "response": sql_response.get('data')[0][0]})
                sql_time_total += sql_time
        print('the sql output is ', sql_outputs)

        # Collect time taken for each API
        time_taken = {
            "sql_exec_time": sql_time_total,
        }

        # Final response
        response = {
            "sql_outputs": sql_outputs,
            "time_taken": time_taken
        }

        return response

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    