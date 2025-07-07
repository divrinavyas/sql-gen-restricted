import asyncio
import json
import os
import string
import time
import traceback
import uuid
from enum import Enum

import aiohttp
import pandas as pd

from app.models.query import QueryPayload
from app.services import get_ssl_context
from app.services.backend_call_evaluator import (BackendCallEvaluator,
                                                 process_previous_messages)
from app.services.chat_history import ChatHistoryManager
from app.services.knowledge_graph_service import KnowledgeGraphService
from app.services.query_llama import PepXLlama
from app.services.universal_data_analyzer import UniversalDataAnalyzer
from app.utils.filter_non_dominant_volume_units import filter_by_dominant_unit
from app.utils.json_response_formatter import (
    format_json_response, sanitize_and_parse_json_response)
from app.utils.keyvault_secrets import get_settings
from app.utils.markdown_utils import df_to_markdown, glossary_to_markdown
from app.utils.scaling import (Scale, apply_scaling, format_large_number,
                               get_scale_from_glossary)

settings = get_settings()
BACKEND_API_URL = settings.qa_backend_hostname + "/api/v2/process_query"
SQL_EXEC_API_URL = settings.sql_exec_hostname + "/api/v2/query"
WAREHOUSE_STATE_POLL_API = settings.sql_exec_hostname + "/api/get_warehouse_state"
WAREHOUSE_START_API = settings.sql_exec_hostname + "/api/start_warehouse"


async def exchange_token(bearer_token: str, user_id: str, conversation_id: str, logger):
    """
    Exchanges an Okta bearer token for a Microsoft token using the SQL-Exec service.

    Args:
        bearer_token: The Okta token to exchange
        user_id: The user ID for the token exchange
        conversation_id: The conversation ID for tracking purposes
        logger: Logger instance for logging

    Returns:
        str: The Microsoft token for Databricks authentication
    """
    try:
        logger.info("Initiating token exchange with SQL-Exec service")
        sql_exec_host = settings.sql_exec_hostname
        exchange_token_url = f"{sql_exec_host}/api/v1/exchange_token"

        payload = {
            "okta_token": bearer_token,
            "user_id": user_id,
            "conversation_id": conversation_id,
        }

        ssl_context = get_ssl_context()

        async with aiohttp.ClientSession() as session:
            async with session.post(
                exchange_token_url, json=payload, ssl=ssl_context
            ) as response:
                if response.status != 200:
                    logger.error(f"Token exchange failed with status {response.status}")
                    error_detail = await response.text()
                    logger.error(f"Error details: {error_detail}")
                    return None

                response_data = await response.json()
                microsoft_token = response_data.get("microsoft_token", "")
                logger.info("Token exchange completed successfully")
                return microsoft_token
    except Exception as e:
        logger.error(f"Error during token exchange: {str(e)}")
        logger.error(traceback.format_exc())
        return None


async def get_warehouse_state():
    ssl_context = get_ssl_context()
    async with aiohttp.ClientSession() as session:
        async with session.get(WAREHOUSE_STATE_POLL_API, ssl=ssl_context) as response:
            result = await response.json()
            if result["code"] == 200:
                return result["data"]


async def start_warehouse():
    ssl_context = get_ssl_context()
    async with aiohttp.ClientSession() as session:
        async with session.get(WAREHOUSE_START_API, ssl=ssl_context) as response:
            result = await response.json()
            if result["code"] == 200:
                return {"state": "success", "message": result["message"]}
            else:
                return {"state": "failed", "message": result["message"]}


async def process_sql_query(query_object, user_id, conversation_id, auth_token, logger):
    """Process individual SQL queries concurrently with error handling."""
    question = query_object.get("subquery")
    sql = query_object.get("sql")
    label = query_object.get("label")
    processed_output = None
    sql_outputs = []
    sql_time = 0
    try:
        # Time only the actual SQL execution
        sql_start_time = time.time()
        logger.info(
            f"SQL Execution started at {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(sql_start_time))}"
        )
        sql_response = await timed_request(
            method="POST",
            url=SQL_EXEC_API_URL,
            payload={
                "sql_query": sql,
                "conversation_id": conversation_id,
                "user_id": user_id,
                "is_sdvs": False,
            },
            headers={"x-authorization-token": auth_token},
            logger=logger,
        )
        sql_time = time.time() - sql_start_time
        logger.info(
            f"SQL Execution completed at {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(time.time()))}. Time taken: {sql_time:.4f}s"
        )

        # Check if the response indicates an error
        if ("error" in sql_response and sql_response["error"] is not None) or (
            "code" in sql_response and sql_response["code"] != 200
        ):
            raise Exception(
                f"SQL execution failed: {sql_response.get('error', 'Unknown error')}"
            )

        response_data = sql_response.get("data", [])

        # Load the records JSON as a pandas DataFrame
        processed_output = pd.DataFrame(response_data)

        # Check if the DataFrame is empty (no data returned)
        if processed_output.empty or len(response_data) == 0:
            logger.warning(f"SQL query returned no data: {sql}")
            sql_outputs.append(
                {
                    "user_query": question,
                    "sql_query": sql,
                    "sql_query_label": label,
                    "response": processed_output,
                    "assumptions": query_object.get("assumptions"),
                    "status": "success",
                    "is_empty": True,
                }
            )
        else:
            sql_outputs.append(
                {
                    "user_query": question,
                    "sql_query": sql,
                    "sql_query_label": label,
                    "response": processed_output,
                    "assumptions": query_object.get("assumptions"),
                    "status": "success",
                    "is_empty": False,
                }
            )

    except Exception as e:
        logger.error(f"Failed to execute SQL query: {sql}. Error: {str(e)}")
        sql_outputs.append(
            {
                "user_query": question,
                "sql_query": sql,
                "sql_query_label": label,
                "response": None,
                "assumptions": query_object.get("assumptions"),
                "status": "failed",
                "error": str(e),
            }
        )
    return sql_outputs, sql_time


async def timed_request(
    method, url, headers=None, payload=None, params=None, logger=None
):
    ssl_context = get_ssl_context()

    async with aiohttp.ClientSession() as session:
        async with session.request(
            method, url, headers=headers, json=payload, params=params, ssl=ssl_context
        ) as response:
            if response.status == 200:
                response_json = await response.json()
                logger.info(f"Response received from service: {url}")
                return response_json

            # Handle error
            status_code = response.status
            tb = ""
            message = ""
            try:
                response_json = await response.json()
                status_code = response_json.get("status_code", status_code)
                detail = response_json.get("detail")
                if isinstance(detail, dict):
                    message = detail.get("message", str(response_json))
                    tb = detail.get("traceback", "")
                else:
                    message = response_json.get("message", str(response_json))
            except Exception:
                message = await response.text()

            raise Exception(status_code, message, tb)


async def execute_query_logic(
    payload: QueryPayload, auth_token: str, user_email: str, logger
):
    backend_headers = {"x-authorization-token": auth_token, "x-user-email": user_email}

    try:
        chat_history = ChatHistoryManager(
            userid=user_email,
            conversation_id=payload.conversation_id,
            chat_title=payload.chat_title,
            logger=logger,
        )

        backend_call_eval = BackendCallEvaluator()

        (
            is_backend_call_needed,
            rephrased_query,
            context_bundle,
        ) = await backend_call_eval.evaluate(
            logger=logger,
            payload=payload,
            auth_token=auth_token,
            chat_history_instance=chat_history,
        )
		

        # persist user message
        persist_response = await chat_history.persist(
            role="user",
            message_id=payload.message_id,
            content={
                "user_query": payload.query,
                "rephrased_query": rephrased_query,
            },
            schema_name=payload.schema_name,
        )
        time_elapsed_token_exchange = 0
        follow_up = False
        microsoft_token = None
        group_calculations_results = {}
        if is_backend_call_needed:
            backend_response, backend_time = await fetch_backend_response(
                payload, backend_headers, logger
            )
            logger.debug(
                f"execute_query_logic completed in {backend_time} - backend_response is: {backend_response}"
            )

            # Check if this is an ambiguity clarification response - no further processing needed
            response_type = backend_response.get("data", {}).get("response_type", "")
            if response_type == "ambiguity_clarification":
                logger.info(
                    "Ambiguity clarification response detected - returning without processing"
                )

                # Create basic exec_time structure
                exec_time = backend_response.get("data", {}).get("exec_time", {})
                exec_time.update(
                    {
                        "total_backend_time": backend_time,
                        "sql_exec_time": 0,
                        "summary_api_time": 0,
                        "summary_sort_api_time": 0,
                        "token_exchange_time": 0,
                    }
                )

                # persist assistant message for ambiguity clarification
                await chat_history.persist(
                    role="assistant",
                    message_id=backend_response.get("data").get("message_id"),
                    content={
                        "backend_response": backend_response.get("data"),
                        "response_type": "ambiguity_clarification",
                    },
                    schema_name=payload.schema_name,
                )

                return build_response(backend_response, [], {}, exec_time)

            narrative_summary = False
            # Only get narrative_summary from backend_response if show_summary is True
            if payload.show_summary:
                narrative_summary = backend_response.get("data", {}).get(
                    "narrative_summary", ""
                )
                logger.debug(f"Narrative summary: {narrative_summary}")

            sql_response = backend_response.get("data", {}).get("sql_query", {})
            if sql_response and sql_response.get("code", 200) == 200:
                # Exchange the bearer token for a Microsoft token only if there's a SQL response
                logger.info(f"{[user_email]} - Exchanging token for Microsoft token")
                start = time.time()
                if (
                    os.getenv("KEYVAULT_ENV") not in ["TEST-", ""]
                ) or payload.is_test_suite:
                    microsoft_token = await exchange_token(
                        auth_token, user_email, payload.conversation_id, logger
                    )
                else:
                    microsoft_token = settings.databricks_access_token
                time_elapsed_token_exchange = time.time() - start
                logger.info(
                    f"{[user_email]} - token exchange completed. Time lapsed {time_elapsed_token_exchange:.2f}s"
                )
                # Check if token exchange failed
                if microsoft_token is None:
                    logger.error(
                        "Token exchange failed, cannot proceed with data retrieval"
                    )
                    # Create error response for token exchange failure that matches QAResponse structure
                    response = {
                        "status": "success",
                        "data": {
                            "message_id": payload.message_id,
                            "question": payload.query,  # Required field
                            "framed_question": payload.query,
                            "intent": "authentication_error",
                            "answer": "I apologize, but I'm currently unable to access the database due to authentication issues. Please try again later or contact support if the problem persists.",
                            "glossary": [],
                            "dashboards": [],
                            "total_dashboards": 0,
                            "exec_time": backend_response.get("data", {}).get(
                                "exec_time", {}
                            ),
                            "error": "Token exchange failed",
                        },
                    }
                    exec_time = backend_response.get("data", {}).get("exec_time", {})
                    exec_time.update(
                        {
                            "total_backend_time": backend_time,
                            "sql_exec_time": 0,
                            "summary_api_time": 0,
                            "summary_sort_api_time": 0,
                            "token_exchange_time": time_elapsed_token_exchange,
                        }
                    )

                    # persist assistant message with error
                    await chat_history.persist(
                        role="assistant",
                        message_id=payload.message_id,
                        content={
                            "backend_response": backend_response.get("data"),
                            "error": "Token exchange failed",
                        },
                        schema_name=payload.schema_name,
                    )

                    return build_response(response, [], {}, exec_time)

            group_results, sql_time_total, llm_time_total = await process_groups(
                backend_response=backend_response,
                user_id=user_email,
                conversation_id=payload.conversation_id,
                sql_auth_token=microsoft_token,
                llm_auth_token=auth_token,
                logger=logger,
            )

            # Continue processing even if group_results is empty - let generate_summary_response handle it
            if not group_results:
                logger.warning(
                    "No groups returned from process_groups, but continuing with summary generation"
                )
                # Create empty groups_info for summary generation
                groups_info = []
                sql_outputs = []
            else:
                # Collect all sql_outputs and calculations_results from the groups
                sql_outputs = []
                groups_info = []
            narrative_summary_group_prompt = []
            narrative_summary_group_prompt_idx = 1
            all_non_empty_group_calculation_results = []
            glossary = backend_response.get("data", {}).get("glossary", [])
            logger.debug(f"group_results: {group_results}")
            for (
                group_label,
                group_sql_outputs,
                group_calculations_results,
            ) in group_results:
                # Check if we have actual data in the group_sql_outputs
                has_data = False
                if group_sql_outputs:
                    for sql_output in group_sql_outputs:
                        if (
                            sql_output.get("status") == "success"
                            and sql_output.get("response") is not None
                            and not sql_output.get("is_empty", False)
                            and isinstance(sql_output.get("response"), pd.DataFrame)
                            and not sql_output.get("response").empty
                        ):
                            has_data = True
                            break

                # Always include groups in sql_outputs for tracking, but mark empty ones
                if group_sql_outputs:
                    sql_outputs.append(
                        {"group_label": group_label, "queries": group_sql_outputs}
                    )
                    # Group sql_outputs under the sub_master query
                    groups_info.append(
                        {
                            "group_label": group_label,
                            "queries": group_sql_outputs,
                            "calculation_result": group_calculations_results,
                        }
                    )
                    if group_calculations_results:
                        all_non_empty_group_calculation_results.append(
                            f"Original_data:\n {group_calculations_results['original_data']}\n\nSuggested Mathematical Operation:{group_calculations_results['mathematical_analysis']['suggested_expression']}\n\nResult of Calculations:\n{group_calculations_results['mathematical_analysis']['calculations']['custom_expression']}"
                        )
                    if (
                        not group_calculations_results
                        or (
                            isinstance(group_calculations_results, dict)
                            and len(group_calculations_results.keys()) == 0
                        )
                        or (
                            isinstance(group_calculations_results, list)
                            and len(group_calculations_results) == 0
                        )
                    ):  # No calculations results
                        sub_query_temp = group_sql_outputs[0]["user_query"]

                        # Check if the query returned empty data
                        is_empty = group_sql_outputs[0].get("is_empty", False)
                        if is_empty:
                            sub_query_result_temp = "No data found for this query."
                        else:
                            sub_query_result_temp = group_sql_outputs[0]["response"]
                            sub_query_result_temp = apply_scaling(
                                sub_query_result_temp, glossary
                            )
                            sub_query_result_temp = df_to_markdown(
                                sub_query_result_temp
                            )

                        narrative_summary_group_prompt.append(
                            f"\n\nSub query {narrative_summary_group_prompt_idx}: {sub_query_temp}\n\nResult of Sub query {narrative_summary_group_prompt_idx}:\n{sub_query_result_temp}"
                        )
                        narrative_summary_group_prompt_idx += 1
                    else:  # Calculations results are present
                        if isinstance(group_calculations_results, dict):
                            sub_query_temp = group_calculations_results.get(
                                "interpretation", ""
                            )
                            sub_query_result_temp = (
                                group_calculations_results.get(
                                    "mathematical_analysis", {}
                                )
                                .get("calculations", {})
                                .get("custom_expression", "")
                            )

                            # Handle different types of calculation results
                            if (
                                sub_query_result_temp
                                and sub_query_result_temp
                                != "No data available for calculations"
                            ):
                                try:
                                    # If it's already a list/dict that can be converted to DataFrame
                                    if isinstance(sub_query_result_temp, (list, dict)):
                                        if isinstance(sub_query_result_temp, dict):
                                            # Convert dict to single-row DataFrame
                                            sub_query_result_temp = pd.DataFrame(
                                                [sub_query_result_temp]
                                            )
                                        else:
                                            # Assume it's a list of records
                                            sub_query_result_temp = pd.DataFrame(
                                                sub_query_result_temp
                                            )
                                    else:
                                        # For strings or other types, create a simple DataFrame
                                        sub_query_result_temp = pd.DataFrame(
                                            {"Result": [str(sub_query_result_temp)]}
                                        )

                                    sub_query_result_temp = apply_scaling(
                                        sub_query_result_temp, glossary
                                    )
                                    sub_query_result_temp = df_to_markdown(
                                        sub_query_result_temp
                                    )
                                except Exception as e:
                                    logger.warning(
                                        f"Could not convert calculation result to DataFrame: {e}. Using string representation."
                                    )
                                    sub_query_result_temp = str(sub_query_result_temp)
                            elif (
                                sub_query_result_temp
                                == "No data available for calculations"
                            ):
                                sub_query_result_temp = (
                                    "No data found for this calculation."
                                )
                            else:
                                sub_query_result_temp = (
                                    "No calculation result available"
                                )
                            narrative_summary_group_prompt.append(
                                f"\n\nSub query {narrative_summary_group_prompt_idx}: {sub_query_temp}\n\nResult of Sub query {narrative_summary_group_prompt_idx}:\n{sub_query_result_temp}"
                            )
                            narrative_summary_group_prompt_idx += 1

        else:
            narrative_summary_group_prompt = []  # To prevent error in narrative summary
            all_non_empty_group_calculation_results = []

            follow_up = True
            (
                backend_response,
                groups_info,
                narrative_summary,
                sql_outputs,
                group_calculations_results,
            ) = await process_previous_messages(
                auth_token=auth_token,
                query=payload.query,
                rephrased_query=rephrased_query,
                context_bundle=context_bundle,
                logger=logger,
            )
            if group_calculations_results:
                scale = get_scale_from_glossary(
                    backend_response.get("data", {}).get("glossary")
                ) or 'Millions'
                custom_exp = group_calculations_results['mathematical_analysis']['calculations']['custom_expression']
                updated_items = []
                for item in custom_exp:
                    updated_item = {}
                    for k, v in item.items():
                        if isinstance(v, (int, float)):
                            updated_item[k] = format_large_number(v, scale)
                        else:
                            updated_item[k] = v
                    updated_items.append(updated_item)

                # Convert list of dicts to string and store it
                scaled_custom_expression = json.dumps(updated_items)
                try:
                    all_non_empty_group_calculation_results.append(
                        f"Original_data:\n {group_calculations_results['original_data']}\n\nSuggested Mathematical Operation:{group_calculations_results['mathematical_analysis']['suggested_expression']}\n\nResult of Calculations:\n{scaled_custom_expression}"
                    )
                except Exception as e:
                    all_non_empty_group_calculation_results.append(
                        f"Original_data:\n {group_calculations_results['original_data']}"
                    )

        if isinstance(all_non_empty_group_calculation_results, list):
            all_non_empty_group_calculation_results = "\n\n".join(
                all_non_empty_group_calculation_results
            )
        narrative_summary_group_prompt = "\n\n---\n\n".join(
            narrative_summary_group_prompt
        )
        summary_response, summary_time = await generate_summary_response(
            payload,
            auth_token,
            backend_response,
            groups_info,
            logger,
            user_email,
            narrative_summary,
            sql_outputs,
            all_non_empty_group_calculation_results,
            narrative_summary_group_prompt,
            follow_up,
        )
        logger.debug("generated summary response")

        # Add LLM time to summary time since it's part of the summary generation process
        sql_time_total = locals().get("sql_time_total", 0)
        llm_time_total = locals().get("llm_time_total", 0)
        backend_time = locals().get("backend_time", 0)

        total_summary_time = summary_time + llm_time_total
        logger.debug(f"SQL execution time: {sql_time_total:.4f}s")
        logger.debug(f"LLM calculation time: {llm_time_total:.4f}s")
        logger.debug(f"Summary generation time: {summary_time:.4f}s")
        logger.debug(f"Total summary time (with LLM): {total_summary_time:.4f}s")

        exec_time = backend_response.get("data").get("exec_time", {})
        exec_time.update(
            {
                "total_backend_time": backend_time,
                "sql_exec_time": sql_time_total,
                "summary_api_time": total_summary_time,  # Include LLM time from calculations
                "summary_sort_api_time": 0,
                "token_exchange_time": time_elapsed_token_exchange,
            }
        )

        # persist assistant message
        persist_response = await chat_history.persist(
            role="assistant",
            message_id=backend_response.get("data").get("message_id"),
            content={
                "backend_response": backend_response.get("data"),
                "summary_response": summary_response.get(
                    "json_response", summary_response.get("response", "")
                ),
                "groups_info": chat_history.serialize_group_info(groups_info),
                "narrative_summary": narrative_summary,
                "sql_outputs": chat_history.serialize_group_info(sql_outputs),
                "group_calculations_results": group_calculations_results,
            },
            schema_name=payload.schema_name,
        )

        logger.debug(f"persist_response: {persist_response}")

        return build_response(
            backend_response, sql_outputs, summary_response, exec_time
        )
    except Exception:
        raise


async def fetch_backend_response(payload: QueryPayload, backend_headers: dict, logger):
    start_time = time.time()
    backend_response = await timed_request(
        "POST",
        BACKEND_API_URL,
        headers=backend_headers,
        payload=payload.__dict__,
        logger=logger,
    )
    backend_time = time.time() - start_time
    return backend_response.get("response"), backend_time


async def process_groups(
    backend_response, user_id, conversation_id, sql_auth_token, llm_auth_token, logger
):
    sql_response = backend_response.get("data", {}).get("sql_query", {})
    user_question = backend_response.get("data", {}).get("framed_question", "")
    if not sql_response or sql_response.get("code", 200) != 200:
        return [], 0, 0

    sql_queries_groups = sql_response.get("response", {})
    sql_time_total = 0
    llm_time_total = 0

    tasks = []
    task_to_label = {}
    # Collect groups that need calculation only (no data retrieval)
    false_groups = []

    for group_label, group_info in sql_queries_groups.items():
        status = group_info.get("status", 500)
        needs_data = group_info.get("needs_data_retrieval", True)

        if status == 200 and needs_data:
            task = asyncio.create_task(
                process_group(
                    group_info,
                    user_id,
                    conversation_id,
                    sql_auth_token,
                    llm_auth_token,
                    logger,
                )
            )
            task_to_label[task] = group_label
            tasks.append(task)
        elif not needs_data:
            false_groups.append(
                {
                    "label": group_label,
                    "info": group_info,
                    "calculation_expr": group_info.get("calculation"),
                }
            )

    if not tasks and not false_groups:
        return [], 0, 0  # Return empty list instead of empty dict

    results = await asyncio.gather(*tasks, return_exceptions=True)

    labeled_results = {
        task_to_label[task]: result for task, result in zip(tasks, results)
    }

    processed_results = []
    calculation_inputs = []

    # Process "true" group results
    for group_label, result in labeled_results.items():
        if isinstance(result, Exception):
            logger.error(f"Error processing group '{group_label}': {result}")
            traceback.print_exc()
            processed_results.append((group_label, [], []))
            continue

        sql_outputs, calc_results, sql_time, llm_time = result
        processed_results.append((group_label, sql_outputs, calc_results))

        sql_time_total += sql_time
        llm_time_total += llm_time

        # Save results for use by false groups
        calculation_inputs.append(
            {"group_label": group_label, "calculation_result": calc_results}
        )

    # Process each "false" group separately
    for false_group in false_groups:
        prompt_lines = []
        dataframes = dict()
        dataframe_idx = 1
        for item in calculation_inputs:
            result = item["calculation_result"]
            value = None

            try:
                value = result["mathematical_analysis"]["calculations"][
                    "custom_expression"
                ]
                # Only create DataFrame if value is a valid data structure
                if isinstance(value, (list, dict)) and value:
                    dataframes[f"df_{dataframe_idx}"] = pd.DataFrame(value)
                    dataframe_idx += 1
                elif isinstance(value, str):
                    # Log that we're skipping DataFrame creation for string values
                    logger.debug(
                        f"Skipping DataFrame creation for string value: {value}"
                    )
            except (KeyError, IndexError, TypeError):
                pass

            prompt_lines.append(
                f"### group: {item['group_label']}\n- calculation_result: {value}"
            )

        data_prompt = "\n\n".join(prompt_lines)

        data_prompt += (
            f"\n\n{'-' * 50}\n"
            f"**Suggested Calculation Expression:**\n{false_group['calculation_expr']}\n\n"
            f"Here, `cal1`, `cal2`, etc., refer to the results from the groups above — "
            f"i.e., `cal1` is the result from group 1, `cal2` from group 2, and so on.\n"
            f'The goal is to answer the following question: "{user_question}".\n'
            f"The groups listed above contain the intermediate values required to perform this calculation."
        )

        false_group_result, false_group_llm_time = await process_calculations_for_group(
            llm_auth_token, data_prompt, logger, dataframes, group_level=True
        )

        llm_time_total += false_group_llm_time

        processed_results.append((false_group["label"], [], false_group_result))
    return processed_results, sql_time_total, llm_time_total


async def process_group(
    group_obj, user_id, conversation_id, sql_auth_token, llm_auth_token, logger
):
    sql_queries = group_obj.get("sql_response", [])
    calculation_expressions = group_obj.get("calculation")
    calculation_expressions = [
        e.strip() for e in calculation_expressions if isinstance(e, str) and e.strip()
    ]
    volume_flag = False
    volume_subquery_label = ""
    if calculation_expressions:
        for query_obj in sql_queries:
            if query_obj.get("metric_category", "").lower() == "volume":
                volume_flag = True
                volume_subquery_label = query_obj.get("label")
                break
    sql_outputs = []
    calculations_results = {}
    sql_time_total = 0  # Initialize SQL time accumulator
    llm_time_total = 0  # Initialize LLM time accumulator
    # Process SQL queries in parallel with error handling
    sql_tasks = [
        process_sql_query(query_obj, user_id, conversation_id, sql_auth_token, logger)
        for query_obj in sql_queries
        if query_obj.get("type") == "sql"
    ]

    logger.debug(
        f"SQL queries: {[{k: v for k, v in s.items() if k != 'filled_in_prompt'} for s in sql_queries if s.get('type') == 'sql']}"
    )
    # Gather results without raising exceptions immediately
    sql_results = await asyncio.gather(*sql_tasks, return_exceptions=True)
    logger.debug(f"SQL results: {sql_results}")

    # Process the results, handling any exceptions
    for result in sql_results:
        if isinstance(result, Exception):
            logger.error(f"Error processing SQL query: {result}")
            continue
        outputs, sql_time = result
        sql_outputs.extend(outputs)
        sql_time_total += sql_time  # Accumulate SQL time from each query

    # Only dominant volume units should be passed to calculations
    if calculation_expressions and volume_flag:
        for sql_output in sql_outputs:
            if sql_output.get("sql_query_label") == volume_subquery_label:
                df = sql_output.get("response")
                # Only apply filter if DataFrame is not empty and has data
                if df is not None and isinstance(df, pd.DataFrame) and not df.empty:
                    try:
                        df = filter_by_dominant_unit(df, logger)
                        sql_output["response"] = df
                    except Exception as e:
                        logger.warning(
                            f"Could not apply volume unit filter: {e}. Using original data."
                        )
                else:
                    logger.warning(
                        f"Skipping volume filter for empty DataFrame in label {volume_subquery_label}"
                    )

    if calculation_expressions:
        try:
            prompt_parts = []
            dataframes = dict()
            df_idx = 1
            has_actual_data = False

            for sql in sql_outputs:
                if sql.get("status") == "success" and sql.get("response") is not None:
                    label = sql.get("sql_query_label")
                    question = sql.get("user_query")
                    response_values = sql["response"]

                    # Check if this query has actual data
                    is_empty = sql.get("is_empty", False)
                    if (
                        not is_empty
                        and isinstance(response_values, pd.DataFrame)
                        and not response_values.empty
                    ):
                        has_actual_data = True
                        dataframes[f"df_{str(df_idx)}"] = response_values
                        df_idx += 1
                        response_md = df_to_markdown(response_values)
                    else:
                        # Handle empty data case
                        response_md = "No data found for this query."

                    prompt_parts.append(
                        f"### query_label: {label}\n"
                        f"- sub_query: {question}\n"
                        f"- answer (as table):\n{response_md}\n"
                    )

            if len(prompt_parts):
                data = "\n".join(prompt_parts)
                data = (
                    data
                    + f"\n reference calculation expression: {calculation_expressions}"
                )

                # Only perform calculations if we have actual data
                if has_actual_data:
                    (
                        calculations_results,
                        group_llm_time,
                    ) = await process_calculations_for_group(
                        llm_auth_token, data, logger, dataframes
                    )
                    llm_time_total += group_llm_time  # Accumulate LLM time
                else:
                    logger.warning(
                        "All queries returned empty data - creating empty calculations result"
                    )
                    calculations_results = {
                        "mathematical_analysis": {
                            "suggested_expression": calculation_expressions,
                            "calculations": {
                                "custom_expression": "No data available for calculations"
                            },
                        },
                        "original_data": "No data found in any of the sub-queries",
                        "interpretation": "Unable to perform calculations due to lack of data",
                    }
            else:
                logger.warning(
                    "Skipping calculations for group - no valid data available"
                )
        except Exception as e:
            logger.error(f"Error processing calculations: {e}")
            calculations_results = {}
    return (
        sql_outputs,
        calculations_results,
        sql_time_total,
        llm_time_total,
    )


async def process_calculations_for_group(
    auth_token, data, logger, dataframes, group_level=False
):
    analyzer = UniversalDataAnalyzer(logger)
    calculations_results = {}
    llm_time = 0  # Initialize LLM time

    try:
        # Start timing LLM operations
        llm_start_time = time.time()

        # Process calculations in parallel
        calculations_results = await analyzer.analyze_data(
            auth_token, data, dataframes, group_level
        )
        # Calculate LLM processing time
        llm_time = time.time() - llm_start_time
    except Exception as e:
        logger.error(f"Error processing calculations: {e}")

    return calculations_results, llm_time


async def generate_summary_response(
    payload: QueryPayload,
    auth_token: str,
    backend_response: dict,
    groups_info: list,
    logger,
    user_id: str,
    narrative_summary: bool = False,
    sql_outputs_section=None,
    calculation_section=None,
    narrative_summary_group_prompt=None,
    follow_up=False,
):
    if not groups_info:
        logger.warning(
            "No groups_info provided, but continuing with summary generation for empty data case"
        )
        # Continue with empty data - let the LLM handle the "no data" response

    start_time = time.time()
    glossary = backend_response.get("data", {}).get("glossary", [])
    group_info = generate_group_info(
        groups_info or [], glossary, narrative_summary, logger
    )

    # Remove SQL Queries for narrative summary queries
    if narrative_summary:
        for sql_output_section in sql_outputs_section:
            queries = sql_output_section.get("queries", [])
            sql_output_section["queries"] = [
                {k: v for k, v in query.items() if k != "sql_query"}
                for query in queries
            ]

    response_prefix = generate_response_prefix(
        payload.query, backend_response.get("data", {}).get("framed_question", "")
    )
    prompt = create_summary_prompt(
        payload,
        backend_response,
        group_info,
        response_prefix,
        narrative_summary,
        user_id,
        sql_outputs_section,
        calculation_section,
        narrative_summary_group_prompt,
        follow_up,
    )
    logger.debug(f"Final Summary Prompt for LLM: \n{prompt}")
    llama = PepXLlama(
        bearer_token=auth_token,
        max_token=500,
        temperature=0.5,
        top_n=1,
        logger=logger,
    )
    summary_response = await llama.invoke(prompt)
    summary_time = time.time() - start_time

    logger.debug(f"Summary response from LLM: {summary_response.get('response', '')}")
    llm_text_response = summary_response.get("response", "")

    # Parse and sanitize the LLM response
    parsed_json, parse_success = sanitize_and_parse_json_response(
        llm_text_response, logger
    )
    logger.debug(f"sanitized Response: {parsed_json}")

    if parse_success:
        # Format all fields to ensure proper markdown formatting
        formatted_json = format_json_response(parsed_json, logger)
        formatted_json["glossary"] = glossary_to_markdown(glossary)
        logger.debug(f"Formatted Response: {formatted_json}")

        # Ensure sorting order is maintained in the answer
        if "answer" in formatted_json:
            time_related_keywords = ["day", "month", "period", "year", "quarter"]
            is_time_related = any(
                keyword in formatted_json["answer"].lower()
                for keyword in time_related_keywords
            )

            if not is_time_related:
                lines = formatted_json["answer"].split("\n")
                sections = []  # Will hold sections of text + tables
                current_section = []  # Current section accumulator
                current_table = []  # Current table accumulator
                in_table = False
                is_header = False
                is_separator = False
                table_context = ""  # Store text leading to a table for context

                # First pass: split content into sections of text and tables, preserving context
                for i, line in enumerate(lines):
                    if line.strip().startswith("|") and line.strip().endswith("|"):
                        # Possible table row
                        if not in_table:
                            in_table = True
                            # Store text context that comes before this table
                            if current_section:
                                table_context = "\n".join(current_section)
                                sections.append(
                                    {"type": "text", "content": current_section}
                                )
                                current_section = []
                            current_table = []

                        # Check if it's a table separator (| --- | --- |)
                        if "---" in line and in_table and len(current_table) == 1:
                            is_separator = True
                            current_table.append((None, None, line, "separator"))
                        elif len(current_table) == 0 or is_separator:
                            # This is a header or the first row after separator
                            is_header = True
                            current_table.append((None, None, line, "header"))
                            is_separator = False
                        else:
                            # This is a data row
                            try:
                                parts = line.split("|")
                                if len(parts) >= 3:
                                    region = parts[1].strip()
                                    value_text = parts[2].strip()
                                    # Extract numeric value
                                    value_str = (
                                        value_text.replace("$", "")
                                        .replace(",", "")
                                        .replace("(", "-")
                                        .replace(")", "")
                                        .replace("M", "")
                                    )
                                    try:
                                        value = float(value_str)
                                        current_table.append(
                                            (region, value, line, "data")
                                        )
                                    except ValueError:
                                        current_table.append(
                                            (region, None, line, "data")
                                        )
                                else:
                                    current_table.append((None, None, line, "data"))
                            except Exception:
                                current_table.append((None, None, line, "data"))
                    else:
                        # Not a table row
                        if in_table:
                            # End of table - add it to sections with its context
                            if current_table:
                                sections.append(
                                    {
                                        "type": "table",
                                        "content": current_table,
                                        "context": table_context,
                                    }
                                )
                                table_context = ""
                            in_table = False
                            is_header = False
                        current_section.append(line)

                # Add any remaining content
                if in_table and current_table:
                    sections.append(
                        {
                            "type": "table",
                            "content": current_table,
                            "context": table_context,
                        }
                    )
                elif current_section:
                    sections.append({"type": "text", "content": current_section})

                if not follow_up:
                    # Second pass: process each section (preserving order)
                    sort_descending = (
                        "higher to lower" in payload.query.lower()
                        or "descending" in payload.query.lower()
                    )
                    processed_lines = []

                    # Process each section in order
                    for section in sections:
                        if section["type"] == "text":
                            # Add text sections directly
                            processed_lines.extend(section["content"])
                        else:
                            # Process table sections with sorting
                            table = section["content"]
                            headers = []
                            data_rows = []

                            for row in table:
                                if row[3] in ["header", "separator"]:
                                    headers.append(row[2])
                                else:
                                    data_rows.append(row)

                            # Sort data rows
                            sorted_data = sorted(
                                data_rows,
                                key=lambda x: (
                                    x[1] is None,
                                    -x[1]
                                    if sort_descending and x[1] is not None
                                    else x[1],
                                ),
                            )

                            # Combine headers and sorted data
                            processed_lines.extend(headers)
                            processed_lines.extend([row[2] for row in sorted_data])

                    # Update the formatted JSON answer
                    formatted_json["answer"] = "\n".join(processed_lines)

        summary_response["json_response"] = formatted_json
        logger.debug(
            f"Successfully parsed and formatted JSON response with keys: {list(formatted_json.keys())}"
        )
    else:
        # If JSON parsing fails, use the fallback response
        logger.warning(
            f"Using fallback response structure with original text as answer"
        )
        summary_response["json_response"] = (
            parsed_json  # This will be {"answer": llm_text_response}
        )

    return summary_response, summary_time


def build_response(backend_response, sql_outputs, summary_response, exec_time):
    # Remove 'question', 'terms', and 'sql_query' from the backend_response if they exist
    if "data" in backend_response:
        backend_response_data = backend_response["data"]
        backend_response_data.pop("terms", None)
        backend_response_data.pop("sql_query", None)

    # Use the JSON response if available, otherwise use the original response
    formatted_summary_response = (
        summary_response.get("json_response", summary_response)
        if summary_response
        else {}
    )

    return {
        "backend_response": backend_response,
        "sql_outputs": sql_outputs,
        "summary_response": formatted_summary_response,
        "time_taken": exec_time,
    }


def generate_group_info(groups_info, glossary, is_narrative_summary, logger):
    def format_response_with_scaling(response, scale):
        formatted_response_scaled = {}

        # Check if the response is a markdown string representing a DataFrame
        if isinstance(response, str) and response.strip().startswith("|"):
            try:
                # Convert markdown string to pandas DataFrame without using StringIO
                lines = response.strip().split("\n")
                if len(lines) >= 2:  # Ensure we have at least header and separator
                    # Extract headers and rows
                    headers = [
                        header.strip()
                        for header in lines[0].split("|")
                        if header.strip()
                    ]
                    data_lines = lines[2:]  # Skip header and separator
                    data = []

                    # Process each data line, ensuring we capture empty cells properly
                    for line in data_lines:
                        cells = line.split("|")[
                            1:-1
                        ]  # Skip the first and last empty parts from split
                        # Ensure we have enough cells for all headers
                        row_data = [cell.strip() for cell in cells]
                        if len(row_data) == len(headers):
                            data.append(row_data)

                    # Create DataFrame directly from parsed headers and rows
                    df = pd.DataFrame(data, columns=headers)

                    # Apply scaling using the apply_scaling function
                    df = apply_scaling(df, glossary)

                    # Convert back to markdown
                    return df_to_markdown(df)
            except Exception as e:
                # If parsing fails, return the original string
                logger.error(f"Error processing markdown table: {e}")
                return response

        elif isinstance(response, dict):
            for key, value in response.items():
                if key == "values" and isinstance(value, list):
                    formatted_response_scaled[key] = [
                        format_large_number(v, scale)
                        if isinstance(v, (int, float))
                        else v
                        for v in value
                    ]
                else:
                    formatted_key = key

                    if isinstance(value, list):
                        formatted_response_scaled[formatted_key] = [
                            format_large_number(v, scale)
                            if isinstance(v, (int, float))
                            else v
                            for v in value
                        ]
                    elif isinstance(value, (int, float)):
                        formatted_response_scaled[formatted_key] = format_large_number(
                            value, scale
                        )
                    else:
                        formatted_response_scaled[formatted_key] = value
        elif isinstance(response, list):
            if isinstance(response[0], dict):
                formatted_response_scaled = []
                for item in response:
                    formatted_item = {
                        k: format_large_number(v, scale) if isinstance(v, (int, float)) else v
                        for k, v in item.items()
                    }
                    formatted_response_scaled.append(formatted_item)

            else:
                formatted_response_scaled = [
                    format_large_number(v, scale) if isinstance(v, (int, float)) else v
                    for v in response
                ]

        return formatted_response_scaled if formatted_response_scaled else response

    output = "### SQL Outputs & Calculations\n"
    scale = get_scale_from_glossary(glossary)

    if not groups_info:
        # Handle empty groups case
        output += "\nNo data was returned from the database queries.\n"
        output += "This could be due to:\n"
        output += "- No matching records for the specified criteria\n"
        output += "- Filters that are too restrictive\n"
        output += (
            "- Data not being available for the requested time period or dimensions\n"
        )
    else:
        for group in groups_info:
            group_label = group.get("group_label", "Unknown Group")
            queries = group.get("queries", [])
            if is_narrative_summary:
                queries = [
                    {k: v for k, v in query.items() if k != "sql_query"}
                    for query in queries
                ]
            calc = group.get("calculation_result", {})
            math_analysis = calc.get("mathematical_analysis", {})
            expressions = math_analysis.get("suggested_expression", [])
            results = math_analysis.get("calculations", {}).get("custom_expression", [])
            if not results:
                results = math_analysis.get("custom_expression", [])

            section = f"\n#### Group: {group_label}\n"

        if not queries:
            section += f"Performs group level calculation: {expressions}, where 1, 2, 3 ... are Group Labels.\n"
        else:
            for idx, query in enumerate(queries, 1):
                # Check if this query has empty data
                is_empty = query.get("is_empty", False)
                status = query.get("status", "unknown")

                # Use df_to_markdown utility for DataFrame conversion
                raw_response = query.get("response", {})

                if is_empty or (
                    isinstance(raw_response, pd.DataFrame) and raw_response.empty
                ):
                    formatted_response = "No data found for this query."
                    response_str = json.dumps(formatted_response, indent=4)
                elif isinstance(raw_response, pd.DataFrame):
                    raw_response = df_to_markdown(raw_response)
                    formatted_response = format_response_with_scaling(
                        raw_response, scale
                    )
                    response_str = json.dumps(formatted_response, indent=4)
                elif isinstance(raw_response, list):
                    formatted_response = format_response_with_scaling(
                        raw_response, scale
                    )
                    response_str = json.dumps(formatted_response, indent=4)
                else:
                    raw_response = str(raw_response)
                    formatted_response = format_response_with_scaling(
                        raw_response, scale
                    )
                    response_str = json.dumps(formatted_response, indent=4)

                query_label = query.get("sql_query_label", f"Query {idx}")
                user_query = query.get("user_query", "N/A")
                assumptions = json.dumps(query.get("assumptions", {}), indent=4)

                section += (
                    f"**{query_label}: Sub Query**: {user_query}\n"
                    f"**Assumptions**: {assumptions}\n"
                    f"**Answer**: {response_str}\n"
                    f"**Status**: {status}\n\n"
                )

        if expressions or results:
            section += "##### Calculations\n"
            if expressions:
                section += "Suggested Expression(s):\n"
                if isinstance(expressions, list):
                    section += "\n".join(f"  - {e}" for e in expressions) + "\n"
                elif isinstance(expressions, str):
                    section += f"  - {expressions}\n"
            if results:
                section += "Calculation Result(s):\n"
                for r in results:
                    if isinstance(r, dict) and "key" in r and "result" in r:
                        section += f"  - {r['key']}: {format_large_number(r['result'], scale)}\n"

        output += section

    res = f"""{output} 
    - Review the query breakdown by group and sub-query to understand the full context.
    - Pay close attention to assumptions used in each sub-query (e.g., SCENARIO, REPORT_TYPE).
    - Use the provided calculations and suggested expressions to derive key insights.If a calculation section is provided with results, make sure to include **all** relevant fields and values in your response."""

    return res


def generate_response_prefix(user_query, framed_query):
    if user_query.strip().lower().rstrip(
        string.punctuation
    ) != framed_query.strip().lower().rstrip(string.punctuation):
        return (
            f'Make a new key in response "framed_query". This key is mandatory Its value is '
            f'"This response is based on the framed query: {framed_query}"\n'
        )
    return ""


def create_summary_prompt(
    payload,
    backend_response,
    groups_info,
    response_prefix,
    narrative_summary,
    user_id,
    sql_outputs_section=None,
    calculation_section=None,
    narrative_summary_group_prompt=None,
    follow_up=False,
):
    terms_and_types = backend_response.get("data", {}).get("terms_and_types", [])
    glossary = backend_response.get("data", {}).get("glossary", [])
    intent = backend_response.get("data", {}).get("intent", "")

    # Instructions for handling sorted data and negative numbers
    additional_instructions = (
        "   - **For Sorted Data**: When displaying sorted data:\n"
        "     1. Remove duplicate entries with identical sector/region names\n"
        "     2. When there are multiple entries for the same sector/region with different values:\n"
        "        - Keep only the latest/most relevant value\n"
        "        - If unsure which is latest, use the highest absolute value\n"
        "     3. Ensure sorting order matches exactly what was requested (ascending/descending)\n"
        "   - **For Negative Numbers**: Strictly format negative values with parentheses and remove the negative symbol:\n"
        "     - `-4.3%` should be formatted as `(4.3)%`\n"
        "     - `(-4.3)%` should be formatted as `(4.3)%`\n"
        "     - `$-4.3` should be formatted as `$(4.3)`\n"
        "     - `-500K` should be formatted as `(500)K`\n"
        "     - `-$50M` should be formatted as `$(50)M`\n"
        "     - STRICTLY AVOID double parentheses - `((1.11))%` should be `(1.11)%` and wrong representations - `$(-2,000.15)M` should be `$(2,000.15)M`\n"
        "     - STRICTLY AVOID parentheses around units - `$(36.36M)` should be `$(36.36)M`\n"
        "     - Always ensure the format is `(number)unit` - currency symbols stay outside parentheses\n"
        "     - When sorting by numeric values, treat parenthetical (negative) numbers as less than positive numbers\n"
        "   - **For Data**: Only summarize based on the provided input; do not make up or fabricate any data.”\n"
    )

    # JSON format instructions
    json_format_instructions = (
        f"12. **IMPORTANT: Return your response in JSON format** with the following structure:\n"
        f"```json\n"
        f"{{\n"
        f'  "answer": "<Your detailed answer in markdown format>",\n'
        f'  "calculations": "<Any calculations or mathematical analysis in markdown format (optional)>",\n'
        f'  "assumptions": "<Any assumptions used in the analysis in markdown format (optional)>",\n'
        f'  "glossary": "<Glossary information in markdown format (optional)>",\n'
        f'  "additional_information": "<Any other relevant information in markdown format (optional)>",\n'
        f" \"chart_type\": \"<One of 'Bar', 'Line', 'Area', 'Pie' or null if user did not ask for graph or visualization>\",\n"
        f" \"chart_data\": \"<A valid JSON object containing 'data', 'options' (optional), and a short 'title', if user explicitly asked for graph or visualization. Otherwise, null>\",\n"
        f"}}\n"
        f"```\n"
        f"   - The `answer` key is mandatory and must contain the main response\n"
        f"   - If there is any Calculation Result(s) then it is the main response and should included as the value of `answer` key\n"
        f"   - The `calculations` key is optional and contains the data of Groups/sub-queries and not the Calculation Result(s)\n"
        f" 	 - Determine whether the user explicitly asked for a chart, graph, or any form of visualization. \n"
        f" 		    - If user query is explicitly asking for a graph, chart, plot, visuals, visualization etc., then only consider it as a request for chart_data and chart_type. \n"
        f" 		    - If  user did NOT use such phrases, assume they are **not explicitly requesting a graph**, even if a chart might be useful. In that case, both chart_type and chart_data MUST be set to null.\n"
        f"   - Do NOT generate a chart or visualization based on your own assumptions or interpretation.\n"
        f" 	- Populate chart_data with a JSON object in this format:\n"
        f"	    {{ 'data': [ {{ 'label': '<category_or_x_axis_label_1>', 'value': <numeric_value_1> }}, {{ 'label': '<category_or_x_axis_label_2>', 'value': <numeric_value_2> }} ], 'options': {{ 'title': '<Short title of the chart>', 'xAxisLabel': '<Label for x-axis>', 'yAxisLabel': '<Label for y-axis>', 'unit': '<Unit of measurement used in the values plotted. Examples: $, %, kg, units, etc.>' }} }}"
        f"	- Ensure chart_data is a valid JSON object (no markdown, no escape characters, no newlines). Do not wrap chart_data in any other string or format.\n"
        f"  - Leave 'unit' empty if there is no meaningful unit for the data.\n"
        f"   - Include other keys only if they are relevant to the query\n"
        f"   - You may add other keys beyond these if needed for better organization\n"
        f"   - All values must be valid markdown strings (not objects or arrays)\n"
        f"   - Strictly do not repeat key names in their values as headings or subheadings\n"
        f"   - Always avoid bullet points and separate texts written as key: value. \n"
        f"   - Data must be in tabular format if it is tabular data, and not as inline text.\n"
        f"   - Ensure the JSON is valid and properly formatted\n"
        f"   - **CRITICAL**: For any tabular data, use proper Markdown tables with newline characters (or explicitely mention \\n) between rows:\n"
        f"   - **CRITICAL**: There must be two \\n characters (\\n\\n) before and after each table.\n"
        f"   - **CRITICAL**: Follow the example below for formatting tables:\n"
        f"   ```\n"
        f"     \\n\\n\n"
        f"     | Column1 | Column2 |\\n"
        f"     | --- | --- |\\n"
        f"     | Value1 | Value2 |\\n"
        f"     \\n\\n\n"
        f"   ```\n"
        f"     Do NOT format tables as inline text without newlines\n"
        f"   - Do NOT use bullet points for data that should be in tabular format\n"
        f"   - **Strictly** do not use word **ledger** in any manner in entire response."
    )

    if narrative_summary:
        kg_service = KnowledgeGraphService()
        all_terms = kg_service.get_all_terms(
            list(terms_and_types.keys()) if terms_and_types else [], user_id=user_id
        )
        prompt_template = None
        for term in all_terms:
            if "ComplexMetric" in term["business_type"]:
                term = kg_service.get_term(term["_id"], user_id=user_id)
                prompt_template = term["summary"]
                break
        # If a prompt_template was found from KG, format it using the variables from lines 740-746
        if prompt_template:
            response_prefix_prompt_param = response_prefix if response_prefix else ""
            additional_instructions_prompt_param = (
                additional_instructions if additional_instructions else ""
            )
            sql_outputs_section = sql_outputs_section if sql_outputs_section else ""
            calculation_section = calculation_section if calculation_section else ""

            prompt = prompt_template.format(
                query=payload.query,
                intent=intent,
                terms_and_types=json.dumps(terms_and_types, indent=4),
                glossary=json.dumps(glossary, indent=4),
                groups_info=groups_info,
                response_prefix=response_prefix_prompt_param,
                additional_instructions=additional_instructions_prompt_param,
                sub_queries_and_results=narrative_summary_group_prompt,
            )
        else:
            prompt = ""  # fallback, should not happen
    else:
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
                f"### Terms and Types\n{json.dumps(terms_and_types, indent=4)}\n\n"
                if terms_and_types
                else ""
            )
            + (
                f"### Glossary\n{json.dumps(glossary, indent=4)}\n\n"
                if glossary
                else ""
            )
            + f"{narrative_summary_group_prompt}\n\n"
            f"### Additional Instructions\n"
            f"1. Generate your response strictly in JSON. The values in the JSON should be in **Markdown format**.\n"
            f"2. Always place the **answer** at the very top of your response, followed by the subsequent sections.\n"
            f"   - Determine the appropriate unit (e.g., Currency(US Dollars), litres, kilograms, pounds, lbs etc.) based on the context of the User Query. Use the unit explicitly mentioned in the query if available, or infer it logically.\n"
            f"   **Strictly** ensure **all** numeric values are displayed with the correct unit symbols alongside the actual value. For Currencies, this includes $ or other symbols inferred from context. e.g. $10.2M instead of 10.2M. Always ensure the $ symbol is in front of the numeric value.\n"
            f"   - If the user query involves volume but does not explicitly mention beverages/bevs/bev etc, append the unit **Lbs** to the response.\n"
            f"   - Example: If the query asks about the volume of food, the response should say `1,234.5M Lbs` instead of just `1,234.5M`.\n"
            f"3. When SQL results contain multiple values or units:\n"
            f"     - Display all values with their corresponding units\n"
            f"     - Format as a clear table or list that shows each value-unit pair\n"
            f"     - Do not combine or aggregate these values unless specifically requested\n"
            + f"{response_prefix if response_prefix else ''}"
            f"4. Use the following extracted **terms and types**, glossary, and assumptions (if any) to provide the response. If a term has multiple types, select the type explicitly mentioned in the User Query ({payload.query}).\n"
            f"   - If terms do not have corresponding data or full forms, do not abbreviate or shorten them.\n"
            f"   - Mention assumptions provided in the subquery, and ensure they are explained in detail.\n"
            f"5. Explicitly mention that the following extracted glossary (if provided) were used to provide the response without referencing the SQL outputs or mentioning SQL details explicitly.\n"
            f"   - Do not include multiple types for a term in the response. Always select a single type that aligns with the User Query.\n"
            f"6. Do not include any mention of unavailable, missing, or `None` data in your response.\n"
            f"7. Use only the provided terms, glossary, intent, and assumptions as the foundation of your response. Do not include any additional, unrelated information.\n"
            f"8. Use **tables** when necessary to clearly present data. Tables should have headers and align data properly for easy readability.\n"
            f"9. Ensure your response is concise, clear, and strictly follows the provided details.\n"
            f"10. Avoid phrases like 'Based on the provided user query.' Instead, use conversational phrasing like 'To answer your query' or 'In regard to your question' or 'Based on the query you asked.'\n"
            f"11. **Important**: Do not alter the formatting of numeric values in the SQL outputs or anywhere. Preserve the formatting (e.g., `1.5M`, `2.3B`, `500K`) as provided.\n"
            f"   - You may format amounts and percentages in bold (e.g., **$10.2M**, **45%**, **1,234.5M Lbs**)\n"
            f"   - Ensure bold formatting enhances readability rather than cluttering the response\n"
            + f"{additional_instructions}"
            + f"{json_format_instructions}"
        )

    if follow_up:
        prompt += f"""
            ---

            **Important Instructions for Summary Service — Follow-up Queries:**

            - This query is a *follow-up* and relies **exclusively** on previously computed tabular outputs provided in the input.
            - The input contains one or more `### group: X` sections, each with a corresponding `calculation_result` table.
            - **Use only the explicitly visible data** in these tables to formulate your answer.
            - **Do not infer, extrapolate, fetch, or assume any data not explicitly present** in the provided tables or sections.
            - Respect and maintain all group-specific contexts such as region, Business Unit (BU), metric, or other dimensions exactly as they appear.
            - Unless the query explicitly requests aggregation across groups, **do not aggregate or combine data across group boundaries.**
            - Present your answer clearly, referencing only the visible data and respecting the original scope and context.
            - Avoid introducing any external data, terminology, or calculations beyond what is provided.
            - Ensure precision and alignment with the original query intent, strictly adhering to the provided data constraints.
            
            Groups info (previously computed tabular outputs):
            {groups_info}

            Group Calculation Results (if any):
            {calculation_section}
            ---
            """

    return prompt
