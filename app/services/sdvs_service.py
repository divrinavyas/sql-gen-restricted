import asyncio
import json
import traceback
from app.services.query_service import timed_request
from app.utils.keyvault_secrets import get_settings
from app.utils import constants
import os
from typing import List, Dict
settings = get_settings()


MAX_RETRIES = 5  # Max number of retries
RETRY_DELAY = 10  # Initial delay in seconds before retrying
INGESTION_HOSTNAME = os.getenv('INGESTION_HOSTNAME') if os.getenv('INGESTION_HOSTNAME') else settings.ingestion_hostname 
SQL_EXEC_API_URL = settings.sql_exec_hostname + '/api/v2/query'
# POST_KG_API_URL = "https://pep-cpgpt-cgf-knowledgegraph.global.gw01.aks01.eus.nonprod.azure.intra.pepsico.com"
POST_KG_API_URL = os.getenv('KG_HOSTNAME') if os.getenv('KG_HOSTNAME') else settings.kg_hostname 

GET_TERMS_BY_TYPES_API_URL = INGESTION_HOSTNAME + '/api/v1/terms_for_business_types'
GET_TERMS_API_URL = INGESTION_HOSTNAME + '/api/v1/terms'
POST_TERMS_API_URL = INGESTION_HOSTNAME + '/api/v1/insert_glossary_term'
UPDATE_TERMS_API_URL = INGESTION_HOSTNAME + '/api/v1/term/update'
UPDATE_TERMS_NAME_API_URL = INGESTION_HOSTNAME + '/api/v1/term_name/update'
DELETE_TERMS_API_URL = INGESTION_HOSTNAME + '/api/v1/terms'


class SDVS:

    async def fetch_sql_data_domain(self, sql_query: str, logger, user_email) -> List[Dict]:
        return await self.fetch_sql_data(sql_query,logger,user_email)
    
    async def fetch_sql_data(self, sql_query: str, logger, user_email) -> List[Dict]:
        """Fetch data from the SQL database."""
        max_retries = 3
        attempt = 0
        while attempt < max_retries:
            try:
                logger.debug({
                    "before_data": {
                        "service_name": constants.SDVS_GET,
                        "action_type": "fetch_sql_data initiated",
                        "received_input": sql_query
                    },
                    "after_data":{
                    }            
                })
                sql_response = await timed_request(
                    "POST", SQL_EXEC_API_URL, payload={"sql_query": sql_query, "user_id": user_email, "conversation_id": "svds_job"},  logger=logger
                )
                logger.debug({
                    "before_data": {
                        "service_name": constants.SDVS_GET,
                        "action_type": constants.FETCH_SQL_DATA,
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
                            "service_name": constants.SDVS_GET,
                            "action_type": constants.FETCH_SQL_DATA,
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
                            "service_name": constants.SDVS_GET,
                            "action_type": constants.FETCH_SQL_DATA,
                            "received_input": sql_query
                        },
                        "after_data":{
                            "attempt": attempt
                        }            
                    })
                    await asyncio.sleep(2)

    async def fetch_existing_terms(self, domain_values_list: List[str], logger,user_email):
        """Fetch existing terms from the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "fetch_existing_terms initiated",
                    "received_input": domain_values_list
                },
                "after_data":{
                }            
            })
            terms_response = await timed_request(
                "POST", GET_TERMS_API_URL, headers={"x-user-email": user_email},
                payload={"search": domain_values_list, "source_glossary_panel": False},
                  logger=logger
            )
            
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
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

    async def post_terms(self, batch: List[Dict], logger,user_email) -> Dict:
        """Post new terms to the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "post_terms initiated",
                    "received_input": batch
                },
                "after_data":{
                }            
            })
            response = await timed_request(
                "POST", POST_TERMS_API_URL, headers={"x-user-email": user_email},
                payload={"terms": batch},
                logger=logger
            )
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "post_terms response",
                    "received_input": batch
                },
                "after_data":{
                    "response": response
                }            
            })
            return response
        except Exception as e:
            traceback.print_exc()
            logger.error(f"Error posting terms: {e}")
            raise e

    async def update_terms(self, batch: List[Dict], logger,user_email) -> Dict:
        """Update existing terms in the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "update_terms initiated",
                    "received_input": batch
                },
                "after_data":{
                }            
            })
            response = await timed_request(
                "POST", UPDATE_TERMS_API_URL, headers={"x-user-email": user_email},
                payload=batch,
                  logger=logger
            )
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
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
        

    async def update_terms_name(self, payload, logger,user_email) -> Dict:
        """Update existing terms in the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "update_terms_name initiated",
                    "received_input": payload
                },
                "after_data":{
                }            
            })
            response = await timed_request(
                "POST", UPDATE_TERMS_NAME_API_URL, headers={"x-user-email": user_email},
                payload=payload,
                  logger=logger
            )
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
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

    async def delete_terms(self, glossary_id: str, logger,user_email) -> Dict:
        """Delete terms from the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "delete_terms initiated",
                    "received_input": glossary_id
                },
                "after_data":{
                }            
            })
            response = await timed_request(
                "DELETE", f"{DELETE_TERMS_API_URL}/{glossary_id}",
                headers={"x-user-email": user_email},
                  logger=logger
            )
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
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
                    "service_name": constants.SDVS_GET,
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
                    "service_name": constants.SDVS_GET,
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


    async def update_table_column_schema(self, tables,action_ref,types,schema, logger,user_email) -> Dict:
        """Post new terms to the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "post_update_table_column_schema initiated",
                    "received_input": {"tables":tables,"action_ref":action_ref}
                },
                "after_data":{
                }            
            })
            
            response = await timed_request(
                "POST", POST_KG_API_URL+f"/api/v1/db/{schema}/update-tables-columns",
                payload={"tables":json.loads(tables),"action_ref":json.loads(action_ref), "types_ref":types},
                logger=logger
            )
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "post_update_table_column_schema initiated",
                    "received_input": {"tables":tables,"action_ref":action_ref}
                },
                "after_data":{
                    "response": response
                }            
            })
            return response
        except Exception as e:
            traceback.print_exc()
            logger.error(f"Error posting terms: {e}")
            raise e

    async def update_domain_values_schema(self, tables,action_ref,types,schema, logger,user_email) -> Dict:
        """Post new terms to the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "post_terms initiated",
                    "received_input": batch
                },
                "after_data":{
                }            
            })
            response = await timed_request(
                "POST", POST_KG_API_URL+f"/api/v1/db/{schema}/update-domain-values",
                payload={"tables":json.loads(tables),"action_ref":json.loads(action_ref), "types_ref":types},
                logger=logger
            )
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "post_terms response",
                    "received_input": batch
                },
                "after_data":{
                    "response": response
                }            
            })
            return response
        except Exception as e:
            traceback.print_exc()
            logger.error(f"Error posting terms: {e}")
            raise e

  
    async def get_schema(self,  logger) -> Dict:
       
        try:
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "update_terms initiated",
                    "received_input": batch
                },
                "after_data":{
                }            
            })
            response = await timed_request(
                "POST", UPDATE_TERMS_API_URL, headers={"x-user-email": user_email},
                payload=batch,
                  logger=logger
            )
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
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
        

    async def update_terms_name(self, payload, logger,user_email) -> Dict:
        """Update existing terms in the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "update_terms_name initiated",
                    "received_input": payload
                },
                "after_data":{
                }            
            })
            response = await timed_request(
                "POST", UPDATE_TERMS_NAME_API_URL, headers={"x-user-email": user_email},
                payload=payload,
                  logger=logger
            )
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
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

    async def delete_terms(self, glossary_id: str, logger,user_email) -> Dict:
        """Delete terms from the glossary."""
        try:
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "delete_terms initiated",
                    "received_input": glossary_id
                },
                "after_data":{
                }            
            })
            response = await timed_request(
                "DELETE", f"{DELETE_TERMS_API_URL}/{glossary_id}",
                headers={"x-user-email": user_email},
                  logger=logger
            )
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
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
                    "service_name": constants.SDVS_GET,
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
                    "service_name": constants.SDVS_GET,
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

    async def sdvs_logic(self,bearer_token, email: str, logger) -> Dict:
        """Main service logic to handle the SDVS workflow."""
        try:            
            logger.debug({
                "before_data": {
                    "service_name": constants.SDVS_GET,
                    "action_type": "sdvs_logic initiated",
                    "received_input": email
                },
                "after_data":{
                }            
            })

            #sync schema
            
            #sync domain values for domain types
            schemas=  await self.get_schema(logger)
            print(schemas)
            # schema="sem_glbl_fincl_cpgpt_cfg"
            for schema in schemas.get('schemas'):
                logger.info({
                    "before_data": {
                        "service_name": constants.SDVS_GET,
                        "action_type": f"sdvs_logic_schema_table_col initiated for Schema {schema} ",
                        "received_input": email
                    },
                    "after_data":{
                    }            
                })
           
                sql_query = f"""select SK_DMN_ID, TABLE_NM, COLUMN_NM, COLUMN_TYPE, COLUMN_VALUE
                            from uc_dev_cgf_mdip_01.{schema}.attributedomains;"""
           
                domain_response = await self.fetch_sql_data_domain(sql_query, logger,email)

                ref_table_query = f"""select TABLE_NM, COLUMN_NM, TYPE_NM as Type, TYPE_ACTION as Action
                                from uc_dev_cgf_mdip_01.sem_glbl_fincl_cpgpt_cfg_dev.attributedomaintypes;"""
                ref_response= await self.fetch_sql_data(ref_table_query, logger,email)

                schema_ref_query = f"""select * from uc_dev_cgf_mdip_01.sem_glbl_fincl_cpgpt_cfg_dev.schemametadata;"""
                response = await self.fetch_sql_data(schema_ref_query, logger,email)
                # print(response)
                data = response
                type_ref={}
                action_ref={}
                domain_ref={}

                for item in ref_response:
                    type_ref[item[1]]=item[2]
                    action_ref[item[1]]=item[3]
                

                for item in domain_response:
                    if action_ref.get(item[2]):
                        if domain_ref.get(item[2]):
                            if item[4] not in domain_ref[item[2]]:
                                domain_ref[item[2]].append(item[4])
                        else:
                            domain_ref[item[2]]=[item[4]]
                        
                # Function to convert 2D array to nested JSON
                def convert_to_json(data,type_ref,action_ref):
                    result = []
                    table_dict = {}

                    for row in data:
                        table_name, column_name, column_type, key_type, ref_table, ref_column, table_desc, column_desc = row
                        domain_type=""
                        if type_ref.get(column_name):
                            domain_type = type_ref[column_name]
                        action = ""
                        if action_ref.get(column_name):
                            action = action_ref[column_name]
                        domain_values=[]
                        if domain_ref.get(column_name):
                            domain_values = domain_ref[column_name]
                        # If table_name not in the result, add it as a new entry
                        if table_name not in table_dict:
                            table_dict[table_name] = {
                                "table_name": table_name,
                                "table_description": table_desc,
                                "columns": []
                            }
                        
                        # Add column information to the columns list under the respective table
                        table_dict[table_name]["columns"].append({
                            "column_name": column_name,
                            "column_description": column_desc,
                            "column_type": column_type,
                            "ref_table":ref_table,
                            "ref_column":ref_column,
                            "domain_type":domain_type,
                            "action_ref":action,
                            "domain_values":domain_values
                        })
                    
                    # Convert table_dict values to list
                    result = list(table_dict.values())
                    return result

                # Convert and print the result in JSON format
                json_result = convert_to_json(data,type_ref,action_ref)

                # Function to recursively replace None values with empty strings
                def replace_none_with_empty_string(data):
                    if isinstance(data, dict):  # If the data is a dictionary
                        for key, value in data.items():
                            data[key] = replace_none_with_empty_string(value)
                    elif isinstance(data, list):  # If the data is a list
                        for i in range(len(data)):
                            data[i] = replace_none_with_empty_string(data[i])
                    elif data is None:  # If the data is None (null in JSON)
                        return ""
                    return data
                json_result = replace_none_with_empty_string(json_result)

                # json_output = json.dumps(json_result)
                # print(json_output)
                # req_payload={"tables":json_result,"action_ref":action_ref}
                # Function to pretty print the JSON data
                def format_json(json_data):
                    return json.dumps(json_data, indent=4, separators=(',', ': '))
                
                

                # Format and print the JSON data
                # formatted_json = format_json(req_payload)
                tables = format_json(json_result)
                action_ref = format_json(action_ref)
                types= type_ref.values()


                

                res = await self.update_table_column_schema(tables,action_ref,list(types), schema,logger,email)
                logger.info({
                    "before_data": {
                        "service_name": constants.SDVS_GET,
                        "action_type": f"sdvs_logic_schema_table_col completed for Schema {schema} ",
                        "received_input": email
                    },
                    "after_data":res
                })
               
        

                #sync domain values for domain types
                logger.info({
                    "before_data": {
                        "service_name": constants.SDVS_GET,
                        "action_type": "sdvs_Insert_delete_domain_values Initiated",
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
            
                response_data = domain_response

                
                ref_table= ref_response

            
                ref_dict = {item[1]: item[3] for item in ref_table}
                domain_values_list = [str(row[4]) for row in response_data if ref_dict.get(row[2]) in ['C', 'CD','CDD']]

                existing_terms_dict ,existing_terms_original_case = await self.fetch_existing_terms(domain_values_list, logger,email)
        
                ref_type_dict = {item[1]: item[2] for item in ref_table}

                name_update_payload, update_payload, add_payload = [], [],[]
                update_payload_dict, add_payload_dict = {}, {}

                # Processing logic for update and add payloads
                for row in response_data:
                    if ref_dict.get(row[2]) and ref_dict.get(row[2]) in ['C','CD','CDD']:
                        if existing_terms_dict.get(str(row[4]).lower()):
                            if (ref_type_dict.get(row[2]) not in existing_terms_dict.get(str(row[4]).lower()).get('businessType') ) :

                                curr_term=existing_terms_dict.get(str(row[4]).lower())
                                curr_type =str(ref_type_dict.get(row[2]))
                                curr_id=curr_term.get("_id")
                                
                                if update_payload_dict.get(curr_term.get("_id")):
                                    curr_term=update_payload_dict.get(curr_term.get("_id"))

                                new_type=[]    
                                new_type.extend(curr_term["businessType"])
                                if curr_type.lower() not in [str(tp).lower() for tp in curr_type]:
                                    new_type.append(curr_type)
                                new_type=list(set(new_type))

                                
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
                                update_payload.append(obj)
                                update_payload_dict[curr_id]=curr_term_obj
                            
                            if str(row[4]) not in existing_terms_original_case:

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
                                if obj not in name_update_payload:
                                    name_update_payload.append(obj)
                            
                                
                        else:

                            businessType = []

                            if add_payload_dict.get(str(row[4])):
                                businessType.extend(add_payload_dict.get(str(row[4])))

                            
                            businessType.append(ref_type_dict.get(row[2]))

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
                    payload={"business_types": list(type_list)},
                    logger=logger
                )

                # Checking for deletion candidates
                update_payload_for_delete=[]
                update_payload_dict_for_delete = {}
                delete_payload=[]

                ref_dict1 = {str(item[2]).lower(): item[3] for item in ref_table}

                for type in type_list:
                    if ref_dict1.get(type) in ['CDD']:
                        terms_in_glossary=terms_for_business_types_response.get(type,[])
                        terms_in_sql=[str(term).lower() for term in sql_dict_type_value.get(type,[])]
                        for curr_term in terms_in_glossary:
                        
                            if curr_term.get('term').lower() not in terms_in_sql:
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
                                    delete_payload.append(curr_id)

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
                
                logger.info({
                    "before_data": {
                        "service_name": constants.SDVS_GET,
                        "action_type": "sdvs_Insert_delete_domain_values finished",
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
                
                logger.info({
                    "before_data": {
                        "service_name": constants.SDVS_GET,
                        "action_type": f"sdvs_domain_values Edge creation initiated for Schema {schema} ",
                        "received_input": email
                    },
                    "after_data":{
                    }            
                })
                res = await self.update_table_column_schema(tables,action_ref,list(types), schema,logger,email)
                logger.info({
                    "before_data": {
                        "service_name": constants.SDVS_GET,
                        "action_type": f"sdvs_domain_values Edge creation finished for Schema {schema} ",
                        "received_input": email
                    },
                    "after_data":{
                    }            
                })

                logger.info({
                    "before_data": {
                        "service_name": constants.SDVS_GET,
                        "action_type": f"sdvs_logic finished for Schema {schema} ",
                        "received_input": email
                    },
                    "after_data":{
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