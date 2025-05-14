import asyncio
import json
import string
import time
import traceback
from enum import Enum

import aiohttp

from app.models.query import QueryPayload
from app.services import get_ssl_context
from app.services.chat_history import ChatHistoryManager
from app.services.query_llama import PepXLlama
from app.services.universal_data_analyzer import UniversalDataAnalyzer
from app.utils.keyvault_secrets import get_settings

settings = get_settings()
BACKEND_API_URL = settings.qa_backend_hostname + "/api/v2/process_query"
SQL_EXEC_API_URL = settings.sql_exec_hostname + "/api/v2/query"
WAREHOUSE_STATE_POLL_API = settings.sql_exec_hostname + "/api/get_warehouse_state"
WAREHOUSE_START_API = settings.sql_exec_hostname + "/api/start_warehouse"

class Scale(str, Enum):
    NONE = "None"
    THOUSANDS = "Thousands"
    MILLIONS = "Millions"
    BILLIONS = "Billions"
    ABSOLUTE = "Absolute"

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


async def process_sql_query(query_object, user_id, conversation_id, logger):
    """Process individual SQL queries concurrently with error handling."""
    question = query_object.get("subquery")
    sql = query_object.get("sql")
    label = query_object.get("label")
    processed_output = {}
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
            },
            headers=None,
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

        if response_data:
            first_entry = response_data[0]

            # Case: Each entry has multiple fields, and one of them is a numeric value
            if isinstance(first_entry, list) and len(first_entry) > 1:
                # Detect the index of the numeric field (only one is numeric)
                for idx, value in enumerate(first_entry):
                    if isinstance(value, float):
                        numeric_field_index = idx
                        break
                    else:
                        numeric_field_index = (
                            None  # fallback if no numeric field is found
                        )

                if numeric_field_index is not None:
                    keys = [
                        tuple(
                            entry[:numeric_field_index]
                            + entry[numeric_field_index + 1 :]
                        )
                        for entry in response_data
                    ]
                    numeric_values = [
                        entry[numeric_field_index] for entry in response_data
                    ]

                    # Convert keys to strings (e.g., ("UKI", "UK") -> "UKI, UK")
                    keys = [
                        " - ".join(map(str, key)) if isinstance(key, tuple) else key
                        for key in keys
                    ]

                    processed_output = dict(zip(keys, numeric_values))
                else:
                    # No numeric value found, treat as raw
                    processed_output = {"raw_data": response_data}

            # Case: Each entry is a single value (numeric or otherwise)
            elif isinstance(first_entry, list) and len(first_entry) == 1:
                processed_output = {"values": [entry[0] for entry in response_data]}

            # Handle any unexpected structure
            else:
                processed_output = {"raw_data": response_data}

        sql_outputs.append(
            {
                "user_query": question,
                "sql_query": sql,
                "sql_query_label": label,
                "response": processed_output,
                "assumptions": query_object.get("assumptions"),
                "status": "success",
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


async def timed_request(method, url, headers=None, payload=None, logger=None):
    ssl_context = get_ssl_context()

    async with aiohttp.ClientSession() as session:
        async with session.request(
            method, url, headers=headers, json=payload, ssl=ssl_context
        ) as response:
            response_json = await response.json()
            logger.info(f"Response received from service: {url}")
            if response.status != 200:
                status_code = (
                    response_json["status_code"]
                    if "status_code" in response_json.keys()
                    else 500
                )
                tb = ""
                message = ""
                if "detail" in response_json.keys() and isinstance(
                    response_json["detail"], dict
                ):
                    details = response_json.get("detail")
                    message = details.get("message", "")
                    tb = details.get("traceback", "")
                elif "message" in response_json.keys():
                    message = response_json.get("message", "")
                raise Exception(status_code, message, tb)
        return response_json

def format_large_number(num, scale = Scale.NONE):
    """
    Formats a number into a human-readable string.

    - If scale == 'Thousands', divide by 1,000 and return with 'K'
    - If scale == 'Millions', divide by 1,000,000 and return with 'M'
    - If scale == 'Billions', divide by 1,000,000,000 and return with 'B'
    - If scale == 'Absolute', return rounded number without any suffix
    - If scale == 'None' or unspecified, auto-scale using M/K logic
    """
    try:
        if scale == Scale.THOUSANDS:
            return f"{round(num / 1_000, 3):,.2f}K"
        elif scale == Scale.MILLIONS:
            return f"{round(num / 1_000_000, 3):,.2f}M"
        elif scale == Scale.BILLIONS:
            return f"{round(num / 1_000_000_000, 3):,.2f}B"
        elif scale == Scale.ABSOLUTE:
            return f"{round(num, 3):,.2f}"
        else:
            # Auto-scale
            if abs(num) >= 1_000_000_000:
                return f"{round(num / 1_000_000_000, 3):,.2f}B"
            elif abs(num) >= 1_000_000:
                return f"{round(num / 1_000_000, 3):,.2f}M"
            elif abs(num) >= 1_000:
                return f"{round(num / 1_000, 3):,.2f}K"
            else:
                return f"{round(num, 3):,.2f}"
    except Exception:
        return str(num)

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

        use_conversation_persistence = True
        if use_conversation_persistence:
            conv_history_time = time.time()

            # persist user message
            persist_response = await chat_history.persist(
                role="user",
                message_id=payload.message_id,
                content=payload.query,
                terms=[],
                intent="",
                dashboards=[],
            )
            conv_history_time = time.time() - conv_history_time
            logger.debug(
                f"persist_response finished in {conv_history_time:.2f}s : {persist_response}"
            )
        backend_response, backend_time = await fetch_backend_response(
            payload, backend_headers, logger
        )

        logger.debug(
            f"execute_query_logic completed in {backend_time} - backend_response is: {backend_response}"
        )
        narrative_summary = False
        # Only get narrative_summary from backend_response if show_summary is True
        if payload.show_summary:
            narrative_summary = backend_response.get("data", {}).get(
                "narrative_summary", ""
            )
            logger.debug(f"Narrative summary: {narrative_summary}")

        # Process groups with needs_data_retrieval=True
        group_results, sql_time_total, llm_time_total, group_calculation, all_calculation = await process_groups(
            backend_response=backend_response,
            user_id=user_email,
            conversation_id=payload.conversation_id,
            auth_token=auth_token,
            logger=logger,
        )
        if not group_results:
            exec_time = backend_response.get("data").get("exec_time", {})
            exec_time.update(
                {
                    "total_backend_time": backend_time,
                    "sql_exec_time": 0,
                    "summary_api_time": 0,
                    "summary_sort_api_time": 0,
                }
            )

            if use_conversation_persistence:
                # persist assistant message
                await chat_history.persist(
                    role="assistant",
                    message_id=payload.message_id,
                    content=backend_response.get("data").get("answer"),
                    terms=backend_response.get("data").get("terms"),
                    intent=backend_response.get("data").get("intent"),
                    dashboards=backend_response.get("data").get("dashboards"),
                )

            return build_response(backend_response, [], {}, exec_time)

        # Collect all sql_outputs and calculations_results from the groups
        sql_outputs = []
        groups_info = []
        for group_label, group_sql_outputs, group_calculations_results in group_results:
            sql_outputs.append(
                {"group_label": group_label, "queries": group_sql_outputs})
            # Group sql_outputs under the sub_master query
            groups_info.append(
                {"group_label": group_label, "queries": group_sql_outputs, "calculation_result": group_calculations_results}
            )

        summary_response, summary_time, summary_sort_time = await generate_summary_response(
            payload,
            auth_token,
            backend_response,
            groups_info,
            logger,
            narrative_summary,
            all_calculation
        )
        logger.debug("generated summary response")

        # Add LLM time to summary time since it's part of the summary generation process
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
                "summary_sort_api_time": summary_sort_time,
            }
        )

        if use_conversation_persistence:
            ai_response = {
                "backend_answer": backend_response.get("data").get("answer"),
                "summary_response": summary_response.get("response"),
            }
            # persist assistant message
            persist_response = await chat_history.persist(
                role="assistant",
                message_id=payload.message_id,
                content=ai_response,
                terms=backend_response.get("data").get("terms"),
                intent=backend_response.get("data").get("intent"),
                dashboards=backend_response.get("data").get("dashboards"),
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
        payload=payload.dict(),
        logger=logger,
    )
    backend_time = time.time() - start_time
    return backend_response.get("response"), backend_time


async def process_groups(
    backend_response, user_id, conversation_id, auth_token, logger
):
    sql_response = backend_response.get("data", {}).get("sql_query", {})

    if not sql_response or ("code" in sql_response and sql_response["code"] != 200):
        return [], 0, 0, [], []  # Return SQL time and LLM time as 0, and empty group_calculation

    sql_queries_groups = sql_response.get("response", [])
    tasks = []
    sql_time_total = 0
    llm_time_total = 0  # Initialize LLM time accumulator

    task_to_label = {}
    false_group_label = None
    false_group_info = None
    false_group_calculation_expr = None

    # Process groups with needs_data_retrieval=True
    for group, group_info in sql_queries_groups.items():
        if group_info.get("status", 500) == 200:
            if group_info.get("needs_data_retrieval", True):
                task = asyncio.create_task(
                    process_group(
                        group_info, user_id, conversation_id, auth_token, logger
                    )
                )
                task_to_label[task] = group
                tasks.append(task)
        else:
            if not group_info.get("needs_data_retrieval", True):
                # Save the label, info, and calculation for the 'False' group
                false_group_label = group
                false_group_info = group_info
                false_group_calculation_expr = group_info.get("calculation")

    if not tasks:
        return {}, 0, 0, [], []  # Return empty dict and time as 0, and empty group_calculation

    # Gather results
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Map results to labels
    labeled_results = {}
    for task, result in zip(tasks, results):
        label = task_to_label[task]
        labeled_results[label] = result  # You can handle exceptions here if needed

    # Process the results, handling any exceptions
    processed_results = []
    calculation_results_for_false_group = []
    for group_label, group_result in labeled_results.items():
        if isinstance(group_result, Exception):
            logger.error(f"Error processing group: {group_result}")
            traceback.print_exc()
            # Create an empty result for failed groups to continue processing
            processed_results.append((group_label, [], []))
        else:
            sql_outputs, calc_results, sql_time, llm_time = group_result
            # Append the relevant parts to the processed results
            processed_results.append((group_label, sql_outputs, calc_results))
            # Collect calculation results for the 'False' group
            if false_group_info:
                calculation_results_for_false_group.append({
                    "group_label": group_label,
                    "calculation_result": calc_results,
                })
            # Accumulate times
            sql_time_total += sql_time
            llm_time_total += llm_time

    # Now, for the 'False' group, run process_calculations_for_group on the above calculation results
    false_group_calc_result = None
    group_calculation = []
    if false_group_info and calculation_results_for_false_group:
        # Prepare the data string for the calculation
        prompt_parts = []
        for item in calculation_results_for_false_group:
            label = item["group_label"]
            calc_result = item["calculation_result"]
            # Safely extract the result value from custom_expression
            result_value = None
            if (
                isinstance(calc_result, dict)
                and "mathematical_analysis" in calc_result
                and "calculations" in calc_result["mathematical_analysis"]
                and "custom_expression" in calc_result["mathematical_analysis"]["calculations"]
            ):
                custom_expr = calc_result["mathematical_analysis"]["calculations"]["custom_expression"]
                if isinstance(custom_expr, list) and len(custom_expr) > 0 and "result" in custom_expr[0]:
                    result_value = custom_expr[0]["result"]
            prompt_parts.append(
                f"### group_label: {label}\n"
                f"- calculation_result: {result_value}\n"
            )
        data = "\n".join(prompt_parts)
        data = data + f"\n reference calculation expression: {false_group_calculation_expr}"
        false_group_calc_result, false_group_llm_time = await process_calculations_for_group(
            auth_token, data, logger
        )
        llm_time_total += false_group_llm_time
        # Add to processed_results as a new group
        processed_results.append((false_group_label, [], false_group_calc_result))
        # Add to group_calculation for downstream use
        group_calculation.append({
            "group_label": false_group_label,
            "calculation_result": false_group_calc_result
        })
        calculation_results_for_false_group.append({
            "group_label": false_group_label,
            "calculation_result": false_group_calc_result
        })

    return processed_results, sql_time_total, llm_time_total, group_calculation, calculation_results_for_false_group

async def process_group(group_obj, user_id, conversation_id, auth_token, logger):
    sql_queries = group_obj.get("sql_response", [])
    calculation_expressions = group_obj.get("calculation")
    calculation_expressions = [e.strip() for e in calculation_expressions if isinstance(e, str) and e.strip()]
    sql_outputs = []
    calculations_results = {}
    sql_time_total = 0  # Initialize SQL time accumulator
    llm_time_total = 0  # Initialize LLM time accumulator

    # Process SQL queries in parallel with error handling
    sql_tasks = [
        process_sql_query(query_obj, user_id, conversation_id, logger)
        for query_obj in sql_queries
        if query_obj.get("type") == "sql"
    ]

    # Gather results without raising exceptions immediately
    sql_results = await asyncio.gather(*sql_tasks, return_exceptions=True)

    # Process the results, handling any exceptions
    for result in sql_results:
        if isinstance(result, Exception):
            logger.error(f"Error processing SQL query: {result}")
            continue
        outputs, sql_time = result
        sql_outputs.extend(outputs)
        sql_time_total += sql_time  # Accumulate SQL time from each query

    if calculation_expressions:
        try:
            prompt_parts = []
            for sql in sql_outputs:
                if sql.get("status") == "success" and sql.get("response") is not None:
                    label = sql.get("sql_query_label")
                    question = sql.get("user_query")
                    response_values = sql["response"]
                    prompt_parts.append(
                        f"### query_label: {label}\n"
                        f"- sub_query: {question}\n"
                        f"- answer: {response_values}\n"
                    )
            if len(prompt_parts):
                data = "\n".join(prompt_parts)
                data = data + f"\n reference calculation expression: {calculation_expressions}"
                calculations_results, group_llm_time = await process_calculations_for_group(
                    auth_token, data, logger)
                llm_time_total += group_llm_time  # Accumulate LLM time
            else:
                logger.warning(
                    f"Skipping calculations for group - no valid data available"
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


async def process_calculations_for_group(auth_token, data, logger):
    analyzer = UniversalDataAnalyzer(logger)
    calculations_results = {}
    llm_time = 0  # Initialize LLM time

    try:
        # Start timing LLM operations
        llm_start_time = time.time()

        # Process calculations in parallel
        calculations_results = await analyzer.analyze_data(auth_token, data)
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
    narrative_summary: bool = False
):
    if not groups_info:
        return {}, 0, 0

    start_time = time.time()
    glossary = backend_response.get("data", {}).get("glossary", [])
    group_info = generate_group_info(groups_info, glossary, logger)

    response_prefix = generate_response_prefix(
        payload.query, backend_response.get("data", {}).get("framed_question", "")
    )

    prompt = create_summary_prompt(
        payload,
        backend_response,
        group_info,
        response_prefix,
        narrative_summary,
    )
    logger.debug(f"Final Summary Prompt for LLM: \n{prompt}")
    llama = PepXLlama(
        bearer_token=auth_token,
        max_token=500,
        temperature=0.7,
        top_n=1,
        logger=logger,
    )
    summary_response = await llama.invoke(prompt)
    logger.debug(f"Summary response from LLM: {summary_response.get('response', '')}")
    summary_time = time.time() - start_time

    if backend_response.get("data", {}).get("sort_on", False):
        start_time = time.time()
        sort_prompt = create_summary_sort_prompt(
            payload.query,
            summary_response.get("response", ""),
            str(backend_response["data"].get("sort_on")),
        )
        summary_sorted_response = await llama.invoke(sort_prompt)
        summary_sort_time = time.time() - start_time
        return summary_sorted_response, summary_time, summary_sort_time
    else:
        return summary_response, summary_time, 0

def build_response(backend_response, sql_outputs, summary_response, exec_time):
    # Remove 'question', 'terms', and 'sql_query' from the backend_response if they exist
    if "data" in backend_response:
        backend_response_data = backend_response["data"]
        backend_response_data.pop("terms", None)
        backend_response_data.pop("sql_query", None)

    return {
        "backend_response": backend_response,
        "sql_outputs": sql_outputs,
        "summary_response": summary_response,
        "time_taken": exec_time,
    }

def generate_group_info(groups_info, glossary, logger):
    formatted_sql_outputs = []

    for group in groups_info:
        if not group.get("queries"):
            continue

        formatted_queries = []
        for query in group["queries"]:
            response = query.get("response") or {}

            try:
                formatted_response = response.copy() if hasattr(response, "copy") else response
            except AttributeError:
                formatted_response = response

            formatted_response_scaled = {}

            # Extract scale information from glossary if available
            scale = (
                "Thousands" if any(
                    item.get("term", "").lower() == "thousands" and "Scale" in item.get("business_type", []) for item in
                    glossary)
                else "Millions" if any(
                    item.get("term", "").lower() == "millions" and "Scale" in item.get("business_type", []) for item in
                    glossary)
                else "Billions" if any(
                    item.get("term", "").lower() == "billions" and "Scale" in item.get("business_type", []) for item in
                    glossary)
                else "Absolute" if any(
                    item.get("term", "").lower() == "absolute" and "Scale" in item.get("business_type", []) for item in
                    glossary)
                else None
            )
            if isinstance(formatted_response, dict):
                for key, value in formatted_response.items():
                    # Special case for 'values' key (list of numbers)
                    if key == "values" and isinstance(value, list):
                        scaled_values = []
                        for item in value:
                            if isinstance(item, (int, float)):
                                scaled_values.append(format_large_number(item, scale))
                            else:
                                scaled_values.append(item)
                        formatted_response_scaled[key] = scaled_values
                    else:
                        try:
                            # Try to convert numeric key
                            num_key = float(key)
                            formatted_key = format_large_number(num_key, scale)
                        except (ValueError, TypeError):
                            formatted_key = key

                        if isinstance(value, list):
                            formatted_response_scaled[formatted_key] = [
                                format_large_number(item, scale)
                                if isinstance(item, (int, float)) else item
                                for item in value
                            ]
                        elif isinstance(value, (int, float)):
                            if scale == "Thousands":
                                value /= 1000
                            formatted_response_scaled[formatted_key] = format_large_number(value, scale)
                        else:
                            formatted_response_scaled[formatted_key] = value

            elif isinstance(formatted_response, list):
                formatted_response_scaled = [
                    format_large_number(item, scale)
                    if isinstance(item, (int, float)) else item
                    for item in formatted_response
                ]

            formatted_queries.append({
                **query,
                "response": formatted_response_scaled if formatted_response_scaled else formatted_response,
            })

        formatted_sql_outputs.append({**group, "queries": formatted_queries})

    logger.debug(f"formatted_sql_outputs: {formatted_sql_outputs}")


    def format_response(response):
        if not response:
            return {}

        formatted = {}
        if isinstance(response, dict):
            for key, value in response.items():
                try:
                    formatted_key = format_large_number(float(key))
                except (ValueError, TypeError):
                    formatted_key = key

                if isinstance(value, list):
                    formatted[formatted_key] = [
                        format_large_number(v) if isinstance(v, (int, float)) else v
                        for v in value
                    ]
                elif isinstance(value, (int, float)):
                    formatted[formatted_key] = format_large_number(value)
                else:
                    formatted[formatted_key] = value
        elif isinstance(response, list):
            formatted = [
                format_large_number(item) if isinstance(item, (int, float)) else item
                for item in response
            ]
        return formatted

    output = "### SQL Outputs & Calculations\n"

    for group in groups_info:
        group_label = group.get("group_label", "Unknown Group")
        queries = group.get("queries", [])
        calc = group.get("calculation_result", {})
        math_analysis = calc.get("mathematical_analysis", {})
        expressions = math_analysis.get("suggested_expression", [])
        results = math_analysis.get("calculations", {}).get("custom_expression", [])

        # Start section for this group
        section = f"\n#### Group: {group_label}\n"

        if not queries:
            section += "No queries available in this group.\n"
        else:
            for idx, query in enumerate(queries, 1):
                response = format_response(query.get("response"))
                query_label = query.get("sql_query_label", f"Query {idx}")
                user_query = query.get("user_query", "N/A")
                assumptions = json.dumps(query.get("assumptions", {}), indent=4)
                formatted_response = json.dumps(response, indent=4)

                section += (
                    f"**{query_label}: Sub Query**: {user_query}\n"
                    f"**Assumptions**: {assumptions}\n"
                    f"**Answer**: {formatted_response}\n\n"
                )

        if expressions or results:
            section += "##### Calculations\n"
            if expressions:
                section += "Suggested Expression(s):\n"
                section += "\n".join(f"  - {e}" for e in expressions) + "\n"
            if results:
                section += "Calculation Result(s):\n"
                for r in results:
                    if isinstance(r, dict) and "key" in r and "result" in r:
                        section += f"  - {r['key']}: {format_large_number(r['result'])}\n"

        output += section

    res =  (
        f"{output}  \n\n"
        " ** Remember **"
        " - To fully understand the execution, review the hierarchical breakdown of the query:\n\n"
        " - Consider the calculation results derived from the SQL outputs:\n\n"
        " - **Important**: If a calculation section is provided with results, make sure to include **all** relevant fields and values in your response.\n\n")
    return res

def generate_response_prefix(user_query, framed_query):
    if user_query.strip().lower().rstrip(
        string.punctuation
    ) != framed_query.strip().lower().rstrip(string.punctuation):
        return (
            f"Explicitly mention the below statement in the response:\n"
            f"This response is based on the framed query: {framed_query}\n"
        )
    return ""


negative_format = (
    "   - **After sorting, Format negative numbers**: Replace the negative sign (`-`) with parentheses `()`. For example:\n"
    "     - `-4.3%` should be formatted as `(4.3)%`\n"
    "     - `$-4.3` should be formatted as `$(4.3)`\n"
    "     - `-500K` should be formatted as `(500)K`\n"
)


def create_summary_prompt(
    payload,
    backend_response,
    groups_info,
    response_prefix,
    narrative_summary,
):
    terms_and_types = backend_response.get("data", {}).get("terms_and_types", [])
    glossary = backend_response.get("data", {}).get("glossary", [])
    intent = backend_response.get("data", {}).get("intent", "")
    sort_on = backend_response.get("data", {}).get("sort_on", False)

    # Add the negative_format instruction only if sorting is not needed
    additional_instructions = f"{negative_format}\n" if not sort_on else ""

    if narrative_summary:
        prompt = (
            f"You are an elite business performance analyst and strategic advisor for a global manufacturing firm.\n"
            f"Your expertise combines quantitative analysis with strategic business acumen, allowing you to "
            f"translate raw financial data into actionable executive insights. You're preparing a comprehensive, "
            f"strategic, financial briefing that will directly influence resource allocation, market expansion "
            f"strategies, and investor communications.\n"
            f"### Analysis Requirements:  \n"
            f"**Performance Assessment:** Evaluate each market/region/sector's performance, highlighting trends and growth potential\n"
            f"**Comparative Analysis:** Provide meaningful year-over-year comparisons and plan variance analysis\n"
            f"**Efficiency Metrics:** Analyze how metrics reflect organizational efficiency and strategic implementation\n"
            f"**Performance Drivers:** Identify key factors driving changes across different regions and business units\n"
            f"**Strategic Context:** Connect metrics to broader initiatives (market expansion, restructuring, etc.)\n\n"
            f"### Advanced Analysis Expected:  \n"
            f"* Correlate different metrics to reveal interdependencies and relationships.\n"
            f"* Calculate relevant performance ratios appropriate to the query type.\n"
            f"* Identify potential leading indicators of future performance.\n"
            f"* Highlight anomalies with hypotheses or recommendations.\n"
            f"* Assess operational factors that might explain performance variations.\n\n"
            f"### Response Structure:  \n"
            f"* **Executive Summary:** Key insights in 2-3 concise bullets.\n"
            f"* **Key Performance Indicators:** Core metrics with comparative analysis.\n"
            f"* **Regional Analysis:** Detailed breakdown with narrative explanation.\n"
            f"* **Strategic Implications:** Business impact and future considerations.\n"
            f"* **Insights:** Data-driven insights based on the analysis.\n"
            f"Your output should tell a cohesive, data-driven story suitable for senior leadership. "
            f"Use specific data points shared below to support all insights and focus on actionable "
            f"implications rather than just reporting numbers.\n\nBelow is the detailed information "
            f"provided for generating your analysis. Use this information to craft a well-organized "
            f"response in Markdown format.Be specific and base your response strictly "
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
            + f"{groups_info}\n"
            f"### Additional Instructions\n"
            f"1. Generate your response strictly in **Markdown format**.\n"
            f"2. Always place the **answer** at the very top of your response, followed by the subsequent sections.\n"
            f"   - Determine the appropriate unit (e.g., Currency(US Dollars), litres, kilograms, pounds, lbs etc.) based on the context of the User Query. Use the unit explicitly mentioned in the query if available, or infer it logically.\n"
            f"   - **Strictly** ensure **all** numeric values are displayed with the correct unit symbols alongside the actual value. For Currencies, this includes $ or other symbols inferred from context. e.g. $10.2M instead of just 10.2M. Always ensure the $ symbol is in front of the numeric value.\n"
            f"   - If the user query involves volume but does not explicitly mention beverages/bevs/bev etc, append the unit **Lbs** to the response.\n"
            f"   - Example: If the query asks about the volume of food, the response should say `1,234.5M Lbs` instead of just `1,234.5M`.\n"
            f"3. When SQL results contain multiple values or units:\n"
            f"     - Display all values with their corresponding units\n"
            f"     - Format as a table that shows each value-unit pair\n"
            f"     - Do not combine or aggregate these values unless specifically requested\n"
            + f"{response_prefix if response_prefix else ''}"
            f"4. Use the following extracted **terms and types**, glossary, and assumptions (if any) to provide the response. If a term has multiple types, select the type explicitly mentioned in the User Query ({payload.query}).\n"
            f"   - If terms do not have corresponding data or full forms, do not abbreviate or shorten them.\n"
            f"   - Mention assumptions provided in the subquery, and ensure they are explained in detail.\n"
            f"5. Explicitly mention that the following extracted glossary (if provided) were used to provide the response without referencing the SQL outputs or mentioning SQL details explicitly.\n"
            f"   - Do not include multiple types for a term in the response. Always select a single type that aligns with the User Query.\n"
            f"   - **Important**: Use the heading **'Glossary'** (not 'Glossary Used') when including the glossary in the response.\n"
            f"6. Do not include any mention of unavailable, missing, or `None` data in your response.\n"
            f"7. Use only the provided terms, glossary, intent, and assumptions as the foundation of your response. Do not include any additional, unrelated information.\n"
            f"8. Use **tables** if necessary to clearly present data. Tables should have headers and align data properly for easy readability.\n"
            f"9. Ensure your response is concise, clear, and strictly follows the provided details.\n"
            f"10. Avoid phrases like 'Based on the provided user query.' Instead, use conversational phrasing like 'To answer your query' or 'In regard to your question' or 'Based on the query you asked.'\n"
            f"11. **Important**: Do not alter the formatting of numeric values in the SQL outputs or anywhere. Preserve the formatting (e.g., `1.5M`, `2.3B`, `500K`) as provided.\n"
            f"   - You may format amounts and percentages in bold (e.g., **$10.2M**, **45%**, **1,234.5M Lbs**)\n"
            f"   - Ensure bold formatting enhances readability rather than cluttering the response\n"
            + additional_instructions
        )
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
            + f"{groups_info}"
            f"### Additional Instructions\n"
            f"1. Generate your response strictly in **Markdown format**.\n"
            f"2. Always place the **answer** at the very top of your response, followed by the subsequent sections.\n"
            f"   - Determine the appropriate unit (e.g., Currency(US Dollars), litres, kilograms, pounds, lbs etc.) based on the context of the User Query. Use the unit explicitly mentioned in the query if available, or infer it logically.\n"
            f"   **Strictly** ensure **all** numeric values are displayed with the correct unit symbols alongside the actual value. For Currencies, this includes $ or other symbols inferred from context. e.g. $10.2M instead of just 10.2M. Always ensure the $ symbol is in front of the numeric value.\n"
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
            f"   - **Important**: Use the heading **'Glossary'** (not 'Glossary Used') when including the glossary in the response.\n"
            f"6. Do not include any mention of unavailable, missing, or `None` data in your response.\n"
            f"7. Use only the provided terms, glossary, intent, and assumptions as the foundation of your response. Do not include any additional, unrelated information.\n"
            f"8. Use **tables** when necessary to clearly present data. Tables should have headers and align data properly for easy readability.\n"
            f"9. Ensure your response is concise, clear, and strictly follows the provided details.\n"
            f"10. Avoid phrases like 'Based on the provided user query.' Instead, use conversational phrasing like 'To answer your query' or 'In regard to your question' or 'Based on the query you asked.'\n"
            f"11. **Important**: Do not alter the formatting of numeric values in the SQL outputs or anywhere. Preserve the formatting (e.g., `1.5M`, `2.3B`, `500K`) as provided.\n"
            f"   - You may format amounts and percentages in bold (e.g., **$10.2M**, **45%**, **1,234.5M Lbs**)\n"
            f"   - Ensure bold formatting enhances readability rather than cluttering the response\n"
            + additional_instructions
        )

    return prompt


def create_summary_sort_prompt(query: str, summary_response: str, hint_sort: str) -> str:
    return (
        "You are a data transformation assistant. You are given a structured text response that contains a list of items, each with a numeric value (e.g., in dollars).\n\n"
        "Your ONLY task is to:\n"
        "- Extract all items that contain numeric values.\n"
        "- Parse each numeric value into a float, ignoring currency symbols like `$`, suffixes like `M` or `K`, and treating values in parentheses (e.g., `$(500.0)`) as negative.\n"
        "- Sort the items by the extracted float value in the direction specified in the hint.\n"
        "- Replace the original list in the text with a Markdown table containing the sorted items. The table should have appropriate headers and align data for easy readability.\n"
        "- Do NOT modify any other text in the response.\n\n"
        "### Response to Sort:\n"
        f"{summary_response}\n\n"
        "### Sorting Hint:\n"
        f"{hint_sort}\n\n"
        "### Rules:\n"
        "1. Extract the numeric value from each item. Ignore dollar signs, commas, 'M' or 'K' suffixes.\n"
        "2. Convert parentheses around dollar values (e.g., `$(144.78)M`) into negative numbers.\n"
        "3. Sort the list numerically using the sort order from the hint.\n"
        "4. Format negative values using parentheses in the final output (e.g., `$-144.78M` becomes `$(144.78)M`).\n"
        "5. Present the sorted items as a Markdown table with headers, not as a bullet list.\n"
        "6. Do not alter any non-list sections of the text (headings, explanations, glossary, etc.).\n"
        "7. Do not repeat the hint, query, or provide any extra commentary.\n"
        "8. Return ONLY the sorted response as a table, without any additional information."
    )
