import asyncio
import json
import os
import time
import traceback
from typing import Dict, List
from urllib.parse import quote

from app.utils import constants
from app.utils.exchange_token import exchange_token
from app.utils.keyvault_secrets import get_settings
from app.utils.security_validator import validate_identifier_value, validate_response_data
from app.utils.timed_request_sdvs import timed_request

settings = get_settings()


MAX_RETRIES = 5  # Max number of retries
RETRY_DELAY = 10  # Initial delay in seconds before retrying
SQL_EXEC_API_URL = settings.sql_exec_hostname + "/api/v2/query"
CFG_SCHEMA = settings.cfg_schema
CATALOG_NAME = settings.catalog_name

KNOWLEDGE_GRAPH_HOST = os.getenv("KG_HOSTNAME") if os.getenv("KG_HOSTNAME") else settings.kg_hostname
GET_TERMS_BY_TYPES_API_URL = KNOWLEDGE_GRAPH_HOST + "/api/v1/tlm/terms_for_business_types"
GET_TERMS_API_URL = KNOWLEDGE_GRAPH_HOST + "/api/v1/tlm/terms"
POST_TERMS_API_URL = KNOWLEDGE_GRAPH_HOST + "/api/v1/tlm/insert_glossary_term"
UPDATE_TERMS_API_URL = KNOWLEDGE_GRAPH_HOST + "/api/v1/tlm/term/update"
UPDATE_TERMS_NAME_API_URL = KNOWLEDGE_GRAPH_HOST + "/api/v1/tlm/term_name/update"
DELETE_TERMS_API_URL = KNOWLEDGE_GRAPH_HOST + "/api/v1/tlm/terms"
DROP_HAS_DOMAIN_VALUE_EDGE_URL = KNOWLEDGE_GRAPH_HOST + "/api/v1/tlm/terms/has-domain-value-edge"


class SDVSV2:
    async def fetch_sql_data_domain(self, sql_query: str, auth_token: str, logger, user_email) -> List[Dict]:
        return await self.fetch_sql_data(sql_query, auth_token, logger, user_email)

    async def fetch_sql_data(self, sql_query: str, auth_token: str, logger, user_email) -> List[Dict]:
        """Fetch data from the SQL database."""
        max_retries = 3
        attempt = 0
        while attempt < max_retries:
            try:
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "fetch_sql_data initiated",
                            "received_input": sql_query,
                        },
                        "after_data": {},
                    }
                )
                # Prepare headers with safe handling of None values
                headers = {}
                if auth_token is not None:
                    headers["x-authorization-token"] = auth_token

                sql_response = await timed_request(
                    "POST",
                    SQL_EXEC_API_URL,
                    payload={
                        "sql_query": sql_query,
                        "user_id": user_email,
                        "conversation_id": "svds_job",
                        "is_sdvs": True,
                    },
                    headers=headers,
                    logger=logger,
                )
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": constants.FETCH_SQL_DATA,
                            "received_input": sql_query,
                        },
                        "after_data": {"response": validate_response_data(sql_response, "data", [])},
                    }
                )
                return validate_response_data(sql_response, "data", [])
            except Exception as e:
                attempt += 1
                if attempt >= max_retries:
                    logger.error(
                        str(
                            {
                                "before_data": {
                                    "service_name": constants.SDVS_GET,
                                    "action_type": constants.FETCH_SQL_DATA,
                                    "received_input": sql_query,
                                },
                                "after_data": {"error": e},
                            }
                        )
                    )
                    raise e
                else:
                    logger.info(
                        {
                            "before_data": {
                                "service_name": constants.SDVS_GET,
                                "action_type": constants.FETCH_SQL_DATA,
                                "received_input": sql_query,
                            },
                            "after_data": {"attempt": attempt},
                        }
                    )
                    await asyncio.sleep(2)

    async def fetch_existing_terms(self, domain_values_list: List[str], logger, user_email):
        """Fetch existing terms from the glossary in chunks."""
        attempt = 0
        while attempt < MAX_RETRIES:
            try:
                logger.info(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "fetch_existing_terms initiated",
                            "received_input_size": len(domain_values_list),
                            "endpoint": GET_TERMS_API_URL,
                            "attempt": attempt + 1,
                        },
                        "after_data": {},
                    }
                )

                chunk_size = 100
                combined_response = {}
                combined_original_case = []

                # Divide the domain_values_list into chunks of size 100
                for i in range(0, len(domain_values_list), chunk_size):
                    chunk = domain_values_list[i : i + chunk_size]
                    logger.debug(
                        {
                            "before_data": {
                                "service_name": constants.SDVS_GET,
                                "action_type": "fetch_existing_terms chunk request initiated",
                                "chunk_size": len(chunk),
                                "endpoint": GET_TERMS_API_URL,
                            },
                            "after_data": {},
                        }
                    )

                    terms_response = await timed_request(
                        "POST",
                        GET_TERMS_API_URL,
                        headers={"x-user-email": "DVS"},
                        payload={"search": chunk, "source_glossary_panel": False},
                        logger=logger,
                    )

                    logger.debug(
                        {
                            "before_data": {
                                "service_name": constants.SDVS_GET,
                                "action_type": "fetch_existing_terms chunk response",
                                "chunk_size": len(chunk),
                            },
                            "after_data": {"response_size": len(terms_response)},
                        }
                    )

                    # Combine the results from each chunk
                    combined_response.update({str(item.get("term")).lower(): item for item in terms_response})
                    combined_original_case.extend([str(item.get("term")) for item in terms_response])

                logger.info(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "fetch_existing_terms completed",
                            "total_chunks": (len(domain_values_list) + chunk_size - 1) // chunk_size,
                        },
                        "after_data": {"total_response_size": len(combined_response)},
                    }
                )

                return combined_response, combined_original_case

            except Exception as e:
                attempt += 1
                if attempt >= MAX_RETRIES:
                    logger.error(f"Error in fetch_existing_terms after {MAX_RETRIES} attempts: {e}")
                    raise e
                logger.warning(f"Attempt {attempt} failed: {e}. Retrying...")
                await asyncio.sleep(RETRY_DELAY * 2**attempt)  # Exponential backoff

    async def post_terms(self, batch: List[Dict], logger, user_email) -> Dict:
        """Post new terms to the glossary."""
        attempt = 0
        while attempt < MAX_RETRIES:
            try:
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "post_terms initiated",
                            "received_input": batch,
                            "attempt": attempt + 1,
                        },
                        "after_data": {},
                    }
                )
                response = await timed_request(
                    "POST",
                    POST_TERMS_API_URL,
                    headers={"x-user-email": "DVS"},
                    payload={"terms": batch},
                    logger=logger,
                )
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "post_terms response",
                            "received_input": batch,
                        },
                        "after_data": {"response": response},
                    }
                )
                return response
            except Exception as e:
                attempt += 1
                if attempt >= MAX_RETRIES:
                    logger.error(f"Error posting terms after {MAX_RETRIES} attempts: {e}")
                    traceback.print_exc()
                    raise e
                logger.warning(f"Attempt {attempt} failed: {e}. Retrying...")
                await asyncio.sleep(RETRY_DELAY * 2**attempt)  # Exponential backoff

    async def update_terms(self, batch: List[Dict], logger, user_email) -> Dict:
        """Update existing terms in the glossary."""
        attempt = 0
        while attempt < MAX_RETRIES:
            try:
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "update_terms initiated",
                            "received_input": batch,
                            "attempt": attempt + 1,
                        },
                        "after_data": {},
                    }
                )
                response = await timed_request(
                    "POST",
                    UPDATE_TERMS_API_URL,
                    headers={"x-user-email": "DVS"},
                    payload=batch,
                    logger=logger,
                )
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "update_terms response",
                            "received_input": batch,
                        },
                        "after_data": {"response": response},
                    }
                )
                return response
            except Exception as e:
                attempt += 1
                if attempt >= MAX_RETRIES:
                    logger.error(f"Error updating terms after {MAX_RETRIES} attempts: {e}")
                    raise e
                logger.warning(f"Attempt {attempt} failed: {e}. Retrying...")
                await asyncio.sleep(RETRY_DELAY * 2**attempt)  # Exponential backoff

    async def update_terms_name(self, payload, logger, user_email) -> Dict:
        """Update existing terms in the glossary."""
        attempt = 0
        while attempt < MAX_RETRIES:
            try:
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "update_terms_name initiated",
                            "received_input": payload,
                            "attempt": attempt + 1,
                        },
                        "after_data": {},
                    }
                )
                response = await timed_request(
                    "POST",
                    UPDATE_TERMS_NAME_API_URL,
                    headers={"x-user-email": "DVS"},
                    payload=payload,
                    logger=logger,
                )
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "update_terms_name response",
                            "received_input": payload,
                        },
                        "after_data": {"response": response},
                    }
                )
                return response
            except Exception as e:
                attempt += 1
                if attempt >= MAX_RETRIES:
                    logger.error(f"Error updating term names after {MAX_RETRIES} attempts: {e}")
                    raise e
                logger.warning(f"Attempt {attempt} failed: {e}. Retrying...")
                await asyncio.sleep(RETRY_DELAY * 2**attempt)  # Exponential backoff

    async def delete_terms(self, glossary_id: str, logger, user_email, schema) -> Dict:
        """Delete terms from the glossary."""
        attempt = 0
        while attempt < MAX_RETRIES:
            try:
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "delete_terms initiated",
                            "received_input": glossary_id,
                            "attempt": attempt + 1,
                        },
                        "after_data": {},
                    }
                )

                encoded_glossary_id = quote(glossary_id, safe="")
                encoded_schema = quote(validate_identifier_value(schema, "schema_name"), safe="")
                response = await timed_request(
                    "DELETE",
                    f"{DELETE_TERMS_API_URL}?name={encoded_glossary_id}&schema_name={encoded_schema}",
                    headers={"x-user-email": "DVS"},
                    logger=logger,
                )
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "delete_terms response",
                            "received_input": glossary_id,
                        },
                        "after_data": {"response": response},
                    }
                )
                return response
            except Exception as e:
                attempt += 1
                if attempt >= MAX_RETRIES:
                    logger.error(f"Error deleting term {glossary_id} after {MAX_RETRIES} attempts: {e}")
                    raise e
                logger.warning(f"Attempt {attempt} failed: {e}. Retrying...")
                await asyncio.sleep(RETRY_DELAY * 2**attempt)  # Exponential backoff

    def remove_duplicates_by_term(self, input_list: List[Dict], logger, action_type: str = "A") -> List[Dict]:
        try:
            logger.debug(
                {
                    "before_data": {
                        "service_name": constants.SDVS_GET,
                        "action_type": "remove_duplicates_by_term initiated",
                        "received_input": f"input_list: {input_list}, action_type: {action_type}",
                    },
                    "after_data": {},
                }
            )
            """Remove duplicate terms based on action type (Add, Update, Delete)."""
            unique_terms = {}
            for obj in input_list:
                term = obj.get("term")
                if action_type in ["U", "D"]:
                    term = obj.get("glossary_document", {}).get("term")
                if term:
                    if term in unique_terms:
                        if action_type == "U":
                            if len(obj.get("glossary_document", {}).get("businessType", [])) > len(unique_terms[term].get("glossary_document", {}).get("businessType", [])):
                                unique_terms[term] = obj
                        elif action_type == "D":
                            if len(obj.get("glossary_document", {}).get("businessType", [])) < len(unique_terms[term].get("glossary_document", {}).get("businessType", [])):
                                unique_terms[term] = obj
                        else:
                            if len(obj.get("businessType", [])) > len(unique_terms[term].get("businessType", [])):
                                unique_terms[term] = obj
                    else:
                        unique_terms[term] = obj

            logger.debug(
                {
                    "before_data": {
                        "service_name": constants.SDVS_GET,
                        "action_type": "remove_duplicates_by_term response",
                        "received_input": f"input_list: {input_list}, action_type: {action_type}",
                    },
                    "after_data": {"response": list(unique_terms.values())},
                }
            )
            return list(unique_terms.values())

        except Exception as e:
            raise e

    async def update_table_column_schema(self, tables, action_ref, types, schema, logger, user_email) -> Dict:
        """Post new terms to the glossary."""
        attempt = 0
        while attempt < MAX_RETRIES:
            try:
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "post_update_table_column_schema initiated",
                            "received_input": {"tables": tables, "action_ref": action_ref},
                            "attempt": attempt + 1,
                        },
                        "after_data": {},
                    }
                )

                safe_schema = quote(validate_identifier_value(schema, "schema_name"), safe="")
                response = await timed_request(
                    "POST",
                    KNOWLEDGE_GRAPH_HOST + f"/api/v1/db/{safe_schema}/update-tables-columns",
                    payload={
                        "tables": json.loads(tables),
                        "action_ref": json.loads(action_ref),
                        "types_ref": types,
                    },
                    headers={"x-user-email": "DVS"},
                    logger=logger,
                )
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "post_update_table_column_schema initiated",
                            "received_input": {"tables": tables, "action_ref": action_ref},
                        },
                        "after_data": {"response": response},
                    }
                )
                return response
            except Exception as e:
                attempt += 1
                if attempt >= MAX_RETRIES:
                    logger.error(f"Error updating table column schema after {MAX_RETRIES} attempts: {e}")
                    traceback.print_exc()
                    raise e
                logger.warning(f"Attempt {attempt} failed: {e}. Retrying...")
                await asyncio.sleep(RETRY_DELAY * 2**attempt)  # Exponential backoff

    async def update_domain_values_schema(self, tables, action_ref, types, schema, logger, user_email) -> Dict:
        """Post new terms to the glossary."""
        attempt = 0
        while attempt < MAX_RETRIES:
            try:
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "post_update_domain_values_schema initiated",
                            "received_input": {"tables": tables, "action_ref": action_ref},
                            "attempt": attempt + 1,
                        },
                        "after_data": {},
                    }
                )

                safe_schema = quote(validate_identifier_value(schema, "schema_name"), safe="")
                response = await timed_request(
                    "POST",
                    KNOWLEDGE_GRAPH_HOST + f"/api/v1/db/{safe_schema}/update-domain-values",
                    payload={
                        "tables": json.loads(tables),
                        "action_ref": json.loads(action_ref),
                        "types_ref": types,
                    },
                    headers={"x-user-email": "DVS"},
                    logger=logger,
                )
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "post_update_domain_values_schema initiated",
                            "received_input": {"tables": tables, "action_ref": action_ref},
                        },
                        "after_data": {"response": response},
                    }
                )
                return response
            except Exception as e:
                attempt += 1
                if attempt >= MAX_RETRIES:
                    logger.error(f"Error updating domain values schema after {MAX_RETRIES} attempts: {e}")
                    traceback.print_exc()
                    raise e
                logger.warning(f"Attempt {attempt} failed: {e}. Retrying...")
                await asyncio.sleep(RETRY_DELAY * 2**attempt)  # Exponential backoff

    async def get_schema(self, logger) -> Dict:
        attempt = 0
        while attempt < MAX_RETRIES:
            try:
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "get_schema initiated",
                            "received_input": "",
                            "attempt": attempt + 1,
                        },
                        "after_data": {},
                    }
                )

                response = await timed_request("GET", KNOWLEDGE_GRAPH_HOST + "/api/v1/db/schema", headers={"x-user-email": "DVS"}, logger=logger)
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "get_schema initiated",
                            "received_input": "",
                        },
                        "after_data": {"response": response},
                    }
                )
                return response
            except Exception as e:
                attempt += 1
                if attempt >= MAX_RETRIES:
                    logger.error(f"Error getting schemas after {MAX_RETRIES} attempts: {e}")
                    traceback.print_exc()
                    raise e
                logger.warning(f"Attempt {attempt} failed: {e}. Retrying...")
                await asyncio.sleep(RETRY_DELAY * 2**attempt)  # Exponential backoff

    async def delete_has_domain_value_edge(self, cols, user_email, logger):
        """Remove the has_domain_value edge for CDD."""
        attempt = 0
        while attempt < MAX_RETRIES:
            try:
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "add_drop_has_domain_value_edge initiated",
                            "received_input": cols,
                            "attempt": attempt + 1,
                        },
                        "after_data": {},
                    }
                )
                response = await timed_request(
                    "DELETE",
                    DROP_HAS_DOMAIN_VALUE_EDGE_URL,
                    headers={"x-user-email": "DVS"},
                    payload={"columns": cols},
                    logger=logger,
                )
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "post_terms response",
                            "received_input": response,
                        },
                        "after_data": {"response": response},
                    }
                )
                return response
            except Exception as e:
                attempt += 1
                if attempt >= MAX_RETRIES:
                    logger.error(f"Error deleting domain value edge after {MAX_RETRIES} attempts: {e}")
                    traceback.print_exc()
                    raise e
                logger.warning(f"Attempt {attempt} failed: {e}. Retrying...")
                await asyncio.sleep(RETRY_DELAY * 2**attempt)  # Exponential backoff

    async def sdvs_logic(self, bearer_token, schemas, email: str, logger) -> Dict:
        """Main service logic to handle the SDVS workflow."""
        try:
            start = time.time()
            logger.debug(
                {
                    "before_data": {
                        "service_name": constants.SDVS_GET,
                        "action_type": "sdvs_logic initiated",
                        "received_input": email,
                    },
                    "after_data": {},
                }
            )

            output = {}

            for schema_obj in schemas:
                catalog = validate_identifier_value(schema_obj["catalog_name"], "catalog_name")
                schema = validate_identifier_value(schema_obj["schema_name"], "schema_name")
                config = validate_identifier_value(schema_obj["config_name"], "config_name")

                if os.getenv("KEYVAULT_ENV") in ["TEST-", ""]:
                    microsoft_token = settings.databricks_access_token
                else:
                    microsoft_token = await exchange_token(bearer_token, email, "sdvs_validation_job", logger)

                domain_response = await self.fetch_sql_data_domain(
                    f"""select SK_DMN_ID, TABLE_NM, COLUMN_NM, COLUMN_TYPE, COLUMN_VALUE
                            from {catalog}.{schema}.attributedomains;""",
                    microsoft_token,
                    logger,
                    email,
                )

                ref_response = await self.fetch_sql_data(
                    f"""select TABLE_NM, COLUMN_NM, TYPE_NM as Type, TYPE_ACTION as Action
                                from {catalog}.{config}.attributedomaintypes;""",
                    microsoft_token,
                    logger,
                    email,
                )

                response = await self.fetch_sql_data(
                    f"""select * from {catalog}.{config}.schemametadata;""",
                    microsoft_token,
                    logger,
                    email,
                )

                data = response  # schemametadata
                type_ref = {}  # table_nm + column_nm: type
                action_ref = {}  # column_nm: action
                domain_ref = {}  # unique {column_nm: [domain_value1, domain_value2, ...], ...}

                for item in ref_response:  # attributedomaintypes
                    # item[0] is table name, item[1] is column name, item[2] is type, item[3] is action
                    type_ref[item[0] + item[1]] = item[2]
                    action_ref[item[1]] = item[3]

                for item in domain_response:  # attributedomains
                    # item[0] is SK_DMN_ID
                    # item[1] is TABLE_NM
                    # item[2] is COLUMN_NM
                    # item[3] is COLUMN_TYPE
                    # item[4] is COLUMN_VALUE
                    # item[5] is GLOSSARY_TERM
                    if action_ref.get(item[2]) and item[4] not in [None, "null"]:  # check if there is an action
                        if domain_ref.get(item[2]):
                            if item[4] not in domain_ref[item[2]]:
                                domain_ref[item[2]].append(item[4])
                        else:
                            domain_ref[item[2]] = [item[4]]

                # Function to convert 2D array to nested JSON
                def convert_to_json(data, type_ref, action_ref):
                    result = []
                    table_dict = {}

                    for row in data:
                        (
                            table_name,
                            column_name,
                            column_type,
                            key_type,
                            ref_table,
                            ref_column,
                            table_desc,
                            column_desc,
                        ) = row
                        domain_type = ""
                        if type_ref.get(table_name + column_name):
                            domain_type = type_ref[table_name + column_name]
                        action = ""
                        if action_ref.get(column_name):
                            action = action_ref[column_name]
                        domain_values = []
                        if domain_ref.get(column_name):
                            domain_values = domain_ref[column_name]
                        # If table_name not in the result, add it as a new entry
                        if table_name not in table_dict:
                            table_dict[table_name] = {
                                "table_name": table_name,
                                "table_description": table_desc,
                                "columns": [],
                            }

                        # Add column information to the columns list under the respective table
                        table_dict[table_name]["columns"].append(
                            {
                                "column_name": column_name,
                                "column_description": column_desc,
                                "column_type": column_type,
                                "ref_table": ref_table,
                                "ref_column": ref_column,
                                "domain_type": domain_type,
                                "action_ref": action,
                                "domain_values": domain_values,
                            }
                        )

                    # Convert table_dict values to list
                    result = list(table_dict.values())
                    return result

                # Convert and print the result in JSON format
                json_result = convert_to_json(data, type_ref, action_ref)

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

                # Function to pretty print the JSON data
                def format_json(json_data):
                    return json.dumps(json_data, indent=4, separators=(",", ": "))

                # Format and print the JSON data
                tables = format_json(json_result)
                action_ref = format_json(action_ref)
                types = type_ref.values()

                res = await self.update_table_column_schema(tables, action_ref, list(types), schema, logger, email)
                logger.info(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": f"sdvs_logic_schema_table_col completed for Schema {schema} ",
                            "received_input": email,
                        },
                        "after_data": res,
                    }
                )

                # sync domain values for domain types
                logger.info(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "sdvs_Insert_delete_domain_values Initiated",
                            "received_input": email,
                        },
                        "after_data": {
                            "response": """
                            'post_terms_response': 'success',
                            'update_terms_response': 'success',
                            'update_terms_response_for_delete': 'success',
                            'delete_terms_response': 'success'
                        """
                        },
                    }
                )

                response_data = domain_response  # attributedomains

                ref_table = ref_response  # attributedomaintypes

                # item[0] is table name, item[1] is column name, item[2] is type, item[3] is action
                ref_dict = {item[1]: item[3] for item in ref_table}
                # Create a list of domain values from attributedomains
                # item[0] is SK_DMN_ID
                # item[1] is TABLE_NM
                # item[2] is COLUMN_NM
                # item[3] is COLUMN_TYPE
                # item[4] is COLUMN_VALUE
                # item[5] is GLOSSARY_TERM
                # all domain values in a given schema
                domain_values_list = [str(row[4]) for row in response_data if ref_dict.get(row[2]) in ["C", "CD", "CDD"]]

                # passing domain values from databricks and checking if they are present in KG
                (
                    existing_terms_dict,
                    existing_terms_original_case,
                ) = await self.fetch_existing_terms(domain_values_list, logger, email)

                ref_type_dict = {item[1]: item[2] for item in ref_table}

                name_update_payload, update_payload, add_payload = [], [], []
                update_payload_dict, add_payload_dict = {}, {}

                # Processing logic for update and add payloads
                for row in response_data:
                    if ref_dict.get(row[2]) and ref_dict.get(row[2]) in [
                        "C",
                        "CD",
                        "CDD",
                    ]:
                        if existing_terms_dict.get(str(row[4]).lower()):
                            if ref_type_dict.get(row[2]) not in existing_terms_dict.get(str(row[4]).lower()).get("business_type"):
                                # This block updates existing terms in update_payload
                                curr_term = existing_terms_dict.get(str(row[4]).lower())  # already present in KG
                                curr_term["businessType"] = curr_term.get("business_type", [])
                                curr_type = str(ref_type_dict.get(row[2]))  # new type in Databricks
                                curr_id = curr_term.get("term")

                                if update_payload_dict.get(curr_term.get("term")):
                                    curr_term = update_payload_dict.get(curr_term.get("term"))

                                new_type = []
                                new_type.extend(curr_term["businessType"])
                                if curr_type.lower() not in [str(tp).lower() for tp in curr_term["businessType"]]:
                                    new_type.append(curr_type)
                                new_type = list(set(new_type))

                                curr_term_obj = {
                                    "term": str(row[4]),
                                    "documentType": curr_term.get("documentType"),
                                    "isPepProvided": True,
                                    "isReviewed": False,
                                    "description": curr_term.get("description"),
                                    "businessType": new_type,
                                    "synonyms": curr_term.get("synonyms"),
                                    "hidden": False,
                                    "status": curr_term.get("status"),
                                }
                                obj = {
                                    "glossary_id": curr_id,
                                    "glossary_document": curr_term_obj,
                                    "update_description_only": False,
                                }
                                update_payload.append(obj)
                                update_payload_dict[curr_id] = curr_term_obj

                            if str(row[4]) not in existing_terms_original_case:
                                curr_term = existing_terms_dict.get(str(row[4]).lower())
                                curr_id = curr_term.get("term")

                                curr_term_obj = {"term": str(row[4])}
                                obj = {
                                    "glossary_id": curr_id,
                                    "glossary_document": curr_term_obj,
                                    "update_description_only": False,
                                }
                                if obj not in name_update_payload:
                                    name_update_payload.append(obj)

                        else:  # this block creates new terms for add_payload
                            businessType = []

                            if add_payload_dict.get(str(row[4])):
                                businessType.extend(add_payload_dict.get(str(row[4])))

                            businessType.append(ref_type_dict.get(row[2]))

                            businessType = list(set(businessType))

                            obj = {
                                "term": str(row[4]),
                                "description": "",
                                "businessType": businessType,
                                "synonyms": [],
                                "isReviewed": False,
                                "isPepProvided": True,
                                "hidden": False,
                            }

                            add_payload.append(obj)

                            add_payload_dict[str(row[4])] = businessType

                unique_update_payload = self.remove_duplicates_by_term(update_payload, logger, "U")
                unique_add_payload = self.remove_duplicates_by_term(add_payload, logger)

                batch_size = 5

                # Process post terms
                add_batches = [unique_add_payload[i : i + batch_size] for i in range(0, len(unique_add_payload), batch_size)]
                for batch in add_batches:
                    await self.post_terms(batch, logger, email)

                # Process update terms
                update_batches = [unique_update_payload[i : i + batch_size] for i in range(0, len(unique_update_payload), batch_size)]
                for batch in update_batches:
                    await self.update_terms(batch, logger, email)

                for payload in name_update_payload:
                    await self.update_terms_name(payload, logger, email)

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
                type_list = []
                for row in ref_table:
                    sql_dict_type_value[str(row[2]).lower()] = sql_dict.get(row[1], [])
                    # create list of all the domain types in reftable
                    type_list.append(str(row[2]))

                # ADD THIS CHECK: Only proceed with terms_for_business_types request if type_list has items
                if type_list:
                    # Fetch terms by business type with retry logic for timeouts
                    max_retries = 3
                    retry_delay = 5  # seconds
                    terms_for_business_types_response = None

                    for attempt in range(max_retries):
                        try:
                            logger.info(f"Attempting to fetch terms for business types (attempt {attempt + 1}/{max_retries})")
                            # Use longer timeout (30 minutes) for this specific endpoint as it can be slow
                            terms_for_business_types_response = await timed_request(
                                "POST",
                                GET_TERMS_BY_TYPES_API_URL,
                                headers={"x-user-email": "DVS"},
                                payload={"business_types": list(type_list)},
                                logger=logger,
                                custom_timeout=30 * 60,  # 30 minutes timeout
                            )
                            break  # Success, exit retry loop
                        except (asyncio.TimeoutError, TimeoutError) as e:
                            logger.warning(f"Timeout error on attempt {attempt + 1}: {e}")
                            if attempt < max_retries - 1:
                                logger.info(f"Retrying in {retry_delay} seconds...")
                                await asyncio.sleep(retry_delay)
                                retry_delay *= 2  # Exponential backoff
                            else:
                                logger.error(f"All {max_retries} attempts failed due to timeout")
                                # Continue with empty response to avoid breaking the entire process
                                terms_for_business_types_response = [{}]
                        except Exception as e:
                            logger.error(f"Non-timeout error on attempt {attempt + 1}: {e}")
                            if attempt < max_retries - 1:
                                logger.info(f"Retrying in {retry_delay} seconds...")
                                await asyncio.sleep(retry_delay)
                                retry_delay *= 2
                            else:
                                logger.error(f"All {max_retries} attempts failed")
                                terms_for_business_types_response = [{}]

                    if terms_for_business_types_response and len(terms_for_business_types_response) > 0:
                        terms_for_business_types_response = terms_for_business_types_response[0]
                    else:
                        terms_for_business_types_response = {}

                    # Checking for deletion candidates
                    update_payload_for_delete = []
                    update_payload_dict_for_delete = {}
                    delete_payload = []

                    ref_dict1 = {str(item[2]).lower(): item[3] for item in ref_table}
                    for type in type_list:
                        if ref_dict1.get(type.lower()) in ["CDD"]:
                            terms_in_glossary = validate_response_data(terms_for_business_types_response, type, [])
                            type = type.lower()
                            terms_in_sql = [str(term).lower() for term in sql_dict_type_value.get(type, [])]
                            for curr_term in terms_in_glossary:
                                if curr_term.get("term").lower() not in terms_in_sql:
                                    # print('curr_term',curr_term)
                                    curr_id = curr_term.get("term")
                                    curr_name = curr_term.get("term")
                                    if update_payload_dict_for_delete.get(curr_term.get("term")):
                                        curr_term = update_payload_dict_for_delete.get(curr_term.get("term"))

                                    businessType = curr_term.get("businessType")
                                    if type in [str(tp).lower() for tp in businessType]:
                                        businessType = [item for item in businessType if item.lower() != type.lower()]

                                    if len(businessType):
                                        # create update payload
                                        curr_term_obj = {
                                            "term": curr_term.get("term"),
                                            "documentType": curr_term.get("documentType"),
                                            "isPepProvided": True,
                                            "isReviewed": False,
                                            "description": curr_term.get("description"),
                                            "businessType": businessType,
                                            "synonyms": curr_term.get("synonyms"),
                                            "hidden": False,
                                            "status": curr_term.get("status"),
                                        }
                                        obj = {
                                            "glossary_id": curr_id,
                                            "glossary_document": curr_term_obj,
                                            "update_description_only": False,
                                        }

                                        update_payload_for_delete.append(obj)
                                        update_payload_dict_for_delete[curr_id] = curr_term_obj

                                    else:
                                        if curr_term in update_payload_for_delete:
                                            update_payload_for_delete.remove(curr_term)
                                        delete_payload.append(curr_name)

                    # Removing duplicates for deletion updates
                    unique_update_payload_for_delete = self.remove_duplicates_by_term(update_payload_for_delete, logger, "D")

                    # Perform update operations for deletions
                    update_batches_for_delete = [unique_update_payload_for_delete[i : i + batch_size] for i in range(0, len(unique_update_payload_for_delete), batch_size)]
                    for batch in update_batches_for_delete:
                        await self.update_terms(batch, logger, email)

                    # Perform delete operations
                    for glossary_id in delete_payload:
                        await self.delete_terms(glossary_id, logger, email, schema)

                else:
                    logger.info(
                        {
                            "before_data": {
                                "service_name": constants.SDVS_GET,
                                "action_type": "No business types found for deletion processing",
                                "received_input": email,
                            },
                            "after_data": {"schema": schema},
                        }
                    )

                res = await self.update_domain_values_schema(tables, action_ref, list(types), schema, logger, email)
                logger.info(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": f"sdvs_domain_values Edge creation finished for Schema {schema} ",
                            "received_input": email,
                        },
                        "after_data": {},
                    }
                )

                logger.info(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": f"sdvs_logic finished for Schema {schema} ",
                            "received_input": email,
                        },
                        "after_data": {},
                    }
                )

                output[schema] = {
                    "post_terms_response": "success",
                    "update_terms_response": "success",
                    "update_terms_response_for_delete": "success",
                    "delete_terms_response": "success",
                }
            logger.info("Successfully completed svds job :", time.time() - start)
            return output

        except Exception as e:
            logger.error(f"Error in SDVS logic: {e}")
            raise

    async def validate_sdvs_job(self, schemas, bearer_token, email: str, logger) -> dict:
        """Validates if domain values from Databricks are synced with KG."""

        output = []
        start = time.time()

        def none_to_empty_str(d):
            return {k: ("" if v is None else v) for k, v in d.items()}

        try:
            if os.getenv("KEYVAULT_ENV") in ["TEST-", ""]:
                microsoft_token = settings.databricks_access_token
            else:
                microsoft_token = await exchange_token(bearer_token, email, "sdvs_validation_job", logger)

            kg_schemas = await self.get_schema(logger)

            for schema_obj in schemas:
                catalog = validate_identifier_value(schema_obj["catalog_name"], "catalog_name")
                schema = validate_identifier_value(schema_obj["schema_name"], "schema_name")
                config = validate_identifier_value(schema_obj["config_name"], "config_name")

                if schema not in kg_schemas["schemas"]:
                    raise ValueError(f"Schema {schema} not found in Knowledge Graph.")

                # Track mismatch flags
                domain_mismatch_found = False
                schema_mismatch_found = False

                # Initialize results
                domain_validation = []
                schema_validation = []

                # -------------------- DOMAIN VALIDATION --------------------
                domain_sql_query = f"SELECT TABLE_NM, COLUMN_NM, COLUMN_VALUE\nFROM {catalog}.{schema}.attributedomains;"

                domain_db_data = await self.fetch_sql_data_domain(domain_sql_query, microsoft_token, logger, email)

                # Get attributedomaintypes data to filter valid table-column combinations
                domain_types_sql_query = f"SELECT TABLE_NM, COLUMN_NM\nFROM {catalog}.{config}.attributedomaintypes;"

                domain_types_data = await self.fetch_sql_data_domain(domain_types_sql_query, microsoft_token, logger, email)

                # Create a set of valid table-column combinations
                valid_table_columns = set((row[0], row[1]) for row in domain_types_data)

                # Convert domain data and apply filtering
                # Only include table-column combinations in attributedomaintypes
                # Exclude hfm_pl_glbl_fct.UNIT values to match original behavior
                # Also exclude null, empty strings, and whitespace-only terms
                domain_db_data = [
                    {
                        "table": row[0],
                        "column": row[1],
                        "term": row[2],
                    }
                    for row in domain_db_data
                    if (row[0], row[1]) in valid_table_columns
                    and not (row[0] == "hfm_pl_glbl_fct" and row[1] == "UNIT")
                    and row[2] is not None
                    and str(row[2]).strip() != ""
                    and str(row[2]).lower() not in ["null", "none", ""]
                ]

                domain_kg_data = await self.fetch_from_kg(
                    schema=schema,
                    validation_type="domain",
                    logger=logger,
                    user_email=email,
                )

                domain_kg_data = [
                    {
                        "table": row["table"],
                        "column": row["column"],
                        "term": row["term"],
                    }
                    for row in domain_kg_data
                    if row["term"] is not None and str(row["term"]).strip() != "" and str(row["term"]).lower() not in ["null", "none", ""]
                ]

                domain_db_set = set((x["table"], x["column"], x["term"]) for x in domain_db_data)
                domain_kg_set = set((x["table"], x["column"], x["term"]) for x in domain_kg_data)

                domain_only_in_db = domain_db_set - domain_kg_set
                domain_only_in_kg = domain_kg_set - domain_db_set

                if domain_only_in_db or domain_only_in_kg:
                    domain_mismatch_found = True
                    domain_validation.append(
                        {
                            "schema": schema,
                            "only_in_db": [{"table": t, "column": c, "term": v} for (t, c, v) in domain_only_in_db],
                            "only_in_kg": [{"table": t, "column": c, "term": v} for (t, c, v) in domain_only_in_kg],
                        }
                    )

                # -------------------- SCHEMA VALIDATION --------------------
                schema_sql_query = f"SELECT * FROM {catalog}.{config}.schemametadata;"

                schema_db_data = await self.fetch_sql_data_domain(schema_sql_query, microsoft_token, logger, email)

                schema_headers = [
                    "table_name",
                    "column_name",
                    "column_type",
                    "key_type",
                    "ref_table",
                    "ref_column",
                    "table_desc",
                    "column_desc",
                ]

                schema_db_data = [dict(zip(schema_headers, row)) for row in schema_db_data]

                schema_kg_data = await self.fetch_from_kg(
                    schema=schema,
                    validation_type="schema",
                    logger=logger,
                    user_email=email,
                )

                schema_compare_keys = ["table_name", "column_name", "ref_table"]
                schema_db_dict = {}
                schema_kg_dict = {}

                for entry in schema_db_data:
                    key = (entry.get("table_name", ""), entry.get("column_name", ""))
                    value = {k: entry.get(k, "") for k in schema_compare_keys}
                    schema_db_dict[key] = none_to_empty_str(value)

                for entry in schema_kg_data:
                    key = (entry.get("table_name", ""), entry.get("column_name", ""))
                    value = {k: entry.get(k, "") for k in schema_compare_keys}
                    schema_kg_dict[key] = none_to_empty_str(value)

                all_keys = set(schema_db_dict.keys()).union(schema_kg_dict.keys())
                schema_differences = []

                for key in all_keys:
                    db_entry = schema_db_dict.get(key)
                    kg_entry = schema_kg_dict.get(key)

                    if db_entry and not kg_entry:
                        schema_differences.append({"type": "missing_in_kg", "entry": db_entry})
                    elif kg_entry and not db_entry:
                        schema_differences.append({"type": "missing_in_db", "entry": kg_entry})
                    elif db_entry != kg_entry:
                        schema_differences.append(
                            {
                                "type": "mismatch",
                                "key": key,
                                "db_entry": db_entry,
                                "kg_entry": kg_entry,
                            }
                        )

                if schema_differences:
                    schema_mismatch_found = True
                    schema_validation.append({"schema": config, "differences": schema_differences})

                output.append(
                    {
                        schema: {
                            "domain_validation": ("mismatch_found" if domain_mismatch_found else "success"),
                            "schema_validation": ("mismatch_found" if schema_mismatch_found else "success"),
                        },
                        "domain_validation": domain_validation,
                        "schema_validation": schema_validation,
                        "validation_summary": {
                            "total_domain_mismatches": len(domain_only_in_db) + len(domain_only_in_kg),
                            "domain_only_in_databricks": len(domain_only_in_db),
                            "domain_only_in_knowledge_graph": len(domain_only_in_kg),
                            "total_schema_differences": len(schema_differences),
                            "empty_foreign_keys_in_kg": len([d for d in schema_differences if d.get("type") == "mismatch" and not d.get("kg_entry", {}).get("ref_table")]),
                            "foreign_key_status": "missing_in_knowledge_graph"
                            if any(d.get("type") == "mismatch" and not d.get("kg_entry", {}).get("ref_table") for d in schema_differences)
                            else "synchronized",
                        },
                    }
                )
            logger.info("SDVS Job validation completed successfully, time lapsed:", time.time() - start)
            return output

        except Exception as e:
            logger.info("SDVS Job completed suvvessfully, time lapsed: ", time.time() - start)
            logger.error(f"Validation job failed: {e}")
            raise

    async def fetch_from_kg(self, schema: str, validation_type: str, logger, user_email: str) -> List[Dict]:
        max_retries = 3
        attempt = 0

        response_key = "domain_values" if validation_type == "domain" else "schema_data"

        while attempt < max_retries:
            try:
                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": "fetch_from_kg initiated",
                            "received_input": {"validation_type": validation_type},
                        },
                        "after_data": {},
                    }
                )

                safe_schema = quote(validate_identifier_value(schema, "schema_name"), safe="")
                kg_response = await timed_request(
                    "GET",
                    KNOWLEDGE_GRAPH_HOST + f"/api/v2/sdvs/{safe_schema}/validation",
                    params={"validation_type": validation_type},
                    payload={"user_id": user_email},
                    headers={"x-user-email": "DVS"},
                    logger=logger,
                )

                logger.debug(
                    {
                        "before_data": {
                            "service_name": constants.SDVS_GET,
                            "action_type": constants.SDVS_VALIDATE_GET,
                            "received_input": {"validation_type": validation_type},
                        },
                        "after_data": {"response": validate_response_data(kg_response, response_key, [])},
                    }
                )
                return validate_response_data(kg_response, response_key, [])

            except Exception as e:
                attempt += 1
                if attempt >= max_retries:
                    logger.error(
                        {
                            "before_data": {
                                "service_name": constants.SDVS_GET,
                                "action_type": constants.SDVS_VALIDATE_GET,
                                "received_input": {"validation_type": validation_type},
                            },
                            "after_data": {"error": str(e)},
                        }
                    )
                    raise e
                else:
                    logger.info(
                        {
                            "before_data": {
                                "service_name": constants.SDVS_GET,
                                "action_type": constants.SDVS_VALIDATE_GET,
                                "received_input": {"validation_type": validation_type},
                            },
                            "after_data": {"attempt": attempt},
                        }
                    )
                    await asyncio.sleep(2)
