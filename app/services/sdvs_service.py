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
        # refDomainTypes=[]
        # for item in refTable:
        #     refDomainTypes.append(item[2])

        refDict={}
        for item in refTable:
            refDict[item[1]]=item[3]
        
        

        domainValuesList=[]
        for row in response_data:
            if refDict.get(row[2]) and refDict.get(row[2]) in ['C','CD']:
                domainValuesList.append(str(row[4]))

        # print(domainValuesList)
         
        INGESTION_HOSTNAME="http://localhost:6163"
        # INGESTION_HOSTNAME = settings.ingestion_hostname 
        GET_TERMS_API_URL = INGESTION_HOSTNAME + '/api/v1/terms'
        terms_response = await timed_request(
                "POST", GET_TERMS_API_URL, headers={"x-user-email":"nikhil.singh1.contractor@pepsico.com"},payload={"search": domainValuesList,"source_glossary_panel": False}
            )
        existing_terms_dict={}
        for item in terms_response:
            existing_terms_dict[item.get('term')]=item
        
        refTypeDict={}
        for item in refTable:
            refTypeDict[item[1]]=item[2]
        

        update_payload=[]
        update_payload_dict={}
        add_payload=[]
        add_payload_dict={}

        for row in response_data:
            if refDict.get(row[2]) and refDict.get(row[2]) in ['C','CD']:
                if existing_terms_dict.get(row[4]):
                    if refTypeDict.get(row[2]) not in existing_terms_dict.get(row[4]).get('businessType'):

                        curr_term=existing_terms_dict.get(row[4])
                        curr_type =str(refTypeDict.get(row[2]))
                        # print(type(curr_term["businessType"]),type(curr_type))
                        
                        if update_payload_dict.get(curr_term.get("_id")):
                            curr_term=update_payload_dict.get(curr_term.get("_id"))

                        new_type=[]    
                        new_type.extend(curr_term["businessType"])
                        new_type.append(curr_type)
                        
                        print(curr_term["businessType"],curr_type,new_type)
                        curr_term_obj = {
                                        "_id": curr_term.get("_id"),
                                        "term": curr_term.get("term"),
                                        "documentType": curr_term.get("documentType"),
                                        "isPepProvided": True,
                                        "isReviewed": False,
                                        "description":  curr_term.get("description"),
                                        "businessType":new_type,
                                        "synonyms": curr_term.get("synonyms"),
                                        "hidden": False,
                                        "status": curr_term.get("status")
                                        }
                        obj={
                                "glossary_id":curr_term.get('_id'),
                                "glossary_document": curr_term_obj,
                                "update_description_only": False
                            }
                        
                        update_payload.append(obj)

                        update_payload_dict[curr_term.get('_id')]=curr_term_obj
                else:

                    businessType = []

                    if add_payload_dict.get(row[4]):
                        businessType.extend(add_payload_dict.get(row[4]))

                    
                    businessType.append(refTypeDict.get(row[2]))


                    obj = {
                                "term": row[4],
                                "description": "",
                                "businessType":businessType,
                                "synonyms": [],
                                "isReviewed": False,
                                "isPepProvided": True,
                                "hidden": False
                            }
                    
                    add_payload.append(obj)

                    add_payload_dict[row[4]] = businessType

      
        unique_update_payload = self.remove_duplicates_by_term(update_payload)
        unique_add_payload = self.remove_duplicates_by_term(add_payload)


        #create dict-{col_name:domain_value} from sql res
        sql_dict={}
        for row in response_data:
            sql_dict[row[2]]=row[4]
        
        #create dict-{type:domain_value} from sql_dict and ref_table- will use in later steps
        sql_dict_type_value={}
        type_list=[]
        for row in refTable:
            sql_dict_type_value[row[2]] = sql_dict.get(row[1],[])
        
            #create list of all the domain types in reftable
            type_list.append(row[2])
        

        #api call for getting all the termsby types from glosaary (only for types in type_list)
        GET_TERMS_BY_TYPES_API_URL = INGESTION_HOSTNAME + '/api/v1/terms_for_business_types'
        terms_for_business_types_response = await timed_request(
                "POST", GET_TERMS_BY_TYPES_API_URL, headers={"x-user-email":"nikhil.singh1.contractor@pepsico.com"},payload={"business_types": type_list}
            )
        







        return {"terms_for_business_types_response":terms_for_business_types_response}
   

    def remove_duplicates_by_term(self, input_list):
        # Create a dictionary to store unique terms and their corresponding object
        unique_terms = {}

        for obj in input_list:
            term = obj.get("term")
            if term:
                # If the term is already in the dictionary, check the length of the businessType lists
                if term in unique_terms:
                    # Compare based on the length of the businessType list
                    if len(obj["businessType"]) > len(unique_terms[term]["businessType"]):
                        unique_terms[term] = obj
                else:
                    # If the term is not in the dictionary, simply add it
                    unique_terms[term] = obj

        # The values of the dictionary contain the deduplicated objects
        return list(unique_terms.values())
