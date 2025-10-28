import asyncio
import json
import os
import time

import pandas as pd

from app.models.query import BackendData, BackendResponse, QueryExecutionPipelineResponse, QueryPayload
from app.services.backend_call_evaluator import AIHelper, BackendCallEvaluator, process_previous_messages
from app.services.background_reflection_service import BackgroundReflectionService
from app.services.chat_history import ChatHistoryManager
from app.services.query_service import process_groups
from app.services.summary_service import SummaryService
from app.services.text_scaling_service import TextScalingService
from app.utils.dataframe_operations import transform_column_names_for_display
from app.utils.exchange_token import exchange_token
from app.utils.keyvault_secrets import get_settings
from app.utils.markdown_utils import df_to_markdown
from app.utils.scaling import format_large_number, get_scale_from_glossary
from app.utils.security_validator import validate_response_data
from app.utils.summary_prompt_component_sorting import sort_narrative_summary_by_group_index
from app.utils.timed_request import timed_request

settings = get_settings()
BACKEND_API_URL = settings.qa_backend_hostname + "/api/v2/process_query"
BACKEND_VALIDATE_API_URL = settings.qa_backend_hostname + "/api/v2/validate_query"


class QueryExecutionPipeline:
    def __init__(self, user_email: str, auth_token: str, payload: QueryPayload, logger):
        self.user_email = user_email
        self.auth_token = auth_token
        self.payload = payload
        self.logger = logger
        self.text_scaling_service = TextScalingService()

        self.chat_history = ChatHistoryManager(
            userid=user_email,
            conversation_id=payload.conversation_id,
            chat_title=payload.chat_title,
            logger=logger,
        )

        self.backend_call_eval = BackendCallEvaluator(payload, self.chat_history, auth_token, logger)
        self.summary_service = SummaryService(user_email, payload, auth_token, logger)
        self.reflection_service = BackgroundReflectionService(logger)

    async def execute(self) -> QueryExecutionPipelineResponse:
        try:
            follow_up = False
            narrative_summary = False
            microsoft_token = None

            time_elapsed_token_exchange = 0

            groups_info = []
            sql_outputs = []

            narrative_summary_group_prompt = []
            narrative_summary_group_prompt_idx = 1
            all_non_empty_group_calculation_results = []
            group_calculations_results = {}

            # Run the query through Guardrails check
            start_time = time.time()

            # backend call for validate query
            backend_response = await timed_request(
                "POST",
                BACKEND_VALIDATE_API_URL,
                headers={
                    "x-authorization-token": self.auth_token,
                    "x-user-email": self.user_email,
                },
                payload=self.payload.model_dump(),
                logger=self.logger,
            )

            backend_time = time.time() - start_time

            # SECURITY: Validate response data extraction to prevent potential SSRF/injection
            # Using validate_response_data ensures untrusted backend response data is safely extracted
            response_data = validate_response_data(backend_response, "response", {})
            backend_response = BackendResponse(**response_data)

            self.logger.info(f"Validate query - backend_response is: {backend_response.data}")
            self.logger.info(f"Validate query - execute completed in {backend_time}")
            if not backend_response.data.answer.startswith("relevancy : True"):
                self.logger.info("Validate query - Non-relevant query detected.")

                # Persist user message
                persist_response = await self.chat_history.persist(
                    role="user",
                    message_id=self.payload.message_id,
                    content={
                        "user_query": self.payload.query,
                        "rephrased_query": self.payload.query,
                    },
                    schema_name=self.payload.schema_name,
                )

                aihelp_response = AIHelper(self.auth_token, self.logger)
                help_response = await aihelp_response.process_unprofessional_query(self.payload.schema_name, self.payload.query)

                # SECURITY: Validate response data extraction to prevent potential SSRF/injection
                # Using validate_response_data ensures untrusted help response data is safely extracted
                if isinstance(help_response, str):
                    help_response_comment = help_response
                else:
                    help_response_comment = validate_response_data(help_response, "comment", "Unable to provide the help response")

                self.logger.info(f"AI Help : Comment form AI help {help_response_comment}")

                # Create basic exec_time structure
                exec_time = {
                    "total_backend_time": 0,
                    "sql_exec_time": 0,
                    "summary_api_time": 0,
                    "summary_sort_api_time": 0,
                    "token_exchange_time": 0,
                }

                # Create a mock backend response for Irrelevant queries
                help_backend_response = BackendResponse(
                    status="success",
                    data=BackendData(
                        message_id=self.payload.message_id,
                        question=self.payload.query,
                        framed_question=self.payload.query,
                        intent="seeking_help",
                        exec_time=exec_time,
                        response_type="relevancy_check",
                        glossary=[],
                        sql_query={},
                        narrative_summary=False,
                        dashboard_preamble="",
                        answer=help_response_comment,
                        dashboards=[],
                        total_dashboards=0,
                    ),
                )

                # Persist assistant message with help response
                await self.chat_history.persist(
                    role="assistant",
                    message_id=help_backend_response.data.message_id,
                    content={
                        "backend_response": help_backend_response.data,
                        "response_type": "relevancy_check",
                        "help_response": help_response_comment,
                    },
                    schema_name=self.payload.schema_name,
                )

                # Create SummaryResponse with AI help content
                from app.models.query import SummaryResponse

                help_summary = SummaryResponse(answer=help_response_comment)

                return QueryExecutionPipelineResponse(
                    sql_outputs=[],
                    summary_response=help_summary,
                    backend_response=help_backend_response,
                    time_taken=exec_time,
                )

            # Evaluate if we need a backend call or no (in case of follow up queries)
            (
                follow_up,
                rephrased_query,
                context_bundle,
            ) = await self.backend_call_eval.evaluate()

            # Persist user message
            persist_response = await self.chat_history.persist(
                role="user",
                message_id=self.payload.message_id,
                content={
                    "user_query": self.payload.query,
                    "rephrased_query": rephrased_query,
                },
                schema_name=self.payload.schema_name,
            )

            # Process the AI Help query
            # Check if this is an AI Help response
            if context_bundle.get("response_type") == "ai_help":
                # Create basic exec_time structure
                exec_time = {
                    "total_backend_time": 0,
                    "sql_exec_time": 0,
                    "summary_api_time": 0,
                    "summary_sort_api_time": 0,
                    "token_exchange_time": 0,
                }

                # Create a mock backend response for AI Help
                help_backend_response = BackendResponse(
                    status="success",
                    data=BackendData(
                        message_id=self.payload.message_id,
                        question=self.payload.query,
                        framed_question=self.payload.query,
                        intent="seeking_help",
                        exec_time=exec_time,
                        response_type="ai_help",
                        glossary=[],
                        sql_query={},
                        narrative_summary=False,
                        dashboard_preamble="",
                        answer=context_bundle.get("ai_help_response"),
                        dashboards=[],
                        total_dashboards=0,
                    ),
                )

                # Persist assistant message with help response
                await self.chat_history.persist(
                    role="assistant",
                    message_id=help_backend_response.data.message_id,
                    content={
                        "backend_response": help_backend_response.data,
                        "response_type": "ai_help",
                        "help_response": context_bundle.get("ai_help_response"),
                    },
                    schema_name=self.payload.schema_name,
                )

                # Create SummaryResponse with AI help content
                from app.models.query import SummaryResponse

                help_summary = SummaryResponse(answer=context_bundle.get("ai_help_response", "Unable to provide help at this time."))

                return QueryExecutionPipelineResponse(
                    sql_outputs=[],
                    summary_response=help_summary,
                    backend_response=help_backend_response,
                    time_taken=exec_time,
                )

            if not follow_up:
                start_time = time.time()

                # backend call
                backend_response = await timed_request(
                    "POST",
                    BACKEND_API_URL,
                    headers={
                        "x-authorization-token": self.auth_token,
                        "x-user-email": self.user_email,
                    },
                    payload=self.payload.model_dump(),
                    logger=self.logger,
                )

                backend_time = time.time() - start_time

                # SECURITY: Validate response data extraction to prevent potential SSRF/injection
                # Using validate_response_data ensures untrusted backend response data is safely extracted
                response_data = validate_response_data(backend_response, "response", {})
                backend_response = BackendResponse(**response_data)

                self.logger.debug(f"execute completed in {backend_time}")
                self.logger.debug(f"backend_response is: {backend_response}")
                self.logger.debug(f"response_type is: {backend_response.data.response_type}")

                # Check if this is an ambiguity clarification response - no further processing needed
                if backend_response.data.response_type == "ambiguity_clarification":
                    self.logger.info("Ambiguous query detected — skipping processing")

                    # Create basic exec_time structure
                    exec_time = backend_response.data.exec_time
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
                    await self.chat_history.persist(
                        role="assistant",
                        message_id=backend_response.data.message_id,
                        content={
                            "backend_response": backend_response.data,
                            "response_type": "ambiguity_clarification",
                        },
                        schema_name=self.payload.schema_name,
                    )

                    return QueryExecutionPipelineResponse(
                        backend_response=backend_response,
                        time_taken=exec_time,
                    )

                elif backend_response.data.response_type == "dashboard":
                    self.logger.info("Dashboard query detected — processing accordingly")

                    # Create basic exec_time structure
                    exec_time = backend_response.data.exec_time
                    exec_time.update(
                        {
                            "total_backend_time": backend_time,
                            "sql_exec_time": 0,
                            "summary_api_time": 0,
                            "summary_sort_api_time": 0,
                            "token_exchange_time": 0,
                        }
                    )

                    # persist assistant message for dashboard response
                    await self.chat_history.persist(
                        role="assistant",
                        message_id=backend_response.data.message_id,
                        content={
                            "backend_response": backend_response.data,
                            "response_type": "dashboard",
                        },
                        schema_name=self.payload.schema_name,
                    )

                    # Create SummaryResponse object with dashboard preamble
                    from app.models.query import SummaryResponse

                    dashboard_summary = SummaryResponse(answer=backend_response.data.dashboard_preamble)

                    return QueryExecutionPipelineResponse(
                        sql_outputs=[],
                        summary_response=dashboard_summary,
                        backend_response=backend_response,
                        time_taken=exec_time,
                    )

                elif backend_response.data.response_type == "schema_selection":
                    self.logger.info("Schema selector query detected - processing will be skipped and answer key will be shown to user")

                    # Create basic exec_time structure
                    exec_time = backend_response.data.exec_time
                    exec_time.update(
                        {
                            "total_backend_time": backend_time,
                            "sql_exec_time": 0,
                            "summary_api_time": 0,
                            "summary_sort_api_time": 0,
                            "token_exchange_time": 0,
                        }
                    )

                    # persist assistant message for dashboard response
                    await self.chat_history.persist(
                        role="assistant",
                        message_id=backend_response.data.message_id,
                        content={
                            "backend_response": backend_response.data,
                            "response_type": "schema_selector",
                        },
                        schema_name=self.payload.schema_name,
                    )

                    # Create SummaryResponse object with dashboard preamble
                    from app.models.query import SummaryResponse

                    dashboard_summary = SummaryResponse(answer=backend_response.data.answer)

                    return QueryExecutionPipelineResponse(
                        sql_outputs=[],
                        summary_response=dashboard_summary,
                        backend_response=backend_response,
                        time_taken=exec_time,
                    )

                # Only get narrative_summary from backend_response if show_summary is True
                if self.payload.show_summary:
                    narrative_summary = backend_response.data.narrative_summary
                    self.logger.debug(f"Narrative summary: {narrative_summary}")

                sql_response = backend_response.data.sql_query

                # SECURITY: Validate response data extraction to prevent potential SSRF/injection
                # Using validate_response_data ensures untrusted backend response data is safely extracted
                response_code = validate_response_data(sql_response, "code", 200) if sql_response else 200

                if sql_response and response_code == 200:
                    # Exchange the bearer token for a Microsoft token only if there's a SQL response
                    self.logger.info(f"{self.user_email} - attempting token exchange")
                    start = time.time()

                    self.logger.info(f"Keyvault environment check: {os.getenv('KEYVAULT_ENV')}")
                    self.logger.info(f"Check is_test_suite: {self.payload.is_test_suite}")
                    if (os.getenv("KEYVAULT_ENV") not in ["TEST-", ""]) or self.payload.is_test_suite:
                        self.logger.info("Token exchange needed")
                        microsoft_token = await exchange_token(
                            self.auth_token,
                            self.user_email,
                            self.payload.conversation_id,
                            self.logger,
                        )
                        self.logger.info("token exchange done")
                    else:
                        self.logger.info("Skipping token exchange in test environment and using PAT")
                        microsoft_token = settings.databricks_access_token

                    time_elapsed_token_exchange = time.time() - start
                    self.logger.info(f"{self.user_email} - token Finalised")
                    self.logger.info(f"Time lapsed {time_elapsed_token_exchange:.2f}s")

                    # Check if token exchange failed
                    if microsoft_token is None:
                        self.logger.error("Token exchange failed, cannot proceed")
                        fallback_response = BackendResponse.fallback_token_error(
                            message_id=self.payload.message_id,
                            query=self.payload.query,
                            exec_time=backend_response.data.exec_time,
                        )
                        exec_time = backend_response.data.exec_time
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
                        await self.chat_history.persist(
                            role="assistant",
                            message_id=self.payload.message_id,
                            content={
                                "backend_response": backend_response.data,
                                "error": "Token exchange failed",
                            },
                            schema_name=self.payload.schema_name,
                        )

                        return QueryExecutionPipelineResponse(
                            backend_response=fallback_response,
                            time_taken=exec_time,
                        )

                group_results, sql_time_total, llm_time_total = await process_groups(
                    backend_response=backend_response,
                    user_original_question=self.payload.query,
                    schema_name=self.payload.schema_name,
                    user_id=self.user_email,
                    conversation_id=self.payload.conversation_id,
                    sql_auth_token=microsoft_token,
                    llm_auth_token=self.auth_token,
                    logger=self.logger,
                )

                glossary = backend_response.data.glossary
                self.logger.debug(f"group_results: {group_results}")
                for (
                    group_label,
                    group_sql_outputs,
                    group_calculations_results,
                ) in group_results:
                    # Check if we have actual data in the group_sql_outputs
                    has_data = False
                    if group_sql_outputs:  # Groups that had SQL queries - check else block for false groups (group that have no SQL , only calculations)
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

                        # # Always include groups in sql_outputs for tracking, but mark empty ones
                        # if group_sql_outputs: # TODO: Redundant if condition to be removed after testing
                        sql_outputs.append({"group_label": group_label, "queries": group_sql_outputs})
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
                            or (isinstance(group_calculations_results, dict) and len(group_calculations_results.keys()) == 0)
                            or (isinstance(group_calculations_results, list) and len(group_calculations_results) == 0)
                        ):  # No calculations results
                            sub_query_temp = group_sql_outputs[0]["user_query"]

                            # Check if the query returned empty data
                            is_empty = group_sql_outputs[0].get("is_empty", False)
                            if is_empty:
                                sub_query_result_temp = "No data found for this query."
                            else:
                                # Check if we have a valid response before processing
                                response_data = group_sql_outputs[0].get("response")
                                if response_data is None:
                                    # This indicates a system error (SQL execution failed, connection issue, etc.)
                                    sub_query_result_temp = "Unable to retrieve any data maybe due to a system issue. Please try again or contact support if the problem persists."
                                    self.logger.error(f"SQL query returned None response for user query: {group_sql_outputs[0].get('user_query', 'Unknown')}")
                                else:
                                    sub_query_result_temp = response_data

                                    # Transform column names for better display
                                    sub_query_result_temp = transform_column_names_for_display(sub_query_result_temp)
                                    sub_query_result_temp = df_to_markdown(sub_query_result_temp)

                                    # Handle case where DataFrame processing resulted in None/empty
                                    if sub_query_result_temp is None or sub_query_result_temp.strip() == "":
                                        sub_query_result_temp = (
                                            "Data processing completed but produced no output. This may indicate access issues or an issue with data formatting."
                                        )

                            # Extract sub_metric and sub_metric_description from backend response
                            group_data = backend_response.data.sql_query.get("response", {}).get(group_label, {})
                            sub_metric = group_data.get("sub_metric", "")
                            sub_metric_description = group_data.get("sub_metric_description", "")

                            # Build the sub-metric information string if sub-metric fields are available
                            sub_metric_info = ""
                            if sub_metric.strip() or sub_metric_description.strip():
                                sub_metric_info = f"\n\nSub-Metric Information for Group {group_label}:"
                                if sub_metric.strip():
                                    sub_metric_info += f"\n- Sub-metric: {sub_metric}"
                                if sub_metric_description.strip():
                                    sub_metric_info += f"\n- Sub-metric Description: {sub_metric_description}"

                            narrative_summary_group_prompt.append(
                                f"\n\nGroup {group_label}:\n\nSub query {narrative_summary_group_prompt_idx}: {sub_query_temp}{sub_metric_info}\n\nResult of Sub query {narrative_summary_group_prompt_idx}:\n{sub_query_result_temp}"
                            )
                            narrative_summary_group_prompt_idx += 1
                        else:  # Calculations results are present
                            if isinstance(group_calculations_results, dict):
                                # Extract description from backend response first, fallback to LLM interpretation
                                group_data = backend_response.data.sql_query.get("response", {}).get(group_label, {})
                                backend_description = group_data.get("description", "")

                                if backend_description.strip():
                                    sub_query_temp = backend_description
                                else:
                                    sub_query_temp = group_calculations_results.get("interpretation", "")

                                sub_query_result_temp = group_calculations_results.get("mathematical_analysis", {}).get("calculations", {}).get("custom_expression", "")

                                # Handle different types of calculation results
                                if sub_query_result_temp and sub_query_result_temp != "No data available for calculations":
                                    try:
                                        # If it's already a list/dict that can be converted to DataFrame
                                        if isinstance(sub_query_result_temp, (list, dict)):
                                            if isinstance(sub_query_result_temp, dict):
                                                # Convert dict to single-row DataFrame
                                                sub_query_result_temp = pd.DataFrame([sub_query_result_temp])
                                            else:
                                                # Assume it's a list of records
                                                sub_query_result_temp = pd.DataFrame(sub_query_result_temp)
                                        else:
                                            # For strings or other types, create a simple DataFrame
                                            sub_query_result_temp = pd.DataFrame({"Result": [str(sub_query_result_temp)]})

                                        # Transform column names for better display
                                        sub_query_result_temp = transform_column_names_for_display(sub_query_result_temp)
                                        sub_query_result_temp = df_to_markdown(sub_query_result_temp)
                                    except Exception as e:
                                        self.logger.warning(f"Could not convert calculation result to DataFrame: {e}. Using string representation.")
                                        sub_query_result_temp = str(sub_query_result_temp)
                                elif sub_query_result_temp == "No data available for calculations":
                                    sub_query_result_temp = "No data found for this calculation."
                                else:
                                    sub_query_result_temp = "No calculation result available"

                                # Extract sub_metric and sub_metric_description from backend response
                                sub_metric = group_data.get("sub_metric", "")
                                sub_metric_description = group_data.get("sub_metric_description", "")

                                # Build the sub-metric information string if sub-metric fields are available
                                sub_metric_info = ""
                                if sub_metric.strip() or sub_metric_description.strip():
                                    sub_metric_info = f"\n\nSub-Metric Information for Group {group_label}:"
                                    if sub_metric.strip():
                                        sub_metric_info += f"\n- Sub-metric: {sub_metric}"
                                    if sub_metric_description.strip():
                                        sub_metric_info += f"\n- Sub-metric Description: {sub_metric_description}"

                                narrative_summary_group_prompt.append(
                                    f"\n\nGroup {group_label}:\n\nSub query {narrative_summary_group_prompt_idx}: {sub_query_temp}{sub_metric_info}\n\nResult of Sub query {narrative_summary_group_prompt_idx}:\n{sub_query_result_temp}"
                                )
                                narrative_summary_group_prompt_idx += 1

                    else:  # Group that had no SQL queries, only calculations (False groups)
                        # As there are no group_sql_outputs, we need to get all data from group_calculations_results

                        # Extract description from backend response first, fallback to LLM interpretation
                        group_data = backend_response.data.sql_query.get("response", {}).get(group_label, {})
                        backend_description = group_data.get("description", "")

                        if backend_description.strip():
                            sub_query_temp = backend_description
                        else:
                            sub_query_temp = group_calculations_results.get("interpretation", "Could not find the interpretation for this group")

                        groups_info.append(
                            {
                                "group_label": group_label,
                                "queries": [],
                                "calculation_result": group_calculations_results,
                            }
                        )

                        # This means the group is empty, but we still need to process calculations
                        if group_calculations_results:
                            all_non_empty_group_calculation_results.append(
                                f"Original_data:\n {group_calculations_results['original_data']}\n\nSuggested Mathematical Operation:{group_calculations_results['mathematical_analysis']['suggested_expression']}\n\nResult of Calculations:\n{group_calculations_results['mathematical_analysis']['calculations']['custom_expression']}"
                            )

                        sub_query_result_temp = group_calculations_results["mathematical_analysis"]["calculations"]["custom_expression"]
                        # Convert to dataframe
                        sub_query_result_temp = pd.DataFrame(sub_query_result_temp)

                        # Transform column names for better display
                        sub_query_result_temp = transform_column_names_for_display(sub_query_result_temp)
                        sub_query_result_temp = df_to_markdown(sub_query_result_temp)

                        # As this is a false group; it depends on two other groups' results
                        # Those 2 group are...
                        try:
                            grp_1 = group_calculations_results["group_labels_of_benefactor_groups_of_this_false_group"][0]
                            grp_2 = group_calculations_results["group_labels_of_benefactor_groups_of_this_false_group"][1]
                            benefactor_group_str = f"group {grp_1} and group {grp_2}"
                        except:
                            benefactor_group_str = "two other groups."

                        # Extract sub_metric and sub_metric_description from backend response
                        group_data = backend_response.data.sql_query.get("response", {}).get(group_label, {})
                        sub_metric = group_data.get("sub_metric", "")
                        sub_metric_description = group_data.get("sub_metric_description", "")

                        # Build the sub-metric information string if sub-metric fields are available
                        sub_metric_info = ""
                        if sub_metric.strip() or sub_metric_description.strip():
                            sub_metric_info = f"\n\nSub-Metric Information for Group {group_label}:"
                            if sub_metric.strip():
                                sub_metric_info += f"\n- Sub-metric: {sub_metric}"
                            if sub_metric_description.strip():
                                sub_metric_info += f"\n- Sub-metric Description: {sub_metric_description}"

                        narrative_summary_group_prompt.append(
                            f"\n\nGroup {group_label}:"
                            f"\n\nSub query {narrative_summary_group_prompt_idx}: {sub_query_temp}{sub_metric_info}"
                            f"\n\nNote: Sub query {narrative_summary_group_prompt_idx} is a calculation between the results of Sub queries of {benefactor_group_str}."
                            f"\n\nResult of Sub query {narrative_summary_group_prompt_idx}:\n{sub_query_result_temp}\n"
                        )

                        narrative_summary_group_prompt_idx += 1

            else:  # when follow_up is True
                (
                    backend_response,
                    groups_info,
                    narrative_summary,
                    sql_outputs,
                    group_calculations_results,
                ) = await process_previous_messages(
                    auth_token=self.auth_token,
                    schema=self.payload.schema_name,
                    query=self.payload.query,
                    rephrased_query=rephrased_query,
                    context_bundle=context_bundle,
                    logger=self.logger,
                )
                if group_calculations_results:
                    scale = get_scale_from_glossary(backend_response.data.glossary) or "Millions"
                    custom_exp = group_calculations_results["mathematical_analysis"]["calculations"]["custom_expression"]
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
                    except Exception:
                        all_non_empty_group_calculation_results.append(f"Original_data:\n {group_calculations_results['original_data']}")

            if isinstance(all_non_empty_group_calculation_results, list):
                all_non_empty_group_calculation_results = "\n\n".join(all_non_empty_group_calculation_results)

            # Sort the narrative summary group prompt by group index
            narrative_summary_group_prompt = sort_narrative_summary_by_group_index(narrative_summary_group_prompt)

            narrative_summary_group_prompt = "\n\n---\n\n".join(narrative_summary_group_prompt)

            summary_response, summary_time, summary_prompt = await self.summary_service.generate(
                backend_response,
                groups_info,
                narrative_summary,
                sql_outputs,
                all_non_empty_group_calculation_results,
                narrative_summary_group_prompt,
                follow_up,
            )
            self.logger.debug("generated summary response")

            response_dict = summary_response.model_dump()
            summary_response_data = {
                "answer": response_dict.get("answer", "No answer field found in summary response"),
                "chart_data": response_dict.get("chart_data", "No chart_data field found in summary response"),
                "chart_type": response_dict.get("chart_type", "No chart_type field found in summary response"),
            }

            # Add LLM time to summary time since it's part of the summary generation process
            sql_time_total = locals().get("sql_time_total", 0)
            llm_time_total = locals().get("llm_time_total", 0)
            backend_time = locals().get("backend_time", 0)

            total_summary_time = summary_time + llm_time_total
            self.logger.debug(f"SQL execution time: {sql_time_total:.4f}s")
            self.logger.debug(f"LLM calculation time: {llm_time_total:.4f}s")
            self.logger.debug(f"Summary generation time: {summary_time:.4f}s")
            self.logger.debug(f"Total summary time (with LLM): {total_summary_time:.4f}s")

            exec_time = backend_response.data.exec_time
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
            persist_response = await self.chat_history.persist(
                role="assistant",
                message_id=backend_response.data.message_id,
                content={
                    "backend_response": backend_response.data,
                    "summary_response": summary_response,
                    "groups_info": self.chat_history.serialize_group_info(groups_info),
                    "narrative_summary": narrative_summary,
                    "sql_outputs": self.chat_history.serialize_group_info(sql_outputs),
                    "group_calculations_results": group_calculations_results,
                },
                schema_name=self.payload.schema_name,
            )

            self.logger.debug(f"persist_response: {persist_response}")

            # Generate message_id for reflection tracking if not already present
            message_id = self.payload.message_id

            # Trigger background reflection process (non-blocking)
            asyncio.create_task(
                self.reflection_service.execute_reflection_process(
                    user_query=self.payload.query,
                    summary_prompt=summary_prompt,
                    summary_output=str(summary_response_data),
                    conversation_id=self.payload.conversation_id,
                    message_id=message_id,
                    user_email=self.user_email,
                    bearer_token=self.auth_token,
                )
            )
            self.logger.info(f"Background reflection process triggered for conversation {self.payload.conversation_id}")

            return QueryExecutionPipelineResponse(
                backend_response=backend_response,
                sql_outputs=sql_outputs,
                summary_response=summary_response,
                time_taken=exec_time,
            )

        except Exception:
            raise
