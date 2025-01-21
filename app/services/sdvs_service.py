from app.utils.logger import get_logger
from app.services.query_service import timed_request
from app.utils.keyvault_secrets import get_settings
settings = get_settings()

logger = get_logger()


SQL_EXEC_API_URL = settings.sql_exec_hostname + '/api/v2/query'

class SDVS:
    def __init__(self):
        """
        Initialize the SDVS
        """
    async def sdvs_logic(self,token, email):
        # print(token,email)

        sql="""select SK_DMN_ID, TABLE_NM, COLUMN_NM, COLUMN_TYPE, COLUMN_VALUE
                from uc_dev_cgf_mdip_01.sem_glbl_fincl_cpgpt.attributedomains;"""
        sql_response={}
        if sql:
            sql_response = await timed_request(
                "POST", SQL_EXEC_API_URL, payload={"sql_query": sql}
            )
        response_data = sql_response.get('data', [])

        refTable = [['country_dim', 'CNTRY_NAME', 'Country', 'CD'],
                    ['hfm_pl_glbl_fct', 'UNIT_TYPE', 'Unit Type', 'CD'],
                    ['hfm_pl_glbl_fct', 'BUSINESS_MODEL', 'Business Model', 'CD'],
                    ['market_dim', 'MU', 'MU', 'CD'],
                    ['market_dim', 'BU', 'BU', 'CD'],
                    ['market_dim', 'RGN', 'Region', 'CD'],
                    ['market_dim', 'CLSTR', 'Cluster', 'CD'],
                    ['market_dim', 'SECTOR', 'Sector', 'CD'],
                    ['period_dim', 'YEAR_SCENRO_VRSN', 'Year', 'CD'],
                    ['period_dim', 'PERIOD', 'Period', 'CD'],
                    ['plmetric_dim', 'METRIC_NM', 'metric', 'C'],
                    ['prodctgygrp_dim', 'PROD_CTGY', 'Product Category', 'CD'],
                    ['prodctgygrp_dim', 'PROD_CTGY_GRP_1', 'Prod Cat Group 1', 'CD'],
                    ['prodctgygrp_dim', 'PROD_CTGY_GRP_2', 'Prod Cat Group 2', 'CD'],
                    ['prodctgygrp_dim', 'PROD_CTGY_GRP_3', 'Prod Cat Group 3', 'CD'],
                    ['scenario_dim', 'SCENARIO_VERSION', 'Scenario Version', 'CD'],
                    ['scenarioref_dim', 'REPORT_TYPE', 'Reporting', 'CD'],
                    ['scenarioref_dim', 'UNIT', 'Unit', 'CD'],
                    ['scenarioref_dim', 'SCENARIO', 'Scenario', 'CD']]
        refDict={}
        for item in refTable:
            refDict[item[2]]=item[3]
      
        #for each type having C Operation -
        create_payload=[]
        for row in response_data:
            if refDict.get(row[3]) and refDict.get(row[3]) in ['C','CD']:
                create_payload.append({
                    "name":row[4],
                    "type":{
                        "name":row[3]
                    }
                })

            #add terms of that type from sql response to glossary
        #for each type having D Operation -
            #Delete terms of that type from glossary that are not in sql response


        return response_data
   