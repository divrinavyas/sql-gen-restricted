import json
import numbers
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from app.models.query import BackendResponse, QueryPayload
from app.services.chat_history import ChatHistoryManager
from app.services.query_llama import PepXLlama


class BackendCallEvaluator:
    def __init__(self, payload: QueryPayload, chat_history: ChatHistoryManager, auth_token, logger):
        self.payload = payload
        self.chat_history = chat_history
        self.auth_token = auth_token
        self.logger = logger

    async def evaluate(
        self,
    ) -> Tuple[bool, Optional[str], Dict[str, Any]]:
        # Initialize defaults
        is_backend_call_needed = True
        seeking_help = False
        follow_up = False
        rephrased_query = self.payload.query
        context_bundle = {}

        previous_user_query = None
        previous_rephrased_query = None
        previous_assistant_response = None

        dataframes = {}
        prompt_lines = []

        # Fetch recent messages
        recent_messages = await self.chat_history.get_conversation_messages(n_messages=30)
        first_message_flag = True if recent_messages is None else False

        if recent_messages and recent_messages.get("messages"):
            messages = sorted(
                recent_messages["messages"],
                key=lambda m: m.get("sentAt") or 0,
                reverse=True,
            )

            for msg in messages:
                content = msg.get("content", {})
                role = msg.get("role")

                if role == "user":
                    if previous_user_query is None:
                        previous_user_query = content.get("user_query")
                        context_bundle["previous_user_query"] = previous_user_query

                    if previous_rephrased_query is None:
                        previous_rephrased_query = content.get("rephrased_query")
                        context_bundle["previous_rephrased_query"] = previous_rephrased_query

                elif role == "assistant" and previous_assistant_response is None:
                    previous_assistant_response = content

                    keys = [
                        "backend_response",
                        "summary_response",
                        "groups_info",
                        "narrative_summary",
                        "sql_outputs",
                        "group_calculations_results",
                    ]

                    # Extract previous context items from assistant content
                    context_bundle.update(
                        {
                            f"previous_{key}": content.get(
                                key,
                                (
                                    {}
                                    if key
                                    in (
                                        "group_calculations_results",
                                        "backend_response",
                                        "summary_response",
                                    )
                                    else []
                                ),
                            )
                            for key in keys
                        }
                    )

                    # Now process previous_groups_info into DataFrames and strings
                    dataframes = {}
                    prompt_lines = []
                    df_counter = 1
                    for i, group in enumerate(context_bundle.get("previous_groups_info", []), 1):
                        group_label = group.get("group_label", f"group_{i}")
                        if group_label not in dataframes:
                            dataframes[group_label] = {}

                        df_string = ""
                        try:
                            for query in group.get("queries", [{}]):
                                user_q = query.get("user_query", "unknown query")
                                df_string += f"# this dataframe represents: {user_q}\n"
                                sql_response = query.get("response", [])
                                if isinstance(sql_response, pd.DataFrame):
                                    if sql_response.empty:
                                        self.logger.warning(f"Group {group_label} had no SQL response rows; skipping calculation.")
                                        continue
                                else:
                                    if not sql_response:
                                        self.logger.warning(f"Group {group_label} had no SQL response rows; skipping calculation.")
                                        continue

                                df = pd.DataFrame(sql_response)
                                df_name = f"df{df_counter}"
                                dataframes[group_label][df_name] = df
                                df_string += f"# dataframe name: {df_name}\n{df.to_string(index=False)}\n\n"
                                df_counter += 1  # increment globally

                            prompt_lines.append(f"### group: {group_label}\n{df_string}")

                        except Exception as e:
                            self.logger.warning(f"Failed to process group {group_label}: {e}")
                            continue

                # Exit early once both user query and assistant response are found and processed
                if previous_user_query is not None and previous_assistant_response is not None:
                    break

        prompt_lines_str = "\n".join(prompt_lines) if prompt_lines else "# No previous data available."

        # Add processed info into context_bundle
        context_bundle.update({"previous_dataframes": dataframes, "prompt_lines": prompt_lines_str})

        # Check if there are any dataframes with rows
        dataframes_present = any(isinstance(df, pd.DataFrame) and not df.empty for group_dfs in context_bundle.get("previous_dataframes", {}).values() for df in group_dfs.values())
        previous_response_type = context_bundle.get("previous_backend_response", {}).get("response_type")

        # TODO - Test question "How can I ask about NetRevenue in Europe?" isn't working as expected
        self.logger.info(f"AI Help : Checking if backend call is needed where {dataframes_present} and {previous_response_type}")

        # if dataframes_present and previous_response_type not in exclude_intent:
        if dataframes_present and previous_response_type in ["sql", "complex_metrics_sql"]:
            # Prepare LLM prompt
            llm_prompt = self.should_call_backend_prompt(
                query=self.payload.query,
                context_bundle=context_bundle,
            )
            self.logger.debug(f"final should_call_backend_prompt: \n{llm_prompt}")

            # LLM invocation
            start_llm_timer = time.time()
            restricted_llm = PepXLlama(
                bearer_token=self.auth_token,
                max_token=500,
                temperature=0,
                top_n=1,
                logger=self.logger,
            )
            llm_decision_raw = await restricted_llm.invoke(llm_prompt)
            llm_response_time = time.time() - start_llm_timer

            self.logger.debug(f"LLM Response Time: {llm_response_time}")
            self.logger.debug(f"should_call_backend llm decision (raw): {llm_decision_raw}")

            # Parse JSON safely
            llm_response_str = llm_decision_raw.get("response", "")
            if isinstance(llm_response_str, str):
                try:
                    llm_decision = json.loads(llm_response_str.strip().strip("`"))
                    is_backend_call_needed = llm_decision.get("backend_call_needed", True)
                    seeking_help = llm_decision.get("seeking_help", False)
                    rephrased_query = llm_decision.get("rephrased_query") or self.payload.query
                except json.JSONDecodeError as e:
                    self.logger.error(f"Failed to parse LLM response as JSON: {e}")
                    raise ValueError("LLM did not return valid JSON.")
            else:
                raise ValueError("LLM response missing or not a string.")

        self.logger.info(f"Is user seeking help? {seeking_help}")

        if seeking_help or first_message_flag:
            # Either its a first query in conversation or the user's intent is to seek help
            ai_help = AIHelper(self.auth_token, self.logger, first_message_flag)
            ai_help_response = await ai_help.process_query_for_help(user_query=self.payload.query)
            self.logger.info(f"AI Help : process_query_for_help response: {ai_help_response}")

            if ai_help_response:
                context_bundle["ai_help_response"] = ai_help_response
                context_bundle["response_type"] = "ai_help"

        if is_backend_call_needed:
            follow_up = False
        elif seeking_help:
            follow_up = False
        else:
            follow_up = True

        return follow_up, rephrased_query, context_bundle

    def should_call_backend_prompt(
        self,
        query: str,
        context_bundle: Dict[str, Any],
    ) -> str:
        # NOTE -  Prompt changed to return if the query is seeking help or requesting for backend call or not
        return f"""
            You are a reasoning assistant helping determine if the users's latest question's intent is to seek help about the tool or its
            capability, usage, scope and details. When its not a help seeking query then determine whether a backend (e.g., SQL) call is
            necessary to answer a user's latest question and when the backend call is not required

            The user's latest question:
            "{query}"

            The previous user question:
            "{context_bundle.get("previous_user_query", "")}"

            The previous user rephrased query:
            "{context_bundle.get("previous_rephrased_query", "")}"

            The dataframes previously extracted and processed (with descriptions):
            "{context_bundle.get("prompt_lines", "")}"

            Your task:
            1. Determine if the user is **seeking help about how to use the tool or any enquiry about tool's capability or its contents** through the latest question
            2. If the intent of question is **to seek help about the tool or how to frame question** 
            - Append {{"seeking_help": true}} to following JSON else with {{"seeking_help": false}}
            3. Decide whether the latest user question requires a new backend call or can be answered using the previous assistant response.
            4. If the question **can be answered without** another backend call:
            - Respond with the following JSON:
                {{
                "backend_call_needed": false,
                "rephrased_query": "<a fully self-contained and contextually complete version of the user's latest question>"
                }}
            5. If the question **requires a new backend call** then:
            - Respond with the following JSON:
                {{
                "backend_call_needed": true
                }}

            Guidelines:
            - Only use context from the **previous user query** when rephrasing. Do **not** use values or data from the assistant's previous answer.
            - Do **not** mention SQL, databases, or the backend in your response.
            - Do **not** include any explanation — only return the required JSON.
            - Definition of **seeking help** is to seek for a response that can help user to understand more about the tool or how to use it.
            - Sometimes the help seeking queries can even focus on information like available finance metrics, schemas, troubleshoot and other support.
            - Sometimes questions are just rephrased in a different tone or language; these queries do not require a backend call.
            - If the question is wrt to scaling, i.e., output in thousands, millions, billions, absolute etc., we NEED a backend call.

            Example:
            Previous user query: "What is the net revenue of Pepsi in 2024 by country?"
            Assistant response: *(returns a table of revenue by country)*
            Current user query: "What is the sum of it?"
            → Rephrased query: "What is the total net revenue for Pepsi in 2024 across all countries?"

            Examples of Help seeking queries:
            Question: "Would you mind helping me run a query for GrossSales by business unit?"
            Question: "Could you guide me through to compare month on month revenue across sectors?"
            Question: "Please assist me in finding last quarter’s NOPBT figures."
            Question: "How can I get the YTD NetRevenue for EMEA?"
            Question: "How should I ask about net revenues?"
            Question: "What can I know about Gross Profit?"
            Question: "How can I access the Sector wise plan details?"
            Question: "How should I ask for YoY growth for PBNA?"

            ** Critical **
            • If a query/conversation contains terms in quotes, the rephrased query must retain those terms exactly as they appear, including the quotes and word order.
            • If you encounter terms separated by / (e.g., food/bev/dairy), treat them as a single term or single unit rather than splitting them. Do not interpret
                the / as a delimiter indicating separate terms.

            Respond with a valid JSON only — do not wrap your response in quotes, code blocks, or markdown.
        """


async def process_previous_messages(
    auth_token: str,
    query: str,
    rephrased_query: str,
    context_bundle,
    logger,
) -> Tuple[BackendResponse, List[Dict[str, Any]], str, Any, List[Dict[str, Any]]]:
    calc_result = context_bundle.get("previous_group_calculations_results", {})

    if not query == context_bundle.get("previous_user_query", ""):
        final_prompt = context_bundle.get("prompt_lines", "")
        final_prompt += f"\n\n# Goal: Answer the following question from the table(s) above.\n{rephrased_query}"

        calc_result, _ = await process_calculations_for_follow_up(
            auth_token=auth_token,
            data=final_prompt,
            dataframes=context_bundle.get("previous_dataframes", None),
            logger=logger,
        )

    # Return the collected results as the last element
    return (
        BackendResponse(status="success", data=context_bundle.get("previous_backend_response")),
        context_bundle.get("previous_groups_info"),
        context_bundle.get("previous_narrative_summary"),
        context_bundle.get("previous_sql_outputs"),
        calc_result,
    )


async def process_calculations_for_follow_up(auth_token, data, dataframes, logger):
    prompt = f"""
        You are an expert data analyst assistant. You help generate valid and precise Pandas expressions for follow-up analysis using previously provided tabular data and user queries.

        ---

        **Input Structure:**

        - The input contains **one or more groups**, each starting with a header: ### group: <group_label>
        - Each group includes:
            - One or more dataframes, each described as follows:
                - A description line:
                    ```
                    # this dataframe represents: <description>
                    ```
                - A dataframe name line:
                    ```
                    # dataframe name: dfX
                    ```
                - A printed preview of the dataframe (from `df.to_string()`).
        - A goal line:
            ```
            # Goal: Answer the following question from the table(s) above.
            <natural language question>
            ```

        ---

        **Your Tasks:**

        For each group:

        1. Understand the provided dataframes and their descriptions. The dataframes (`df1`, `df2`, etc.) correspond exactly to these tables.
        2. Analyze the follow-up question related to the group(s) carefully. The question may refer to totals, comparisons, percentages, filters, or combining data from multiple groups.
        3. Generate valid Pandas code that uses the provided dataframe names (e.g., `df1`, `df2`, ...).
        4. Assume `pandas as pd` and that the dataframes are already defined.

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
        - Correct: `df1['Net_Revenue'].sum()`
        - Incorrect: `df1[df1['BU'] == 'BU']['Net_Revenue'].sum()`
        - Do not modify data for scaling-related questions (e.g., output in thousands, millions). Simply return the original dataframe(s), such as 'df1'.
        - Always align with the goal described in the Input Data section when generating pandas expressions.
        - Never fabricate pandas expressions — only use logic explicitly mentioned in the query.
        - If the answer is directly available from the dataframe(s), return them as-is (e.g., 'df1') without modification.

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
        model="llama-3.3-70b-optimized",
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

        for group_name, dfs_in_group in dataframes.items():
            if not isinstance(dfs_in_group, dict):
                logger.warning(f"Skipping unexpected group: {group_name}")
                continue

            for df_name, df in dfs_in_group.items():
                if df_name.startswith("df") and df_name[2:].isdigit():
                    local_dict[df_name] = df
                else:
                    logger.warning(f"Skipping unexpected dataframe name: {df_name}")

        retries = 0
        max_retries = 3
        result = None
        expression_error = None

        while retries < max_retries:
            try:
                calc_start = time.time()
                result = eval(expression, {"__builtins__": {}}, local_dict)
                eval_duration = time.time() - calc_start
                break  # success
            except Exception as e:
                logger.warning(f"Eval error on attempt {retries + 1}: {e}")
                expression_error = str(e)
                retries += 1
                if retries >= max_retries:
                    break

                # Retry with new prompt including error feedback
                retry_prompt = prompt + f"\n\n# The previous expression failed with error:\n{expression_error}\n" + f"# The failed expression was:\n{expression}"

                logger.debug("Retrying with updated prompt:\n" + retry_prompt)
                response = await llama.invoke(retry_prompt)
                response_str = str(response.get("response", ""))
                clean_str = response_str.replace("\n", "").replace("\t", "").strip()
                parsed = json.loads(clean_str)
                expression = parsed.get("suggested_expression", "")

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
                "calculations": {"custom_expression": normalized_result},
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
                "calculations": {"custom_expression": ""},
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


class AIHelper:
    def __init__(self, auth_token, logger, is_first_message=False):
        self.auth_token = auth_token
        self.logger = logger
        self.is_first_message = is_first_message

    async def process_unprofessional_query(self, user_query: str):
        self.logger.debug("AI Help : Processing unprofessional query")
        unprofessional_query_prompt = self._get_unprofessional_query_response_prompt(query=user_query)
        unprofessional_query_response = await self._call_llm_service(unprofessional_query_prompt)
        self.logger.debug(f"AI Help : process_unprofessional_query response: {unprofessional_query_response}")
        if not unprofessional_query_response:
            return "Unable to provide help response to this query."
        return unprofessional_query_response if isinstance(unprofessional_query_response, str) else unprofessional_query_response.get("comment", None)

    async def process_query_for_help(self, user_query: str) -> str:
        if self.is_first_message:
            help_intent_prompt = self._is_user_seeking_help_prompt(query=user_query)

            self.logger.debug("AI Help : Sending the prompt to Llama for Intent recognition !")
            help_intent_response = await self._call_llm_service(help_intent_prompt)
            if (not help_intent_response) or ("false" in help_intent_response):
                return None

        self.logger.debug("AI Help : Sending the prompt to Llama for Help related response !")
        help_prompt = self._get_help_response_prompt(query=user_query)
        help_response = await self._call_llm_service(help_prompt)

        if not help_response:
            return "Unable to provide help response to this query."
        return help_response

    async def _call_llm_service(self, llm_prompt: str) -> Dict:
        self.logger.debug(f"AI Help : Sending the prompt to Llama: \n{llm_prompt}")

        # LLM invocation
        start_llm_timer = time.time()
        restricted_llm = PepXLlama(
            bearer_token=self.auth_token,
            max_token=3000,
            temperature=0,
            top_n=1,
            logger=self.logger,
        )
        llm_decision_raw = await restricted_llm.invoke(llm_prompt)
        llm_response_time = time.time() - start_llm_timer

        self.logger.debug(f"AI Help : LLM Response Time: {llm_response_time}")
        self.logger.debug(f"AI Help : Raw response from Llama 3.3 (raw) :: {type(llm_decision_raw)} :: {llm_decision_raw.get('response', None)}")

        return llm_decision_raw.get("response", None)

    def _is_user_seeking_help_prompt(self, query: str) -> str:
        intent_prompt = f"""
            # AI Financial Analyst Assistant - Intent Classification

            ## Overview
            Analyze the user's query to determine the intent behind the question is to seek help about the tool and its capabilities or
            a direct help / support required in using the tool. You are an AI financial analyst assistant specializing in business dashboards,
            particularly Tableau dashboards, which allow users to apply various filters to refine data views.

            ## Response Format
            Provide your response in **String format** as follows:
                "seeking_help : <true / false>"

            ## Intent Classification Guidelines
            Use when asking for:
            - **Direct help**: "help", "need help", "assistance", "support", "guidance", "support", "can you help", "may I ask", "guide", "assist"
            - **Resource or Info**: "information", "details", "show me", "how can I get"
            - **tool capability**: "What can this tool do"

            ## Examples:
            Question: "Would you mind helping me run a query for GrossSales by business unit?"
            Response: "seeking_help : true"
            Question: "Could you guide me through to compare month on month revenue across sectors?"
            Response: "seeking_help : true"
            Question: "Please assist me in finding last quarter’s NOPBT figures."
            Response: "seeking_help : true"
            Question: "How can I get the YTD NetRevenue for EMEA?"
            Response: "seeking_help : true"
            Question: "How should I ask about net revenues?"
            Response: "seeking_help : true"
            Question: "What can I know about Gross Profit?"
            Response: "seeking_help : true"
            Question: "How can I access the Sector wise plan details?"
            Response: "seeking_help : true"
            Question: "How should I ask for YoY growth for PBNA?"
            Response: "seeking_help : true"
            Question: "What is the NetRevenue of Tukrey BU in 2024 split by Quarter"
            Response: "seeking_help : false"

            Now, analyze the following query for intent:
            {query}
        """

        return intent_prompt

    def _get_help_response_prompt(self, query: str) -> str:
        ai_help_file_path = "../../docs/aihelp.md"
        ai_help_content = ""

        try:
            with open(ai_help_file_path, "r") as f:
                ai_help_content = f.read()
        except FileNotFoundError:
            self.logger.debug(f"FileNotFound Error: The AI Help file '{ai_help_file_path}' was not found.")
            ai_help_content = """
                # 1. Introduction

                CockpitGPT empowers users to interact with the company’s financial data and Cockpit dashboards using simple, natural language queries. Whether you’re looking for a quick definition or the latest financial performance, the chat application connects you with the right data from our backend databases (separated into Functional Areas) and Cockpit Tableau dashboards.

                **Key Features:**
                - Retrieve definitions of core financial metrics or dimensional data
                - Identify Cockpit dashboards that visualize the data you’re seeking
                - Perform calculations such as growth rates and comparisons
                - Simple, conversational interface—no SQL or dashboard navigation required

                **Intended Users:**  
                Cockpit users: financial analysts, business managers, executives, and anyone needing quick access to company financial information.

                **Data Sources:**
                - **Databases:** Mainly SPOT data: Summarized financial data, split into functional areas.
                - **Dashboards:** Cockpit Tableau-based visualizations and reports.

                ---

                # 2. What Can I Ask About?

                CockpitGPT supports three main types of questions:

                1. **Definitions:**  
                Ask for explanations / definitions of financial terms or metrics.  
                *Example:*  
                “What is Net Revenue?”

                2. **Data/Dashboard Retrieval:**  
                Ask for numbers, breakdowns, or dashboard recommendations.  
                *Example:*  
                “What is Net Revenue in EMEA in 2024 by BU?”

                3. **Calculations:**  
                Request calculations that require combining or comparing multiple data points.  
                *Example:*  
                “What is the growth in Net Revenue in EMEA in 2024?”

                You can ask about:
                - Any financial metric available in our system
                - Data broken down by Region, BU, OU, time period, etc.
                - Information available in our Cockpit Tableau dashboards
                - Metrics from the Actuals, Plan, Forecasts, these are in the format PxF where 'x' is the period of the Forecast you want to use (e.g. What is the All OpEx in Europe in P8 from P5F?)

                ---

                # 3. How to Ask Questions

                **Natural Language:**  
                You don’t need to use templates. Just type your question as you’d ask a colleague.

                **Some examples:**

                **Definition:**  
                - “What is Gross Margin?”
                - “Define OPEX.”

                **Data Retrieval:**  
                - “Show me Net Revenue by OU for Q1 2024.”
                - “What was the Gross Profit in North America in 2024?”

                **Dashboard Lookup:**  
                - “Which dashboards show Operating Expenses by region?”

                **Calculation:**  
                - “What is the All OpEx in P5 of 2024 and is it better or worse than Plan?”
                - “What is the Growth in COGS for P5 of 2025?”

                **Best Practices:**
                - Specify the metric(s) you care about, do not use more than 3 metrics
                - If specifying multiple metrics, they should be basic data retrieval, not calculations
                - Include filters (year, Region, BU) if needed
                - For calculations, be clear about what you want compared or computed

                ---

                # 4. Available Metrics and Schemas

                **How to see available metrics:**  
                Ask: “What metrics can I ask about?”  
                Or: “What metrics are available in [Schema Name]?”  
                *e.g.,* “What metrics are available in P&L?”

                **Common Schemas (Databases):**
                - P&L (Cockpit 1.0 P&L and NOPBT)
                - FLNA Topline (FLNA Topline 2.0)

                **Dashboards:**  
                Cockpit Tableau dashboards visualize metrics across various breakdowns.  
                Ask: “Which dashboards cover Net Revenue?”

                **Tip:**  
                The application can provide lists of all metrics or those available in a specific schema or dashboard.

                ---

                # 5. How the System Works

                **Three Types of Queries:**

                **Definition:**  
                The system searches a glossary and returns the official definition of your term.

                **Data/Dashboard Retrieval:**  
                Your question is converted into a SQL query to retrieve the data from the relevant schema(s).  
                The system also checks Cockpit dashboard metadata and suggests relevant Cockpit Tableau dashboards.  
                The raw results are summarized for you.

                **Calculation:**  
                The system breaks down your request into two or more queries (for each required data point).  
                Each query is run, then the system (using an LLM) combines the results according to your calculation (e.g. growth, difference).  
                Final answer is presented in plain language, with supporting numbers.

                **Behind the Scenes:**  
                The chat application uses an advanced language model (LLM) to understand your question and summarize results.  
                The system automatically matches your request to the best data source and visual assets.

                ---

                # 6. Best Practices & Tips

                - **Be Specific:** Include dimensions (year, business unit, region) if you want filtered results.
                - **Use Known Metrics:** Try to use metric names as they appear in dashboards or reports.
                - **Start Simple:** If your first attempt doesn’t yield the answer you expect, try a simpler question or ask for help.
                - **Explore:** If unsure what to ask, start with “What can I ask about?” or “What dashboards are available?”

                **If you get a confusing answer:**
                - Try rephrasing your question
                - Check for typos in metric or schema names
                - For complex terms, enclose in quotes (e.g. What is the "NCI ex Fx" in EMEA in 2024?)
                - Ask for help or clarification

                ---

                # 7. Glossary and Definitions

                To get the definition of any financial term, simply ask:  
                “What is [term]?”  
                “Define [term]”  
                *e.g.,* "What it Net Revenue?"

                The system will return the official company definition from our financial glossary.

                ---

                # 8. Frequently Asked Questions (FAQs)

                **Q: What if my question isn’t understood?**  
                A: Try rephrasing, using a different metric name, enclosing complex terms in quotes, or specifying more details.

                **Q: How up-to-date is the data?**  
                A: Most data sources are updated daily.

                **Q: Can I export or download data?**  
                A: Currently, data can be viewed in chat, it cannot be exported

                **Q: Who do I contact for more help?**  
                A: Contact [CockpitGPT@pepsico.com].

                ---

                # 9. Troubleshooting & Support

                If you get an error message:  
                Try rewording your question. If the error persists, contact support.

                To report an issue:  
                Email [CockpitGPT@pepsico.com] or use the in-app feedback feature.

                ---

                # 10. Appendices

                **A. List of All Metrics**  
                ***P&L Schema: Metrics***
                - A&M
                - All OpEx
                - All other Income
                - COGS
                - CTS (S&D + D&A)
                - Commodities
                - Distribution
                - FG/Copack
                - G&A
                - Gross Profit
                - Gross Sales
                - JV Income
                - MC
                - MOH/Other
                - NOPBT
                - Net Revenue
                - OI/(OE)
                - Other Expense
                - S&D
                - Selling
                - Trade Spend
                - Volumes
                - Volumes CUS

                **P&L Schema: NOPBT CoC Metrics**
                - COGS Inflation
                - COGS Inflation ex Fx
                - COGS Productivity
                - CoC Volume
                - CoMan Fx
                - CoMan Inflation
                - CoMan Investments
                - CoMan Productivity
                - CoMan/GP Fx
                - CoMan/GP Inflation ex Fx
                - GP Fx
                - GP Inflation
                - GP Investments
                - GP Productivity
                - Investments
                - Make Inflation
                - Make Productivity
                - Market Investments
                - Mix
                - NCI
                - NCI Investments
                - NCI ex Fx
                - Net COGS Inflation
                - Net OpEx Inflation
                - Net Rate Inflation
                - OpEx Inflation
                - OpEx Productivity
                - Other/M&A
                - Pricing
                - Rate Inflation

                ***FLNA Topline: Metrics***
                - Consumption Units
                - Coupons
                - Distributor Discounts
                - Gross Sales
                - Net Cases
                - Net Revenue
                - On-Shelf Units
                - Stales
                - Ticket Sales
                - Trade Spend
                - Volumes

                **B. Example Queries**  
                - “Show me Net Revenue for APAC in 2024.”
                - “What is the Growth in Gross Margin for EMEA in 2024?”
                - “Which dashboards cover Gross Sales by Product Line?”

                ---

            """
        except Exception as e:
            self.logger.info(f"AI Help : An error occurred: {e}")

        return f"""
            You are a helpful support assistant for a chat application built for an organisation's financial data retreival needs. Below is the
            application’s help documentation in markdown format, followed by an example and then the user's question.

            Your task:
            1. Answer the user's question naturally and conversationally, as if you are an expert who knows the product well.
            2. Use the information from the help file, but do not explicitly mention the help file, quoting, or referencing it.
            3. Do not use phrases like "According to the help file..." or "The documentation says...". Just answer directly, as you would if you knew the answer from experience.
            4. Make sure the answer helps the user to learn about the product's capability and capacity mentioned in the help file.
            5. Emphasize on the entities required in construction of a meaningful question.
            6. If the answer cannot be found in the help file, state honestly that the information is not available, **do not make anything up**.
            7. Make sure to confine your answers to the information provided in the help file and not make things up.

            Help File:
            {ai_help_content}

            Example Question with Answer:
            - Question : "How should I ask about net revenues?"
            - Answer : ""If you want to ask about net revenues, you can simply type your question in a natural,
                        conversational way—just like you’d ask a colleague.

                        For example, you could say:
                        •'What is Net Revenue for 2024?'
                        •'Show me Net Revenue by region for Q1 2024.'
                        •'What was Net Revenue in Europe last year?'
                        •'Which dashboards show Net Revenue?'

                        If you want to filter by things like year, region, or business unit, just include those details in your question.
                        You don’t need to use any special format or template—the system understands plain language. If you’re interested in a calculation,
                        you can ask things like, 'What is the growth in Net Revenue for APAC in 2024?'
                        Just be specific about what you want, and the chat will guide you to the right data or dashboard.
                        If you’re ever unsure, you can also ask, 'What metrics can I ask about?'' or 'Which dashboards cover Net Revenue?'
            ""
            - Quesiton : "How should I ask for YoY growth for PBNA?"
            - Answer : ""If you want to ask for year-over-year (YoY) growth for PBNA, you can do so in a straightforward, conversational way.
                        Just specify the metric you’re interested in (for example, Net Revenue, Gross Profit, or any other available metric),
                        mention PBNA as the business unit, and indicate the time period you want to compare.

                        Here are some examples of how you might phrase your question:

                        - 'What is the YoY growth in Net Revenue for PBNA in 2024?'
                        - 'Show me the year-over-year growth in Gross Profit for PBNA.'
                        - 'What is the growth in Operating Expenses for PBNA compared to last year?'

                        The key is to include:
                        - The metric you want to analyze (e.g., Net Revenue, Gross Profit, OpEx)
                        - The business unit (PBNA)
                        - The time period (year, or specific years if you want to compare)

                        You don’t need to use any special format—just ask naturally. If you want to see which metrics are available for PBNA, you can also ask,
                        “What metrics can I ask about for PBNA?” This will help you choose the right metric for your growth calculation.

                        Let me know if you want help with a specific metric or time period!
            ""
            ---

            User's question:
            "{query}"
        """

    def _get_unprofessional_query_response_prompt(self, query: str) -> str:
        ai_help_file_path = "../../docs/aihelp.md"
        ai_help_content = ""

        try:
            with open(ai_help_file_path, "r") as f:
                ai_help_content = f.read()
        except FileNotFoundError:
            self.logger.debug(f"FileNotFound Error: The AI Help file '{ai_help_file_path}' was not found.")
            ai_help_content = """
                # 1. Introduction

                CockpitGPT empowers users to interact with the company’s financial data and Cockpit dashboards using simple, natural language queries. Whether you’re looking for a quick definition or the latest financial performance, the chat application connects you with the right data from our backend databases (separated into Functional Areas) and Cockpit Tableau dashboards.

                **Key Features:**
                - Retrieve definitions of core financial metrics or dimensional data
                - Identify Cockpit dashboards that visualize the data you’re seeking
                - Perform calculations such as growth rates and comparisons
                - Simple, conversational interface—no SQL or dashboard navigation required

                **Intended Users:**  
                Cockpit users: financial analysts, business managers, executives, and anyone needing quick access to company financial information.

                **Data Sources:**
                - **Databases:** Mainly SPOT data: Summarized financial data, split into functional areas.
                - **Dashboards:** Cockpit Tableau-based visualizations and reports.

                ---

                # 2. What Can I Ask About?

                CockpitGPT supports three main types of questions:

                1. **Definitions:**  
                Ask for explanations / definitions of financial terms or metrics.  
                *Example:*  
                “What is Net Revenue?”

                2. **Data/Dashboard Retrieval:**  
                Ask for numbers, breakdowns, or dashboard recommendations.  
                *Example:*  
                “What is Net Revenue in EMEA in 2024 by BU?”

                3. **Calculations:**  
                Request calculations that require combining or comparing multiple data points.  
                *Example:*  
                “What is the growth in Net Revenue in EMEA in 2024?”

                You can ask about:
                - Any financial metric available in our system
                - Data broken down by Region, BU, OU, time period, etc.
                - Information available in our Cockpit Tableau dashboards
                - Metrics from the Actuals, Plan, Forecasts, these are in the format PxF where 'x' is the period of the Forecast you want to use (e.g. What is the All OpEx in Europe in P8 from P5F?)

                ---

                # 3. How to Ask Questions

                **Natural Language:**  
                You don’t need to use templates. Just type your question as you’d ask a colleague.

                **Some examples:**

                **Definition:**  
                - “What is Gross Margin?”
                - “Define OPEX.”

                **Data Retrieval:**  
                - “Show me Net Revenue by OU for Q1 2024.”
                - “What was the Gross Profit in North America in 2024?”

                **Dashboard Lookup:**  
                - “Which dashboards show Operating Expenses by region?”

                **Calculation:**  
                - “What is the All OpEx in P5 of 2024 and is it better or worse than Plan?”
                - “What is the Growth in COGS for P5 of 2025?”

                **Best Practices:**
                - Specify the metric(s) you care about, do not use more than 3 metrics
                - If specifying multiple metrics, they should be basic data retrieval, not calculations
                - Include filters (year, Region, BU) if needed
                - For calculations, be clear about what you want compared or computed

                ---

                # 4. Available Metrics and Schemas

                **How to see available metrics:**  
                Ask: “What metrics can I ask about?”  
                Or: “What metrics are available in [Schema Name]?”  
                *e.g.,* “What metrics are available in P&L?”

                **Common Schemas (Databases):**
                - P&L (Cockpit 1.0 P&L and NOPBT)
                - FLNA Topline (FLNA Topline 2.0)

                **Dashboards:**  
                Cockpit Tableau dashboards visualize metrics across various breakdowns.  
                Ask: “Which dashboards cover Net Revenue?”

                **Tip:**  
                The application can provide lists of all metrics or those available in a specific schema or dashboard.

                ---

                # 5. How the System Works

                **Three Types of Queries:**

                **Definition:**  
                The system searches a glossary and returns the official definition of your term.

                **Data/Dashboard Retrieval:**  
                Your question is converted into a SQL query to retrieve the data from the relevant schema(s).  
                The system also checks Cockpit dashboard metadata and suggests relevant Cockpit Tableau dashboards.  
                The raw results are summarized for you.

                **Calculation:**  
                The system breaks down your request into two or more queries (for each required data point).  
                Each query is run, then the system (using an LLM) combines the results according to your calculation (e.g. growth, difference).  
                Final answer is presented in plain language, with supporting numbers.

                **Behind the Scenes:**  
                The chat application uses an advanced language model (LLM) to understand your question and summarize results.  
                The system automatically matches your request to the best data source and visual assets.

                ---

                # 6. Best Practices & Tips

                - **Be Specific:** Include dimensions (year, business unit, region) if you want filtered results.
                - **Use Known Metrics:** Try to use metric names as they appear in dashboards or reports.
                - **Start Simple:** If your first attempt doesn’t yield the answer you expect, try a simpler question or ask for help.
                - **Explore:** If unsure what to ask, start with “What can I ask about?” or “What dashboards are available?”

                **If you get a confusing answer:**
                - Try rephrasing your question
                - Check for typos in metric or schema names
                - For complex terms, enclose in quotes (e.g. What is the "NCI ex Fx" in EMEA in 2024?)
                - Ask for help or clarification

                ---

                # 7. Glossary and Definitions

                To get the definition of any financial term, simply ask:  
                “What is [term]?”  
                “Define [term]”  
                *e.g.,* "What it Net Revenue?"

                The system will return the official company definition from our financial glossary.

                ---

                # 8. Frequently Asked Questions (FAQs)

                **Q: What if my question isn’t understood?**  
                A: Try rephrasing, using a different metric name, enclosing complex terms in quotes, or specifying more details.

                **Q: How up-to-date is the data?**  
                A: Most data sources are updated daily.

                **Q: Can I export or download data?**  
                A: Currently, data can be viewed in chat, it cannot be exported

                **Q: Who do I contact for more help?**  
                A: Contact [CockpitGPT@pepsico.com].

                ---

                # 9. Troubleshooting & Support

                If you get an error message:  
                Try rewording your question. If the error persists, contact support.

                To report an issue:  
                Email [CockpitGPT@pepsico.com] or use the in-app feedback feature.

                ---

                # 10. Appendices

                **A. List of All Metrics**  
                ***P&L Schema: Metrics***
                - A&M
                - All OpEx
                - All other Income
                - COGS
                - CTS (S&D + D&A)
                - Commodities
                - Distribution
                - FG/Copack
                - G&A
                - Gross Profit
                - Gross Sales
                - JV Income
                - MC
                - MOH/Other
                - NOPBT
                - Net Revenue
                - OI/(OE)
                - Other Expense
                - S&D
                - Selling
                - Trade Spend
                - Volumes
                - Volumes CUS

                **P&L Schema: NOPBT CoC Metrics**
                - COGS Inflation
                - COGS Inflation ex Fx
                - COGS Productivity
                - CoC Volume
                - CoMan Fx
                - CoMan Inflation
                - CoMan Investments
                - CoMan Productivity
                - CoMan/GP Fx
                - CoMan/GP Inflation ex Fx
                - GP Fx
                - GP Inflation
                - GP Investments
                - GP Productivity
                - Investments
                - Make Inflation
                - Make Productivity
                - Market Investments
                - Mix
                - NCI
                - NCI Investments
                - NCI ex Fx
                - Net COGS Inflation
                - Net OpEx Inflation
                - Net Rate Inflation
                - OpEx Inflation
                - OpEx Productivity
                - Other/M&A
                - Pricing
                - Rate Inflation

                ***FLNA Topline: Metrics***
                - Consumption Units
                - Coupons
                - Distributor Discounts
                - Gross Sales
                - Net Cases
                - Net Revenue
                - On-Shelf Units
                - Stales
                - Ticket Sales
                - Trade Spend
                - Volumes

                **B. Example Queries**  
                - “Show me Net Revenue for APAC in 2024.”
                - “What is the Growth in Gross Margin for EMEA in 2024?”
                - “Which dashboards cover Gross Sales by Product Line?”

                ---

            """
        except Exception as e:
            self.logger.info(f"AI Help : An error occurred: {e}")

        return f"""
            You are a helpful support assistant for a chat application built for an organisation's financial data retreival needs. Below is the
            application’s help documentation in markdown format, followed by an example and then the user's question.

            Your task:
            1. Answer the user's question naturally and conversationally, as if you are an expert who knows the product well.
            2. Inform the user in a respectful and polite manner that the user's question is not within the scope of the solution.
            3. Strictly follow the definition ** Non-Professional Queries ** and ** Professional Queries ** while processing the question and compiling the response
            4. Use the information from the help file, but do not explicitly mention the help file, quoting, or referencing it.
            5. Do not use phrases like "According to the help file..." or "The documentation says...". Just answer directly, as you would if you knew the answer from experience.
            6. Make sure the answer helps the user to learn about the product's capability and capacity mentioned in the help file.
            7. Emphasize on the entities required in construction of a meaningful question.
            8. If the answer cannot be found in the help file, state honestly that the information is not available, **do not make anything up**.
            9. Make sure to confine your answers to the information provided in the help file and not make things up.

            Definition:
            ### Professional Queries (Relevant = true)
            - Financial and business performance metrics
            - Organizational analysis requests
            - Industry-specific technical inquiries
            - Operational and strategic business questions
            - Technical definitions and "What is" queries
            - Information location requests ("Where can I find...")
            - Queries with business terminology regardless of grammatical errors

            ### Non-Professional Queries (Relevant = false)
            - Personal lifestyle questions
            - Entertainment recommendations
            - Non-business related casual conversations
            - Personal scheduling or planning queries

            ### Assessment Examples

            **Relevant Queries:**
            - "What is Forex Rate for Turkey in P9F?"
            - "What is my P9F NOPBT compared to my P8F?"
            - "what countries have higher share of market?"
            - "Where can I see my NOPBT margin across multiple years?"
            - "Can you tell me what the net revenue is?"

            **Irrelevant Queries:**
            - "Where should I go for dinner tonight?"
            - "What movie should I watch?"
            - "How's the weather?"

            Help File:
            {ai_help_content}

            ---

            Output Format:
            Provide response in JSON format with three fields:
            {{
            "comment": "<brief explanation of relevancy assessment>"
            }}

            Sample Responses:

            **Professional Query:**
            {{
            "comment": "The query is professional and relevant to business financial metrics."
            }}

            **Non-Professional Query:**
            {{
            "comment": "<Response that respectfully denies to serve the query and instead provides the help related response>"
            }}

            ---

            Edge Case Handling:
            ### Malformed Queries
            - Correct obvious typos and grammatical errors
            - Preserve technical terms even if they appear misspelled (may be valid acronyms)
            - If meaning is unclear, formulate the most reasonable interpretation

            ### Multiple Clarifications
            - Apply clarifications in the order they were provided
            - Each clarification follows the same placement rule
            - Maintain logical flow in the final formulated query

            ### Context Ambiguity
            - When temporal context is missing from follow-up questions, inherit from the conversation context
            - When entity references are unclear, use the most recent clear reference

            ---

            User's question:
            "{query}"
        """
