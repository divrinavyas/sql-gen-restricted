import asyncio
import time
import traceback

import pandas as pd

from app.models.query import BackendResponse
from app.services.chat_history import ChatHistoryManager
from app.services.universal_data_analyzer import UniversalDataAnalyzer
from app.utils.dataframe_operations import transform_column_names_for_display
from app.utils.filter_non_dominant_volume_units import filter_by_dominant_unit
from app.utils.keyvault_secrets import get_settings
from app.utils.markdown_utils import df_to_markdown
from app.utils.per_volume_checker import is_per_volume_question
from app.utils.timed_request import timed_request
from app.utils.prompt_periodic_update import PromptManager

settings = get_settings()
SQL_EXEC_API_URL = settings.sql_exec_hostname + "/api/v2/query"


async def process_groups(
    backend_response: BackendResponse,
    user_original_question: str,
    schema_name:str,
    user_id,
    conversation_id,
    sql_auth_token,
    llm_auth_token,
    logger,
):
    logger.info("process_groups")
    sql_response = backend_response.data.sql_query
    user_question = backend_response.data.framed_question
    sort_on = backend_response.data.sort_on
    if len(sort_on) > 0:
        # TODO: Need to retain information on which column to sort on and perform sorting
        sort_on = True
    else:
        sort_on = False
    if not sql_response or sql_response.get("code", 200) != 200:
        return [], 0, 0

    sql_queries_groups = sql_response.get("response", {})
    sql_time_total = 0
    llm_time_total = 0

    # Separate groups into batches for processing
    groups_needing_data = []
    false_groups = []

    # First, categorize all groups
    for group_label, group_info in sql_queries_groups.items():
        status = group_info.get("status", 500)
        needs_data = group_info.get("needs_data_retrieval", True)

        if status == 200 and needs_data:
            groups_needing_data.append((group_label, group_info))
        elif not needs_data:
            # TODO: This should come from GPT model and not hardcoded
            benefactor_groups = [str(int(group_label) - 2), str(int(group_label) - 1)]
            false_groups.append(
                {
                    "label": group_label,
                    "info": group_info,
                    "calculation_expr": group_info.get("calculation"),
                    "group_labels_of_benefactor_groups_of_this_false_group": benefactor_groups,
                }
            )

    if not groups_needing_data and not false_groups:
        return [], 0, 0  # Return empty list instead of empty dict

    # Process groups in batches to prevent overwhelming Databricks
    BATCH_SIZE = 8
    BATCH_SLEEP_DURATION = 2  # seconds between batches

    logger.info(f"Processing {len(groups_needing_data)} groups in batches of {BATCH_SIZE}")

    labeled_results = {}

    # Process groups in batches
    for i in range(0, len(groups_needing_data), BATCH_SIZE):
        batch = groups_needing_data[i : i + BATCH_SIZE]
        batch_number = (i // BATCH_SIZE) + 1
        total_batches = (len(groups_needing_data) + BATCH_SIZE - 1) // BATCH_SIZE

        logger.info(f"Processing batch {batch_number}/{total_batches} with {len(batch)} groups")

        # Create tasks for current batch
        batch_tasks = []
        batch_task_to_label = {}

        for group_label, group_info in batch:
            task = asyncio.create_task(
                process_group(
                    group_info,
                    user_original_question,
                    schema_name,
                    user_id,
                    conversation_id,
                    sql_auth_token,
                    llm_auth_token,
                    sort_on,
                    logger,
                )
            )
            batch_task_to_label[task] = group_label
            batch_tasks.append(task)

        # Execute current batch
        batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)

        # Store results from current batch
        for task, result in zip(batch_tasks, batch_results):
            labeled_results[batch_task_to_label[task]] = result

        logger.info(f"Completed batch {batch_number}/{total_batches}")

        # Sleep between batches (except after the last batch)
        if i + BATCH_SIZE < len(groups_needing_data):
            logger.info(f"Sleeping for {BATCH_SLEEP_DURATION} seconds before next batch...")
            await asyncio.sleep(BATCH_SLEEP_DURATION)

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
        calculation_inputs.append({"group_label": group_label, "calculation_result": calc_results})

    # Process each "false" group separately
    for false_group in false_groups:
        prompt_lines = []
        dataframes = dict()
        dataframe_idx = 1
        for item in calculation_inputs:
            result = item["calculation_result"]
            if item["group_label"] not in false_group["group_labels_of_benefactor_groups_of_this_false_group"]:
                continue
            value = None

            try:
                value = result["mathematical_analysis"]["calculations"]["custom_expression"]
                # Only create DataFrame if value is a valid data structure
                if isinstance(value, (list, dict)) and value:
                    dataframes[f"df_{dataframe_idx}"] = pd.DataFrame(value)
                    dataframe_idx += 1
                elif isinstance(value, str):
                    # Log that we're skipping DataFrame creation for string values
                    logger.debug(f"Skipping DataFrame creation for string value: {value}")
            except (KeyError, IndexError, TypeError):
                pass

            prompt_lines.append(f"### group: {item['group_label']}\n- calculation_result: {value}")

        data_prompt = "\n\n".join(prompt_lines)

        calc_expr = false_group['calculation_expr']
        try:
            prompt_template_manager = PromptManager(logger)
            prompts = await prompt_template_manager.get_prompt(
                    schema=schema_name,
                    prompt_types=["math_data_prompt"]
                )

            prompt_template = prompts[0].get("prompt_template")
            prompt = prompt_template.format(
                calc_expr = calc_expr,
                user_question = user_question
            )

            data_prompt += prompt
            
        except Exception as e:
            logger.error(f"Error in math data prompt generation, {str(e)}")
            traceback.print_exc()
            raise Exception(e)      

        

        false_group_result, false_group_llm_time = await process_calculations_for_group(
                                                    llm_auth_token, data_prompt,schema_name,logger, dataframes, sort_on, group_level=True)

        false_group_result["group_labels_of_benefactor_groups_of_this_false_group"] = false_group["group_labels_of_benefactor_groups_of_this_false_group"]

        llm_time_total += false_group_llm_time

        processed_results.append((false_group["label"], [], false_group_result))
    return processed_results, sql_time_total, llm_time_total


async def process_group(
    group_obj,
    user_original_question,
    schema_name,
    user_id,
    conversation_id,
    sql_auth_token,
    llm_auth_token,
    sort_on,
    logger,
):
    logger.info("processing group")
    sql_queries = group_obj.get("sql_response", [])
    calculation_expressions = group_obj.get("calculation")
    calculation_expressions = [e.strip() for e in calculation_expressions if isinstance(e, str) and e.strip()]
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
    sql_tasks = [process_sql_query(query_obj, user_id, conversation_id, sql_auth_token, logger) for query_obj in sql_queries if query_obj.get("type") == "sql"]

    logger.debug(f"SQL queries: {[{k: v for k, v in s.items() if k != 'filled_in_prompt'} for s in sql_queries if s.get('type') == 'sql']}")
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

    # Check if we should use previous message's original_question from ambiguity solution
    # This ensures continuity when a question was previously sent to ambiguity resolution
    try:
        chat_service = ChatHistoryManager(
            userid=user_id,
            conversation_id=conversation_id,
            logger=logger,
        )

        # Get the previous message from conversation history
        previous_messages = await chat_service.get_conversation_messages(n_messages=2)
        previous_messages = previous_messages.get("messages", [])

        # Check if previous message went to ambiguity solution
        if (
            previous_messages
            and len(previous_messages) >= 2
            and previous_messages[-2]["content"]["response_type"] == "ambiguity_clarification"
        ):

            user_original_question = previous_messages[-2]["content"]["backend_response"]["question"]
            logger.info(f"Using previous message's original_question due to ambiguity solution in previous question (This helps to find `per volume` flag): {user_original_question}")

    except Exception as e:
        logger.warning(f"Error in retrieving previous messages. Could not find original question (It is in previous messages if it is processed to ambiguity clarification.")
        logger.error(f"Error in retrieving chat history for conversation ID: {conversation_id}. Detailed error: {traceback.format_exc()}")

    logger.info(f"per_volume flag {is_per_volume_question(user_original_question)}")
    logger.info(f"calculation_expressions: {calculation_expressions}")
    logger.info(f"volume_flag: {volume_flag}")
    # Only dominant volume units should be passed to calculations
    if calculation_expressions and volume_flag and is_per_volume_question(user_original_question):
        for sql_output in sql_outputs:
            if sql_output.get("sql_query_label") == volume_subquery_label:
                df = sql_output.get("response")
                # Only apply filter if DataFrame is not empty and has data
                if df is not None and isinstance(df, pd.DataFrame) and not df.empty:
                    try:
                        df = filter_by_dominant_unit(df, logger)
                        sql_output["response"] = df
                    except Exception as e:
                        logger.warning(f"Could not apply volume unit filter: {e}. Using original data.")
                else:
                    logger.warning(f"Skipping volume filter for empty DataFrame in label {volume_subquery_label}")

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
                    if not is_empty and isinstance(response_values, pd.DataFrame) and not response_values.empty:
                        has_actual_data = True
                        dataframes[f"df_{str(df_idx)}"] = response_values
                        df_idx += 1
                        # Transform column names for better display before converting to markdown
                        response_values_display = transform_column_names_for_display(response_values)
                        response_md = df_to_markdown(response_values_display)
                    else:
                        # Handle empty data case
                        response_md = "No data found for this query."

                    prompt_parts.append(f"### query_label: {label}\n- sub_query: {question}\n- answer (as table):\n{response_md}\n")

            if len(prompt_parts):
                data = "\n".join(prompt_parts)
                data = data + f"\n reference calculation expression: {calculation_expressions}"

                # Only perform calculations if we have actual data
                if has_actual_data:
                    (
                        calculations_results,
                        group_llm_time,
                    ) = await process_calculations_for_group(llm_auth_token, data, schema_name,logger, dataframes, sort_on)
                    llm_time_total += group_llm_time  # Accumulate LLM time
                else:
                    logger.warning("All queries returned empty data - creating empty calculations result")
                    calculations_results = {
                        "mathematical_analysis": {
                            "suggested_expression": calculation_expressions,
                            "calculations": {"custom_expression": "No data available for calculations"},
                        },
                        "original_data": "No data found in any of the sub-queries",
                        "interpretation": "Unable to perform calculations due to lack of data",
                    }
            else:
                logger.warning("Skipping calculations for group - no valid data available")
        except Exception as e:
            logger.error(f"Error processing calculations: {e}")
            calculations_results = {}
    return (
        sql_outputs,
        calculations_results,
        sql_time_total,
        llm_time_total,
    )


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
        logger.info(f"SQL Execution started at {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(sql_start_time))}")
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
        logger.info(f"SQL Execution completed at {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(time.time()))}. Time taken: {sql_time:.4f}s")

        # Check if the response indicates an error
        if ("error" in sql_response and sql_response["error"] is not None) or ("code" in sql_response and sql_response["code"] != 200):
            raise Exception(f"SQL execution failed: {sql_response.get('error', 'Unknown error')}")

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


async def process_calculations_for_group(auth_token, data, schema_name,logger, dataframes, sort_on, group_level=False):
    analyzer = UniversalDataAnalyzer(logger)
    calculations_results = {}
    llm_time = 0  # Initialize LLM time

    try:
        # Start timing LLM operations
        llm_start_time = time.time()

        # Process calculations in parallel
        calculations_results = await analyzer.analyze_data(auth_token, data, schema_name,dataframes, group_level, sort_on)
        # Calculate LLM processing time
        llm_time = time.time() - llm_start_time
    except Exception as e:
        logger.error(f"Error processing calculations: {e}")
        calculations_results = {
            "original_data": data,
            "dataframes_used": list(dataframes.keys()) if dataframes else [],
            "mathematical_analysis": {
                "suggested_expression": "",
                "calculations": {"custom_expression": [], "custom_expression_error": str(e)},
            },
            "interpretation": f"Error occurred during analysis: {str(e)}",
            "llama_initialization-time": 0,
            "pepgenx_math_time": 0,
            "error": str(e),
        }

    return calculations_results, llm_time
