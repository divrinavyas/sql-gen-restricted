import json
import numbers
import re
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from app.services.query_llama import PepXLlama


class BackendCallEvaluator:
    @staticmethod
    async def evaluate(
        payload,
        logger,
        auth_token,
        chat_history_instance,
    ) -> Tuple[bool, Optional[str], List[Dict]]:
        is_backend_call_needed = True
        rephrased_query = payload.query
        messages = []

        has_sql = True
        previous_user_query = None
        previous_rephrased_query = None
        previous_assistant_response = None

        # Fetch last 2 messages: expected to be 1 user + 1 assistant
        recent_messages = await chat_history_instance.get_conversation_messages(
            n_messages=30
        )

        messages = []
        if recent_messages and recent_messages.get("messages"):
            messages = sorted(
                recent_messages["messages"],
                key=lambda m: m.get("sentAt") or 0,
                reverse=True,
            )
            recent_messages["messages"] = messages

            for msg in messages:
                content = msg.get("content", {})
                role = msg.get("role")

                if role == "user":
                    if previous_user_query is None:
                        previous_user_query = content.get("user_query", None)
                    if previous_rephrased_query is None:
                        previous_rephrased_query = content.get("rephrased_query", None)
                elif role == "assistant":
                    if previous_assistant_response is None:
                        previous_assistant_response = content.get(
                            "backend_response", previous_assistant_response
                        )
                        groups_info = content.get("groups_info")
                        if isinstance(groups_info, list):
                            for group_info in groups_info:
                                queries = group_info.get("queries")
                                if not isinstance(queries, list):
                                    continue  # skip malformed group
                                for query in queries:
                                    if not isinstance(query, dict):
                                        continue  # skip malformed query
                                    if not query.get("sql_query"):
                                        has_sql = False
                                        break  # break out of queries loop
                                if not has_sql:
                                    break  # break out of groups loop

                # Early exit if both found
                if (
                    previous_user_query is not None
                    and previous_assistant_response is not None
                ):
                    break

            if has_sql:
                if (
                    previous_assistant_response.get("response_type")
                    != "ambiguity_clarification"
                ):
                    # Prepare LLM prompt
                    llm_prompt = should_call_backend_prompt(
                        query=payload.query,
                        previous_user_query=previous_user_query,
                        previous_rephrased_query=previous_rephrased_query,
                        previous_assistant_response=previous_assistant_response,
                    )
                    logger.debug(f"final should_call_backend_prompt: \n{llm_prompt}")

                    # LLM invocation
                    start_llm_timer = time.time()
                    restricted_llm = PepXLlama(
                        bearer_token=auth_token,
                        max_token=500,
                        temperature=0,
                        top_n=1,
                        logger=logger,
                    )
                    llm_decision_raw = await restricted_llm.invoke(llm_prompt)
                    llm_response_time = time.time() - start_llm_timer

                    logger.debug(f"LLM Response Time: {llm_response_time}")
                    logger.debug(
                        f"should_call_backend llm decision (raw): {llm_decision_raw}"
                    )

                    # Parse JSON safely
                    llm_response_str = llm_decision_raw.get("response", "")
                    if isinstance(llm_response_str, str):
                        try:
                            llm_decision = json.loads(
                                llm_response_str.strip().strip("`")
                            )
                            is_backend_call_needed = llm_decision.get(
                                "backend_call_needed", True
                            )
                            rephrased_query = llm_decision.get("rephrased_query", None)
                        except json.JSONDecodeError as e:
                            logger.error(f"Failed to parse LLM response as JSON: {e}")
                            raise ValueError("LLM did not return valid JSON.")
                    else:
                        raise ValueError("LLM response missing or not a string.")

        return is_backend_call_needed, rephrased_query, messages


def should_call_backend_prompt(
    query: str,
    previous_user_query: str,
    previous_rephrased_query: str,
    previous_assistant_response: Dict,
) -> str:
    return f"""
        You are a reasoning assistant helping determine whether a backend (e.g., SQL) call is necessary to answer a user's latest question.

        The user's latest question:
        "{query}"

        The previous user question:
        "{previous_user_query}"

        The previous user rephrased query:
        "{previous_rephrased_query}"

        The assistant's previous response (may include structured data like tables, summaries, or metrics):
        "{json.dumps(previous_assistant_response, indent=2)}"

        Your task:
        1. Decide whether the latest user question requires a new backend call or can be answered using the previous assistant response.
        2. If the question **can be answered without** another backend call:
        - Respond with the following JSON:
            {{
            "backend_call_needed": false,
            "rephrased_query": "<a fully self-contained and contextually complete version of the user's latest question>"
            }}
        3. If the question **requires a new backend call**:
        - Respond with the following JSON:
            {{
            "backend_call_needed": true
            }}

        Guidelines:
        - Only use context from the **previous user query** when rephrasing. Do **not** use values or data from the assistant's previous answer.
        - Do **not** mention SQL, databases, or the backend in your response.
        - Do **not** include any explanation — only return the required JSON.

        Example:

        Previous user query: "What is the net revenue of Pepsi in 2024 by country?"  
        Assistant response: *(returns a table of revenue by country)*  
        Current user query: "What is the sum of it?"  
        → Rephrased query: "What is the total net revenue for Pepsi in 2024 across all countries?"

        ** Critical **
        • If a query/conversation contains terms in quotes, the rephreased query must retain those terms exactly as they appear, including the quotes and word order.
        • If you encounter terms separated by / (e.g., food/bev/dairy), treat them as a single term or single unit rather than splitting them. Do not interpret the / as a delimiter indicating separate terms.

        Respond with a valid JSON only — do not wrap your response in quotes, code blocks, or markdown.
    """


async def process_previous_messages(
    messages: List[Dict[str, Any]],
    rephrased_query: str,
    auth_token: str,
    chat_history,
    logger,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], str, Any, List[Dict[str, Any]]]:
    ai_message_content = next(
        (msg.get("content", {}) for msg in messages if msg.get("role") == "assistant"),
        None,
    )

    backend_response = {
        "status": "success",
        "data": ai_message_content.get("backend_response"),
    }
    backend_response["data"]["message_id"] = str(uuid.uuid4())
    backend_response["data"]["framed_question"] = rephrased_query

    groups_info = chat_history.deserialize_group_info(
        ai_message_content.get("groups_info")
    )
    narrative_summary = ai_message_content.get("narrative_summary")
    sql_outputs = ai_message_content.get("sql_outputs")

    dataframes = {}
    prompt_lines = []
    all_calculation_results = []  # <-- NEW: collect all group calculation results

    for idx, group in enumerate(groups_info, 1):
        group_label = group.get("group_label", f"group_{idx}")

        try:
            sql_response = group.get("queries", [{}])[0].get("response", [])
            if isinstance(sql_response, pd.DataFrame):
                if sql_response.empty:
                    logger.warning(
                        f"Group {group_label} had no SQL response rows; skipping calculation."
                    )
                    continue
            else:
                if not sql_response:
                    logger.warning(
                        f"Group {group_label} had no SQL response rows; skipping calculation."
                    )
                    continue

            df = pd.DataFrame(sql_response)
            dataframes[f"df_{idx}"] = df

            prompt = (
                f"### group: {group_label}\n- Data:\n{df.to_string(index=False)}\n\n"
                f"{'-'*50}\nSuggested Calculation Expression:\n{rephrased_query}\n"
                f'Goal: Answer the question "{rephrased_query}" from the table above.'
            )

            calc_result, _ = await process_calculations_for_follow_up(
                auth_token=auth_token,
                data=prompt,
                logger=logger,
                dataframes={f"df_{idx}": df},
            )

            if not calc_result:
                logger.warning(
                    f"No calculation result returned for group {group_label}; skipping."
                )
                continue

            group["calculation_result"] = calc_result
            all_calculation_results.append(calc_result)  # <-- append here

            rows = calc_result.get("mathematical_analysis", {}).get(
                "custom_expression", []
            )

            if not rows:
                logger.warning(
                    f"No calculation rows found in calculation_result for group {group_label}; skipping."
                )
                continue

            df_calc = pd.DataFrame(rows)
            dataframes[f"df_calc_{idx}"] = df_calc

            prompt_lines.append(
                f"### group: {group_label}\n- calculation_result:\n{df_calc.to_string(index=False)}"
            )

        except Exception as e:
            logger.warning(
                f"Failed to generate or parse calculation_result for group {group_label}: {e}"
            )
            continue

    # Return the collected results as the last element
    return (
        backend_response,
        groups_info,
        narrative_summary,
        sql_outputs,
        all_calculation_results,
    )


async def process_calculations_for_follow_up(auth_token, data, logger, dataframes):
    prompt = f"""
    You are an expert data analyst assistant. You help generate valid and precise Pandas expressions for follow-up analysis using previously provided tabular data and user queries.

    ---

    **Input Structure:**

    - Input consists of one or more sections marked by `### group: X` where X is a group name.
    - Each section contains:
    - A `calculation_result` in markdown format representing a Pandas DataFrame.
    - A follow-up question (after the table), typically phrased like:  
        **Goal:** *Answer the question "...?" from the table above.*

    ---

    **Your Tasks:**

    1. Parse each markdown table as a Pandas DataFrame:
    - First group → `df1`, second group → `df2`, and so on.
    - Use `df1['Column Name']` format to refer to columns in expressions.

    2. Interpret the follow-up question carefully.
    - The question will refer to operations such as totals, comparisons, percentages, or filters.

    ---

    **Pandas Expression Rules (follow these precisely):**

    - Use `.sum()` to calculate the total of a numeric column.
    - Use `.mean()` to calculate the average.
    - Use `.str.contains('...')` to filter rows by text (case-sensitive unless stated).
    - Use `== '...'` for exact value matches in string columns.

    - For comparisons between groups:
    - Use `df1['col'] - df2['col']` for absolute differences.
    - Use `((df1['col'] - df2['col']) / df2['col']) * 100` for percentage change.
    - Use `(df1['col'] / df2['col']) * 100` for ratio or composition.

    - Always use square brackets for column names, e.g., `df1['Net_Revenue']`.

    - If the question asks for **total net revenue** (e.g., "sum of all net revenue"), and the DataFrame is already grouped (e.g., by 'BU'), **do not filter by 'BU'** — just sum the numeric column directly:
    - Correct >`df1['Net_Revenue'].sum()`
    - Incorrect > `df1[df1['BU'] == 'BU']['Net_Revenue'].sum()`

    ---

    **Output Format (required):**

    Respond with **only** a valid JSON object using this structure:

    {{"suggested_expression": "<VALID_PANDAS_EXPRESSION>"}}

    - Do not include any comments, markdown, line breaks, or explanation.
    - The output should be a single-line JSON object that can be parsed directly by `json.loads()`.

    ---

    **Input Data:**  
    {data}
    """

    start_time = time.time()
    llama = PepXLlama(
        bearer_token=auth_token,
        model="llama-3.3-70b-instruct",
        max_token=1000,
        temperature=0,
        top_n=1,
        logger=logger,
    )

    try:
        logger.debug("Prompt to LLM for follow-up math:\n" + prompt)
        response = await llama.invoke(prompt)
        llm_call_duration = time.time() - start_time

        response_str = str(response.get("response", ""))
        logger.debug("Raw LLM response: " + response_str)

        # Clean and parse JSON safely
        clean_str = response_str.replace("\n", "").replace("\t", "").strip()
        parsed = json.loads(clean_str)
        expression = parsed.get("suggested_expression", "")

        logger.debug("Evaluating expression: " + expression)
        local_dict = {"pd": pd, "np": np}
        # Map 'df_1' -> 'df1' etc.
        for k, v in dataframes.items():
            new_key = k.replace("df_", "df")
            local_dict[new_key] = v

        calc_start = time.time()
        result = eval(expression, {"__builtins__": {}}, local_dict)
        eval_duration = time.time() - calc_start

        # Normalize output results
        if isinstance(result, (int, float, np.number)):
            normalized_result = [{"key": "result", "result": float(result)}]
        elif isinstance(result, pd.Series):
            normalized_result = [
                {
                    "key": str(k),
                    "result": safe_float(v),
                }
                for k, v in result.items()
            ]
        elif isinstance(result, pd.DataFrame):
            rows = []
            for _, row in result.iterrows():
                row_dict = {}
                for col in result.columns:
                    val = row[col]
                    # Use safe_float for any numeric value, otherwise keep original (e.g. strings)
                    if isinstance(val, (int, float, np.number)):
                        val_out = safe_float(val)
                    else:
                        val_out = val
                    row_dict[col] = val_out
                rows.append(row_dict)
            normalized_result = rows
        else:
            normalized_result = [{"key": "result", "result": str(result)}]

        return {
            "mathematical_analysis": {
                "suggested_expression": expression,
                "custom_expression": normalized_result,
            },
            "original_data": data,
            "dataframes_used": list(local_dict.keys()),
            "llm_call_time_seconds": llm_call_duration,
            "expression_evaluation_time_seconds": eval_duration,
            "raw_llm_response": response_str,
        }, response_str

    except Exception as e:
        logger.error(f"Failed follow-up math eval: {e}", exc_info=True)
        return {
            "mathematical_analysis": {
                "suggested_expression": "",
                "custom_expression": [],
                "custom_expression_error": str(e),
            },
            "original_data": data,
            "dataframes_used": list(dataframes.keys()),
            "llm_call_time_seconds": None,
            "expression_evaluation_time_seconds": None,
            "raw_llm_response": f"Exception: {e}",
        }, f"Exception: {e}"


def safe_float(val):
    if pd.isna(val):
        return None
    if isinstance(val, numbers.Number):
        return float(val) if np.isfinite(val) else None
    return None
