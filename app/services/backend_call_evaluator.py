import json
import numbers
import time
import traceback
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd

from app.models.query import BackendResponse, QueryPayload
from app.services.chat_history import ChatHistoryManager
from app.services.query_llama import PepXLlama
from app.utils import clean_json_response
from app.utils.mongo_connector import MongoAdapter, MongoCollections
from app.utils.prompt_periodic_update import PromptManager
from app.utils.security_validator import validate_response_data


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
        self.logger.debug(f"AI Help : Checking if backend call is needed where {dataframes_present} and {previous_response_type}")

        # if dataframes_present and previous_response_type not in exclude_intent:
        if dataframes_present and previous_response_type in ["sql", "complex_metrics_sql"]:
            # Prepare LLM prompt
            llm_prompt = await self.should_call_backend_prompt(query=self.payload.query, context_bundle=context_bundle, logger=self.logger)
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

            # SECURITY: Validate response data extraction to prevent potential SSRF/injection
            # Using validate_response_data ensures untrusted LLM output is safely extracted
            llm_response_str = validate_response_data(llm_decision_raw, "response", "")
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
                
        # Only trigger AI Help when the classifier explicitly says seeking_help == true
        ai_help = AIHelper(self.auth_token, self.logger, True)
        ai_help_response = await ai_help.process_query_for_help(schema=self.payload.schema_name,
                                                                user_query=self.payload.query)
        
        self.logger.debug(f"AI Help : process_query_for_help response: {ai_help_response}")
        
        if ai_help_response:
            try:
                parsed: dict = (
                    json.loads(ai_help_response)
                    if isinstance(ai_help_response, str)
                    else ai_help_response
                )
                
                if isinstance(parsed, dict) and parsed.get("seeking_help") is True:
                    context_bundle["ai_help_response"] = ai_help_response
                    context_bundle["response_type"] = "ai_help"
            
            except Exception:
                # If parsing fails, we do not short-circuit to AI help
                pass

        if is_backend_call_needed or seeking_help:
            follow_up = False
        else:
            follow_up = True

        return follow_up, rephrased_query, context_bundle

    async def should_call_backend_prompt(
        self,
        query: str,
        context_bundle: Dict[str, Any],
        logger,
    ) -> str:
        schema = self.payload.schema_name
        try:
            prompt_template_manager = PromptManager(logger)
            prompts = await prompt_template_manager.get_prompt(schema=schema, prompt_types=["backend_call_check_prompt"])
            prompt_template = prompts[0].get("prompt_template")

            prompt = prompt_template.format(
                query=query,
                previous_user_query=context_bundle.get("previous_user_query", ""),
                previous_rephrased_query=context_bundle.get("previous_rephrased_query", ""),
                prompt_lines=context_bundle.get("prompt_lines", ""),
            )
        except Exception as e:
            logger.error(f"Error in Backend Call check prompt generation, {str(e)}")
            traceback.print_exc()
            raise Exception(e)

        return prompt


async def process_previous_messages(
    auth_token: str,
    schema: str,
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
            schema=schema,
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


async def process_calculations_for_follow_up(auth_token, schema, data, dataframes, logger):
    try:
        prompt_template_manager = PromptManager(logger)
        prompts = await prompt_template_manager.get_prompt(schema=schema, prompt_types=["backend_call_follow_up_math_prompt"])
        prompt_template = prompts[0].get("prompt_template")
        prompt = prompt_template.format(data=data)

    except Exception as e:
        logger.error(f"Error in backend call follow up math prompt generation, {str(e)}")
        traceback.print_exc()
        raise Exception(e)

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
    def __init__(self, auth_token, logger, check_for_help_intent=False):
        """
        Initialize the AIHelper class.
        Args:
            auth_token (str): Authorization token for LLM and DB access.
            logger: Logger instance for logging.
            check_for_help_intent (bool): Whether to check if user is seeking help before generating help response.
        """
        self.auth_token = auth_token
        self.logger = logger
        self.check_for_help_intent = check_for_help_intent
        self.mongo_provider = MongoAdapter(logger)
        self.help_md_collection = MongoCollections.AIHELP_MARKDOWN_COLLECTION.value

    async def process_unprofessional_query(self, schema: str, user_query: str):
        """
        Process a user query that may be unprofessional or inappropriate and generate a suitable response using LLM.
        Args:
            schema (str): The schema name for context.
            user_query (str): The user's query string.
        Returns:
            str: The LLM-generated response or a default message if unavailable.
        """
        self.logger.info("AI Help : Processing unprofessional query")
        unprofessional_query_prompt = await self._get_unprofessional_query_response_prompt(schema=schema, query=user_query)
        unprofessional_query_response = await self._call_llm_service(unprofessional_query_prompt)
        unprofessional_query_response = clean_json_response(unprofessional_query_response)
        # SECURITY: Validate response data extraction to prevent potential SSRF/injection
        # Using validate_response_data ensures untrusted LLM output is safely extracted
        unprofessional_query_response = validate_response_data(unprofessional_query_response, "answer", "")
        self.logger.info(f"AI Help : process_unprofessional_query type {type(unprofessional_query_response)}; response: {unprofessional_query_response}")
        if not unprofessional_query_response:
            return "Unable to provide help response to this query."

        return unprofessional_query_response
    
    async def process_query_for_help(self, schema: str, user_query: str) -> Union[str, None]:
        """
                Process a user query to determine if the user is seeking help and generate a help response if needed.
                Args:
                    schema (str): The schema name for context.
                    user_query (str): The user's query string.
                Returns:
                    Union[str, None]: The help response string if applicable, otherwise None.
                """
        if self.check_for_help_intent:
            help_intent_prompt = await self._is_user_seeking_help_prompt(schema=schema, query=user_query)
            help_intent_response = await self._call_llm_service(help_intent_prompt)
            help_intent_response = clean_json_response(help_intent_response)
            # SECURITY: Validate response data extraction to prevent potential SSRF/injection
            # Using validate_response_data ensures untrusted LLM output is safely extracted
            is_seeking_help = validate_response_data(help_intent_response, "seeking_help", False)
            self.logger.debug(f"AI Help : Response from Intent recognition {is_seeking_help}")
            if not is_seeking_help:
                return None

        try:
            self.logger.debug("AI Help : Sending the prompt to Llama for Help related response !")
            help_prompt = await self._get_help_response_prompt(schema=schema, query=user_query)
            self.logger.debug("Help Prompt", help_prompt)
            help_response = await self._call_llm_service(help_prompt)
            help_response = clean_json_response(help_response)
            # SECURITY: Validate response data extraction to prevent potential SSRF/injection
            # Using validate_response_data ensures untrusted LLM output is safely extracted
            help_response = validate_response_data(help_response, "answer", "")
            return help_response if help_response else "Unable to provide help response to this query."
        except Exception as e:
            self.logger.error(f"AI Help : Error in processing help response {str(e)}")
            return "Unable to provide help response to this query."

    async def _call_llm_service(self, llm_prompt: str) -> Dict:
        """
        Call the LLM service with the provided prompt and return the validated response.
        Args:
            llm_prompt (str): The prompt string to send to the LLM.
        Returns:
            Dict: The validated LLM response.
        """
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
        # SECURITY: Validate response data extraction to prevent potential SSRF/injection
        # Using validate_response_data ensures untrusted LLM output is safely extracted
        llm_response = validate_response_data(llm_decision_raw, "response", None)
        self.logger.debug(f"AI Help : Raw response from Llama 3.3 (raw) :: {type(llm_decision_raw)} :: {llm_response}")

        return llm_response

    async def _is_user_seeking_help_prompt(self, schema: str, query: str) -> str:
        """
        Generate a prompt to determine if the user is seeking help based on their query.
        Args:
            schema (str): The schema name for context.
            query (str): The user's query string.
        Returns:
            str: The formatted intent recognition prompt.
        """
        try:
            prompt_template_manager = PromptManager(self.logger)
            prompts = await prompt_template_manager.get_prompt(schema=schema, prompt_types=["aihelp_user_seeking_help_prompt"])
            prompt_template = prompts[0].get("prompt_template")
            intent_prompt = prompt_template.format(query=query)

            return intent_prompt

        except Exception as e:
            self.logger.error(f"Error in 'aihelp_user_seeking_help_prompt' prompt generation, {str(e)}")
            traceback.print_exc()

    async def _get_help_response_prompt(self, schema: str, query: str) -> str:
        """
        Generate a help response prompt using the help markdown content and user query.
        Args:
            schema (str): The schema name for context.
            query (str): The user's query string.
        Returns:
            str: The formatted help response prompt.
        Raises:
            FileNotFoundError: If the help markdown content is not found.
        """
        try:
            res = await self.mongo_provider.execute_query(collection_name=self.help_md_collection, query={})
            ai_help_content = res[0]["content"]

            prompt_template_manager = PromptManager(self.logger)
            prompts = await prompt_template_manager.get_prompt(schema=schema, prompt_types=["aihelp_help_response_prompt"])
            prompt_template = prompts[0].get("prompt_template")
            prompt = prompt_template.format(ai_help_content=ai_help_content, query=query)
            self.logger.debug(f"AI Help : Help Response Prompt generated \n {prompt}")
            return prompt

        except FileNotFoundError:
            self.logger.debug("FileNotFound Error: The AI Help content was not found.")
            raise
        except Exception as e:
            self.logger.info(f"AI Help : An error occurred: {e}")
            self.logger.error(f"Error in 'aihelp_help_response_prompt' prompt generation, {str(e)}")
            traceback.print_exc()

    async def _get_unprofessional_query_response_prompt(self, schema: str, query: str) -> str:
        """
        Generate a prompt for handling unprofessional or inappropriate user queries.
        Args:
            schema (str): The schema name for context.
            query (str): The user's query string.
        Returns:
            str: The formatted unprofessional query response prompt.
        """
        try:
            res = await self.mongo_provider.execute_query(collection_name=self.help_md_collection, query={})
            ai_help_content = res[0]["content"]

            prompt_template_manager = PromptManager(self.logger)
            prompts = await prompt_template_manager.get_prompt(schema=schema, prompt_types=["aihelp_unprofessional_query_response_prompt"])
            prompt_template = prompts[0].get("prompt_template")
            prompt = prompt_template.format(ai_help_content=ai_help_content, query=query)
            return prompt
        except FileNotFoundError:
            self.logger.debug("FileNotFound Error: The AI Help content was not found.")
        except Exception as e:
            self.logger.info(f"AI Help : An error occurred: {e}")
            self.logger.error(f"Error in 'aihelp_unprofessional_query_response_prompt' prompt generation, {str(e)}")
            traceback.print_exc()

    async def _read_help_markdown(self) -> str:
        """
        Read the help markdown content from the configured MongoDB collection.
        Returns:
            str: The help markdown content, or a default help message if reading fails.
        """
        try:
            res = await self.mongo_provider.execute_query(collection_name=self.help_md_collection, query={})
            return res[0]["content"]
        except Exception as e:
            self.logger.error(f"Failed to read help guide from {self.help_md_collection}: {e}")

            return (
                "Supported: definitions, data/dashboard retrieval, and calculations. "
                "Include a clear metric (e.g., Net Revenue), optional filters (year, region, BU), "
                "and keep metrics to 1–3. Ask: 'What metrics are available in [Schema]?' if unsure."
            )
