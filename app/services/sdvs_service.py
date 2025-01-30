import asyncio
from app.utils.logger import get_logger
from app.services.query_service import timed_request
from app.utils.keyvault_secrets import get_settings
from typing import List, Dict
settings = get_settings()

logger = get_logger()

MAX_RETRIES = 5  # Max number of retries
RETRY_DELAY = 10  # Initial delay in seconds before retrying
INGESTION_HOSTNAME = settings.ingestion_hostname 
# INGESTION_HOSTNAME="http://localhost:6163"
SQL_EXEC_API_URL = settings.sql_exec_hostname + '/api/v2/query'
GET_TERMS_BY_TYPES_API_URL = INGESTION_HOSTNAME + '/api/v1/terms_for_business_types'
GET_TERMS_API_URL = INGESTION_HOSTNAME + '/api/v1/terms'
POST_TERMS_API_URL = INGESTION_HOSTNAME + '/api/v1/insert_glossary_term'
UPDATE_TERMS_API_URL = INGESTION_HOSTNAME + '/api/v1/term/update'
UPDATE_TERMS_NAME_API_URL = INGESTION_HOSTNAME + '/api/v1/term_name/update'
DELETE_TERMS_API_URL = INGESTION_HOSTNAME + '/api/v1/terms'

class SDVS:

    async def fetch_sql_data(self, sql_query: str, logger, USER_EMAIL) -> List[Dict]:
        """Fetch data from the SQL database."""
        max_retries = 3
        attempt = 0
        while attempt < max_retries:
            try:
                logger.debug({
                    "before_data": {
                        "service_name": "GET v2/sdvs",
                        "action_type": "fetch_sql_data initiated",
                        "received_input": sql_query
                    },
                    "after_data":{
                    }            
                })
                sql_response = await timed_request(
                    "POST", SQL_EXEC_API_URL, payload={"sql_query": sql_query, "user_id": USER_EMAIL, "conversation_id": "svds_job"}
                )
                logger.debug({
                    "before_data": {
                        "service_name": "GET v2/sdvs",
                        "action_type": "fetch_sql_data response",
                        "received_input": sql_query
                    },
                    "after_data":{
                        "response": sql_response.get('data', [])
                    }            
                })
                return sql_response.get('data', [])
            except Exception as e:
                attempt += 1
                if attempt >= max_retries:
                    logger.error(str({
                        "before_data": {
                            "service_name": "GET v2/sdvs",
                            "action_type": "fetch_sql_data response",
                            "received_input": sql_query
                        },
                        "after_data":{
                            "error": e
                        }            
                    }))
                    raise e
                else:
                    logger.info({
                        "before_data": {
                            "service_name": "GET v2/sdvs",
                            "action_type": "fetch_sql_data response",
                            "received_input": sql_query
                        },
                        "after_data":{
                            "attempt": attempt
                        }            
                    })
                    await asyncio.sleep(2)

    # async def fetch_sql_data(self, sql_query: str) -> List[Dict]:
    #     """Fetch data from the SQL database with retry mechanism."""
    #     attempt = 0
    #     while attempt < MAX_RETRIES:
    #         try:
    #             sql_response = await timed_request(
    #                 "POST", SQL_EXEC_API_URL, payload={"sql_query": sql_query}
    #             )
    #             # Check for successful response
    #             print(sql_response)
    
    #             if sql_response.get('error') not in [200,201]:
    #                 raise ValueError(f"Received status code {sql_response.get('status_code')} - Retrying...")
                
    #             return sql_response.get('data', [])
            
    #         except ValueError as e:
               
    #             attempt += 1
    #             logger.warning(f"Retrying fetch_sql_data due to error: {e} (Attempt {attempt}/{MAX_RETRIES})")
    #             await asyncio.sleep(RETRY_DELAY * (2 ** attempt))  # Exponential backoff

            
    #         except Exception as e:
    #             logger.error(f"Error fetching SQL data: {e}")
    #             raise  # Raise unexpected errors

    #     # If max retries are exhausted
    #     logger.error(f"Max retries reached. Could not fetch SQL data after {MAX_RETRIES} attempts.")
    #     raise Exception("Failed to fetch SQL data after maximum retries.")

    async def fetch_existing_terms(self, domain_values_list: List[str], logger,USER_EMAIL) -> Dict:
        """Fetch existing terms from the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "fetch_existing_terms initiated",
                    "received_input": domain_values_list
                },
                "after_data":{
                }            
            })
            terms_response = await timed_request(
                "POST", GET_TERMS_API_URL, headers={"x-user-email": USER_EMAIL},
                payload={"search": domain_values_list, "source_glossary_panel": False}
            )
            
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "fetch_existing_terms response",
                    "received_input": domain_values_list
                },
                "after_data":{
                    "response": {str(item.get('term')).lower(): item for item in terms_response}
                }            
            })
            return {str(item.get('term')).lower(): item for item in terms_response},[str(item.get('term')) for item in terms_response]
        except Exception as e:
            raise e

    async def post_terms(self, batch: List[Dict], logger,USER_EMAIL) -> Dict:
        """Post new terms to the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "post_terms initiated",
                    "received_input": batch
                },
                "after_data":{
                }            
            })
            response = await timed_request(
                "POST", POST_TERMS_API_URL, headers={"x-user-email": USER_EMAIL},
                payload={"terms": batch}
            )
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "post_terms response",
                    "received_input": batch
                },
                "after_data":{
                    "response": response
                }            
            })
            return response
        except Exception as e:
            logger.error(f"Error posting terms: {e}")
            raise e

    async def update_terms(self, batch: List[Dict], logger,USER_EMAIL) -> Dict:
        """Update existing terms in the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "update_terms initiated",
                    "received_input": batch
                },
                "after_data":{
                }            
            })
            response = await timed_request(
                "POST", UPDATE_TERMS_API_URL, headers={"x-user-email": USER_EMAIL},
                payload=batch
            )
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "update_terms response",
                    "received_input": batch
                },
                "after_data":{
                    "response": response
                }            
            })
            return response
        except Exception as e:
            logger.error(f"Error updating terms: {e}")
            raise e
        

    async def update_terms_name(self, payload, logger,USER_EMAIL) -> Dict:
        """Update existing terms in the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "update_terms_name initiated",
                    "received_input": payload
                },
                "after_data":{
                }            
            })
            response = await timed_request(
                "POST", UPDATE_TERMS_NAME_API_URL, headers={"x-user-email": USER_EMAIL},
                payload=payload
            )
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "update_terms_name response",
                    "received_input": payload
                },
                "after_data":{
                    "response": response
                }            
            })
            return response
        except Exception as e:
            logger.error(f"Error updating terms: {e}")
            raise e

    async def delete_terms(self, glossary_id: str, logger,USER_EMAIL) -> Dict:
        """Delete terms from the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "delete_terms initiated",
                    "received_input": glossary_id
                },
                "after_data":{
                }            
            })
            response = await timed_request(
                "DELETE", f"{DELETE_TERMS_API_URL}/{glossary_id}",
                headers={"x-user-email": USER_EMAIL}
            )
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "delete_terms response",
                    "received_input": glossary_id
                },
                "after_data":{
                    "response": response
                }            
            })
            return response
        except Exception as e:
            logger.error(f"Error deleting term {glossary_id}: {e}")
            raise

    def remove_duplicates_by_term(self, input_list: List[Dict], logger, action_type: str = 'A') -> List[Dict]:
        try:
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "remove_duplicates_by_term initiated",
                    "received_input": f"input_list: {input_list}, action_type: {action_type}"
                },
                "after_data":{
                }            
            })
            """Remove duplicate terms based on action type (Add, Update, Delete)."""
            unique_terms = {}
            for obj in input_list:
                term = obj.get("term")
                if action_type in ['U', 'D']:
                    term = obj.get("glossary_document", {}).get("term")
                if term:
                    if term in unique_terms:
                        if action_type == 'U':
                            if len(obj.get("glossary_document", {}).get("businessType", [])) > \
                                    len(unique_terms[term].get("glossary_document", {}).get("businessType", [])):
                                unique_terms[term] = obj
                        elif action_type == 'D':
                            if len(obj.get("glossary_document", {}).get("businessType", [])) < \
                                    len(unique_terms[term].get("glossary_document", {}).get("businessType", [])):
                                unique_terms[term] = obj
                        else:
                            if len(obj.get("businessType", [])) > len(unique_terms[term].get("businessType", [])):
                                unique_terms[term] = obj
                    else:
                        unique_terms[term] = obj
            
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "remove_duplicates_by_term response",
                    "received_input": f"input_list: {input_list}, action_type: {action_type}"
                },
                "after_data":{
                    "response": list(unique_terms.values())
                }            
            })
            return list(unique_terms.values())
        
        except Exception as e:
            raise e

    async def sdvs_logic(self, token: str, email: str, logger) -> Dict:
        """Main service logic to handle the SDVS workflow."""
        try:            
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "sdvs_logic initiated",
                    "received_input": email
                },
                "after_data":{
                }            
            })
            sql_query = """select SK_DMN_ID, TABLE_NM, COLUMN_NM, COLUMN_TYPE, COLUMN_VALUE
                           from uc_dev_cgf_mdip_01.sem_glbl_fincl_cpgpt.attributedomains;"""
            response_data = await self.fetch_sql_data(sql_query, logger,email)

            ref_table =  [['country_dim', 'CNTRY_NAME', 'Country', 'CD'],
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

            refDict = {item[1]: item[3] for item in ref_table}
            domain_values_list = [str(row[4]) for row in response_data if refDict.get(row[2]) in ['C', 'CD']]

            existing_terms_dict ,existing_terms_original_case = await self.fetch_existing_terms(domain_values_list, logger,email)
     
            refTypeDict = {item[1]: item[2] for item in ref_table}

            name_update_payload, update_payload, add_payload = [], [],[]
            update_payload_dict, add_payload_dict = {}, {}

            # Processing logic for update and add payloads
            for row in response_data:
                if refDict.get(row[2]) and refDict.get(row[2]) in ['C','CD']:
                    # print( existing_terms_dict.get(row[4]),row[4])
                    if existing_terms_dict.get(str(row[4]).lower()):
                        # print('existing_terms_dict.get(str(row[4]))',existing_terms_dict.get(str(row[4])),refTypeDict.get(row[2]))
                        if (refTypeDict.get(row[2]) not in existing_terms_dict.get(str(row[4]).lower()).get('businessType') ) :
                            # print(refTypeDict.get(row[2]),existing_terms_dict.get(str(row[4])).get('businessType'))

                            curr_term=existing_terms_dict.get(str(row[4]).lower())
                            curr_type =str(refTypeDict.get(row[2]))
                            curr_id=curr_term.get("_id")
                            # print(type(curr_term["businessType"]),type(curr_type))
                            
                            if update_payload_dict.get(curr_term.get("_id")):
                                curr_term=update_payload_dict.get(curr_term.get("_id"))

                            new_type=[]    
                            new_type.extend(curr_term["businessType"])
                            # print(new_type)
                            if curr_type.lower() not in [str(tp).lower() for tp in curr_type]:
                                new_type.append(curr_type)
                            # print(new_type,curr_type)
                            new_type=list(set(new_type))

                            
                            # print(curr_term["businessType"],curr_type,new_type)
                            curr_term_obj = {
                                            
                                            "term": str(row[4]),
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
                                    "glossary_id":curr_id,
                                    "glossary_document": curr_term_obj,
                                    "update_description_only": False
                                }
                            # print(obj)
                            update_payload.append(obj)
                            # print('update_payload',update_payload)
                            update_payload_dict[curr_id]=curr_term_obj
                        
                        if str(row[4]) not in existing_terms_original_case:
                            # print(refTypeDict.get(row[2]),existing_terms_dict.get(str(row[4])).get('businessType'))

                            curr_term=existing_terms_dict.get(str(row[4]).lower())
                            curr_id=curr_term.get("_id")
                           
                           
                            curr_term_obj = {
                                            
                                            "term": str(row[4])
                                            }
                            obj={
                                    "glossary_id":curr_id,
                                    "glossary_document": curr_term_obj,
                                    "update_description_only": False
                                }
                            # print(obj)
                            if obj not in name_update_payload:
                                name_update_payload.append(obj)
                           
                            
                    else:

                        businessType = []

                        if add_payload_dict.get(str(row[4])):
                            businessType.extend(add_payload_dict.get(str(row[4])))

                        
                        businessType.append(refTypeDict.get(row[2]))

                        businessType = list(set(businessType))

                        obj = {
                                    "term": str(row[4]),
                                    "description": "",
                                    "businessType":businessType,
                                    "synonyms": [],
                                    "isReviewed": False,
                                    "isPepProvided": True,
                                    "hidden": False
                                }
                        
                        add_payload.append(obj)

                        add_payload_dict[str(row[4])] = businessType
            unique_update_payload = self.remove_duplicates_by_term(update_payload, logger, 'U')
            unique_add_payload = self.remove_duplicates_by_term(add_payload, logger)
            print('unique_update_payload',unique_update_payload)
            print('unique_add_payload',unique_add_payload)

            batch_size = 5

            # Process post terms
            add_batches = [unique_add_payload[i:i + batch_size] for i in range(0, len(unique_add_payload), batch_size)]
            for batch in add_batches:
                await self.post_terms(batch, logger,email)

            # Process update terms
            update_batches = [unique_update_payload[i:i + batch_size] for i in range(0, len(unique_update_payload), batch_size)]
            for batch in update_batches:
                await self.update_terms(batch, logger,email)
            
            for payload in name_update_payload:
                await self.update_terms_name(payload, logger,email)

            # Logic to find terms to delete or update for deletion
            delete_payload = []
            update_payload_for_delete = []

            # Create a dictionary from response data for checking terms for deletion
            sql_dict = {}
            for row in response_data:
                new_value = sql_dict.get(row[2], [])
                new_value.append(row[4])
                sql_dict[row[2]] = new_value

            sql_dict_type_value = {}
            type_list=[]
            for row in ref_table:
                sql_dict_type_value[str(row[2]).lower()] = sql_dict.get(row[1], [])
                #create list of all the domain types in reftable
                type_list.append(str(row[2]).lower())

            # Fetch terms by business type
            terms_for_business_types_response = await timed_request(
                "POST", GET_TERMS_BY_TYPES_API_URL, headers={"x-user-email": email},
                payload={"business_types": list(type_list)}
            )

            # Checking for deletion candidates
            update_payload_for_delete=[]
            update_payload_dict_for_delete = {}
            delete_payload=[]

            refDict1 = {str(item[2]).lower(): item[3] for item in ref_table}

            for type in type_list:
                if refDict1.get(type) in ['CD']:
                    terms_in_glossary=terms_for_business_types_response.get(type,[])
                    # terms_in_sql=sql_dict_type_value.get(type,[])
                    terms_in_sql=[str(term).lower() for term in sql_dict_type_value.get(type,[])]
                    # print(type,'terms_in_glossary',len([term.get('term') for term in terms_in_glossary]))
                    # print(type,'terms_in_sql',len(set(terms_in_sql)))
                    for curr_term in terms_in_glossary:
                    
                        if curr_term.get('term').lower() not in terms_in_sql:
                            # print(type, 'term for action-',curr_term.get('term'))
                            curr_id = curr_term.get("_id")
                            if update_payload_dict_for_delete.get(curr_term.get("_id")):
                                curr_term=update_payload_dict_for_delete.get(curr_term.get("_id"))

                            
                            businessType = curr_term.get('businessType')
                            if type in [str(tp).lower() for tp in businessType]:
                                businessType = [item for item in businessType if item.lower() != type.lower()]

                            if len(businessType):
                                #cretae update payload
                                curr_term_obj = {
                                                
                                                "term": curr_term.get("term"),
                                                "documentType": curr_term.get("documentType"),
                                                "isPepProvided": True,
                                                "isReviewed": False,
                                                "description":  curr_term.get("description"),
                                                "businessType":businessType,
                                                "synonyms": curr_term.get("synonyms"),
                                                "hidden": False,
                                                "status": curr_term.get("status")
                                                }
                                obj={
                                        "glossary_id":curr_id,
                                        "glossary_document": curr_term_obj,
                                        "update_description_only": False
                                    }
                                
                                update_payload_for_delete.append(obj)
                                update_payload_dict_for_delete[curr_id]=curr_term_obj


                            else:
                                if curr_term in update_payload_for_delete:
                                    update_payload_for_delete.remove(curr_term)
                                # print(curr_term.get('_id'))
                                # if curr_term.get('_id') is None:
                                #     print(curr_term)
                                delete_payload.append(curr_id)
                                #create delete payload

            # Removing duplicates for deletion updates
            unique_update_payload_for_delete = self.remove_duplicates_by_term(update_payload_for_delete, logger, 'D')
            print('unique_update_payload_for_delete',unique_update_payload_for_delete)
            print('delete_payload',delete_payload)
           

            # Perform update operations for deletions
            update_batches_for_delete = [unique_update_payload_for_delete[i:i + batch_size] for i in range(0, len(unique_update_payload_for_delete), batch_size)]
            for batch in update_batches_for_delete:
                await self.update_terms(batch, logger,email)


            # Perform delete operations
            for glossary_id in delete_payload:
                await self.delete_terms(glossary_id, logger,email)
            
            logger.debug({
                "before_data": {
                    "service_name": "GET v2/sdvs",
                    "action_type": "sdvs_logic initiated",
                    "received_input": email
                },
                "after_data":{
                    "response": """
                        'post_terms_response': 'success',
                        'update_terms_response': 'success',
                        'update_terms_response_for_delete': 'success',
                        'delete_terms_response': 'success'
                    """
                }            
            })

            return {
                "post_terms_response": "success",
                "update_terms_response": "success",
                "update_terms_response_for_delete": "success",
                "delete_terms_response": "success"
            }
        except Exception as e:
            logger.error(f"Error in SDVS logic: {e}")
            raise