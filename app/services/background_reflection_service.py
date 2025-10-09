"""
Background Reflection Service for Summary Quality Analysis.

This module handles the background process that runs after summary generation,
performing parallel reflection tasks including external endpoint calls and LLM-based
summary quality analysis.
"""

import asyncio
from datetime import datetime
from typing import Dict, Any

import aiohttp

from app.services import get_ssl_context
from app.services.chat_history import ChatHistoryManager
from app.services.query_llama import PepXLlama
from app.utils.keyvault_secrets import get_settings
from app.utils.mongo_connector import MongoAdapter, MongoCollections
from app.utils.websocket_manager import connection_manager

from app.utils.keyvault_secrets import get_settings

settings = get_settings()


class BackgroundReflectionService:
    """
    Service for handling background reflection processes after summary generation.

    This service orchestrates:
    1. External endpoint calls for reflection data
    2. LLM-based summary quality analysis
    3. Result combination and WebSocket notification
    """

    def __init__(self, logger):
        """
        Initialize the background reflection service.

        Args:
            logger: Logger instance for structured logging
        """
        self.logger = logger
        self.settings = get_settings()

    async def execute_reflection_process(
        self,
        user_query: str,
        summary_prompt: str,
        summary_output: str,
        conversation_id: str,
        message_id: str,
        user_email: str,
        bearer_token: str
    ) -> None:
        """
        Execute the complete background reflection process.

        This method runs two tasks in parallel:
        1. Call external get_reflections endpoint
        2. Perform LLM-based summary reflection

        Results are combined and sent via WebSocket notification.

        Args:
            user_query: Original user question
            summary_prompt: Filled summary prompt template
            summary_output: Generated summary text
            conversation_id: Conversation identifier
            message_id: Message identifier
            user_email: User's email address
            bearer_token: Authorization token for API calls
        """
        self.logger.info(
            f"Starting background reflection process for conversation {conversation_id}, message {message_id}"
        )

        try:
            # Run both tasks in parallel
            endpoint_result, reflection_result = await asyncio.gather(
                self._call_get_reflections_endpoint(
                    conversation_id=conversation_id,
                    message_id=message_id,
                    bearer_token=bearer_token,
                    user_email=user_email
                ),
                self._perform_summary_reflection(
                    user_query=user_query,
                    summary_prompt=summary_prompt,
                    summary_output=summary_output,
                    conversation_id=conversation_id,
                    bearer_token=bearer_token
                ),
                return_exceptions=True
            )

            # Handle exceptions from parallel execution
            if isinstance(endpoint_result, Exception):
                self.logger.error(f"Get reflections endpoint call failed: {endpoint_result}")
                endpoint_result = {
                    "status": "error",
                    "error": str(endpoint_result),
                    "error_type": type(endpoint_result).__name__
                }

            if isinstance(reflection_result, Exception):
                self.logger.error(f"Reflection analysis failed: {reflection_result}")
                reflection_result = {
                    "status": "error",
                    "error": str(reflection_result),
                    "error_type": type(reflection_result).__name__
                }

            # Combine results
            combined_result = self._combine_reflection_results(
                endpoint_result=endpoint_result,
                reflection_result=reflection_result
            )

            print("===== combined results =====")
            print(combined_result)
            # Save reflection data to MongoDB chat history BEFORE sending WebSocket notification
            try:
                self.logger.info(
                    f"Saving reflection data to MongoDB for conversation {conversation_id}, message {message_id}"
                )

                await self._save_reflection_to_chat_history(
                    conversation_id=conversation_id,
                    message_id=message_id,
                    user_email=user_email,
                    reflection_data=combined_result
                )

                self.logger.info(
                    f"Successfully saved reflection data to MongoDB for conversation {conversation_id}"
                )
            except Exception as mongo_error:
                self.logger.error(
                    f"Failed to save reflection data to MongoDB: {mongo_error}. Continuing with WebSocket notification."
                )

            websocket_message = {
                    "type": "summary_reflection_complete",
                    "conversation_id": conversation_id,
                    "message_id": message_id,
                    "data": combined_result,
                    "timestamp": datetime.now().isoformat()
                }
            print("***** Websocket message *****")
            print(websocket_message)

            # Send via WebSocket with auto_close=False for reflection notifications
            success = await connection_manager.send_notification(
                user_id=user_email,
                conversation_id=conversation_id,
                message=websocket_message,
                auto_close=False
            )

            if success:
                self.logger.info(
                    f"Background reflection completed and notification sent for conversation {conversation_id}"
                )
            else:
                self.logger.warning(
                    f"Background reflection completed but notification could not be sent for conversation {conversation_id}"
                )

        except Exception as e:
            self.logger.error(
                f"Error in background reflection process for conversation {conversation_id}: {e}"
            )

            # Send error notification
            try:
                await connection_manager.send_notification(
                    user_id=user_email,
                    conversation_id=conversation_id,
                    message={
                        "type": "summary_reflection_error",
                        "conversation_id": conversation_id,
                        "message_id": message_id,
                        "error": str(e),
                        "error_type": type(e).__name__,
                        "timestamp": datetime.now().isoformat()
                    },
                    auto_close=False
                )
            except Exception as notify_error:
                self.logger.error(f"Failed to send error notification: {notify_error}")

    async def _call_get_reflections_endpoint(
        self,
        conversation_id: str,
        message_id: str,
        bearer_token: str,
        user_email: str
    ) -> Dict[str, Any]:
        """
        Call the /get_reflections endpoint to fetch reflection data.

        Args:
            conversation_id: Conversation identifier
            message_id: Message identifier
            bearer_token: Authorization token
            user_email: User's email

        Returns:
            Dict containing endpoint response

        Raises:
            Exception: If the endpoint call fails
        """
        self.logger.info(
            f"Calling /get_reflections endpoint for conversation {conversation_id}, message {message_id}"
        )

        # ========================================================================
        # UNIT TEST MODE: Return mock data for testing
        # TODO: Remove this block and uncomment the actual API call below
        # ========================================================================
        # self.logger.info("UNIT TEST MODE: Returning mock reflection data")
        # mock_response = {
        #     "code": 200,
        #     "user_id": user_email,
        #     "conversation_id": conversation_id,
        #     "message_id": message_id,
        #     "reflections": {
        #         "query_decomposition": {
        #             "issue_found": False,
        #             "comment": "The output fully complies with the prompt instructions: it decomposes the user query into a single SQL sub-query and a direct calculation, preserves all terms and formatting, and uses the required JSON structure. No omissions or violations are present.",
        #             "status": "success",
        #             "timestamp": datetime.now().isoformat(),
        #             "user_id": user_email,
        #             "conversation_id": conversation_id,
        #             "message_id": message_id,
        #             "reflection_type": "query_decomposition"
        #         },
        #         "scenario_tagging": {
        #             "issue_found": False,
        #             "comment": "The output correctly tags the sub-query with the 'Actual' scenario as required by the prompt, follows the specified JSON format, and includes all necessary elements. No issues found.",
        #             "status": "success",
        #             "timestamp": datetime.now().isoformat(),
        #             "user_id": user_email,
        #             "conversation_id": conversation_id,
        #             "message_id": message_id,
        #             "reflection_type": "scenario_tagging"
        #         },
        #         "reporting_identification": {
        #             "issue_found": True,
        #             "comment": "The output includes an extra 'currency' field ('AMT') that was not requested in the prompt. The required output format only specifies 'query', 'sql_scenario', and 'report_type'. All other aspects are correct.",
        #             "status": "success",
        #             "timestamp": datetime.now().isoformat(),
        #             "user_id": user_email,
        #             "conversation_id": conversation_id,
        #             "message_id": message_id,
        #             "reflection_type": "reporting_identification"
        #         },
        #         "sql_query_generation": {
        #             "issue_found": False,
        #             "comment": "The output fully complies with the prompt: all required joins, filters, fully qualified names, and output format are correct. The assumptions dictionary is accurate and no extraneous or missing elements are present.",
        #             "status": "success",
        #             "timestamp": datetime.now().isoformat(),
        #             "user_id": user_email,
        #             "conversation_id": conversation_id,
        #             "message_id": message_id,
        #             "reflection_type": "sql_query_generation"
        #         }
        #     }
        # }
        #
        # return {
        #     "status": "success",
        #     "data": mock_response,
        #     "timestamp": datetime.now().isoformat()
        # }

        # ========================================================================
        # ACTUAL API CALL - Uncomment when ready to use real endpoint
        # ========================================================================
        # Construct the endpoint URL
        base_url = settings.sql_gen_hostname
        endpoint_url = f"{base_url}/api/v1/get_reflections"

        # Prepare headers
        headers = {
            "x-authorization-token": bearer_token,
            "x-user-email": user_email
        }

        # Prepare request body
        request_body = {
            "conversation_id": conversation_id,
            "message_id": message_id
        }

        try:
            # Get SSL context based on environment
            ssl_context = get_ssl_context()

            timeout = aiohttp.ClientTimeout(total=30)

            print("----- get reflections request -----")
            print(f"URL: {endpoint_url}")
            print(f"Headers: {headers}")
            print(f"Body: {request_body}")

            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    endpoint_url,
                    headers=headers,
                    json=request_body,
                    ssl=ssl_context
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        self.logger.info(
                            f"Successfully fetched reflections for conversation {conversation_id}"
                        )

                        print("----- get reflections response -----")
                        print(result)
                        return {
                            "status": "success",
                            "data": result,
                            "timestamp": datetime.now().isoformat()
                        }
                    else:
                        error_text = await response.text()
                        self.logger.error(
                            f"Get reflections endpoint returned {response.status}: {error_text}"
                        )
                        raise Exception(
                            f"Endpoint returned {response.status}: {error_text}"
                        )

        except aiohttp.ClientError as e:
            self.logger.error(
                f"Network error calling get_reflections endpoint for conversation {conversation_id}: {e}"
            )
            raise
        except Exception as e:
            self.logger.error(
                f"Error calling get_reflections endpoint for conversation {conversation_id}: {e}"
            )
            raise

    async def _perform_summary_reflection(
        self,
        user_query: str,
        summary_prompt: str,
        summary_output: str,
        conversation_id: str,
        bearer_token: str
    ) -> Dict[str, Any]:
        """
        Perform summary reflection using PepXLlama service.

        Args:
            user_query: Original user question
            summary_prompt: Filled summary prompt template
            summary_output: Generated summary text
            conversation_id: Conversation identifier
            bearer_token: Authorization token for LLM calls

        Returns:
            Dict containing reflection results

        Raises:
            Exception: If reflection analysis fails
        """
        self.logger.info(f"Performing summary reflection for conversation {conversation_id}")

        try:
            # Get reflection prompt from MongoDB
            reflection_prompt_template = await self._get_reflection_prompt_from_db()


            # Fill prompt with variables
            filled_reflection_prompt = reflection_prompt_template.format(
                user_query=user_query,
                summary_prompt=summary_prompt,
                summary_response=summary_output
            )



            # Use PepXLlama service for reflection
            llm_service = PepXLlama(
                bearer_token=bearer_token,
                model="llama-3.3-70b-optimized",
                max_token=2000,
                temperature=0.3,
                logger=self.logger
            )

            # Call LLM for reflection
            reflection_response = await llm_service.invoke(filled_reflection_prompt)


            return {
                "status": "success",
                "reflection": reflection_response.get("response", ""),
                "timestamp": datetime.now().isoformat()
            }

        except Exception as e:
            self.logger.error(
                f"Error performing summary reflection for conversation {conversation_id}: {e}"
            )
            raise

    async def _get_reflection_prompt_from_db(self) -> str:
        """
        Retrieve reflection prompt template from MongoDB.

        Returns:
            str: Prompt template with placeholders for user_query, summary_prompt, summary_output

        Raises:
            Exception: If prompt template cannot be retrieved from MongoDB
        """
        self.logger.info("Retrieving reflection prompt template from MongoDB")

        try:
            #TODO: Load prompt template from mongoDB
            # mongo_adapter = MongoAdapter(logger=self.logger)
            #
            # # Query for reflection prompt configuration
            # prompt_config = await mongo_adapter.execute_query(
            #     collection_name=MongoCollections.PROMPT_TEMPLATE_COLLECTION.value,
            #     query={"type": "summary_reflection", "active": True},
            #     limit=1
            # )
            #
            # if not prompt_config or len(prompt_config) == 0:
            #     self.logger.error("No active reflection prompt template found in MongoDB")
            #     raise Exception("Reflection prompt template not configured in MongoDB")
            #
            # template = prompt_config[0].get("template")

            template = """
            ## Role & Objective
You are a **Summary Quality Evaluator**.
You will receive three inputs:
1. The actual user query requesting a summary
2. The filled-in prompt that instructs how to create the summary
3. The actual summary response generated from that prompt

Your task is to evaluate whether the summary correctly addresses the user's query and follows the prompt's instructions.

## Input Variables
- `{user_query}` - The original question or request from the user
- `{summary_prompt}` - The complete prompt with instructions for generating the summary
- `{summary_response}` - The actual summary output produced

## Evaluation Criteria
Analyze the summary response against both the user query and summary prompt for:

1. **Query Alignment**: Does the summary directly address what the user asked for?
2. **Instruction Compliance**: Did the summary follow all explicit instructions in the summary prompt?
3. **Format Adherence**: Does the summary match the required format specified in the prompt?
4. **Completeness**: Are all key points from the source content included as requested?
5. **Accuracy**: Is the information in the summary accurate and faithful to the source?
6. **Constraint Violations**: Did the summary violate any restrictions (length limits, "do not include" rules, etc.)?
7. **Relevance**: Does the summary stay focused on what the user needs, or does it include irrelevant information?
8. **Omissions**: Are there critical elements from the prompt or user query missing in the summary?

## Do **NOT** flag the following:
- Stylistic preferences that weren't specified in the prompt
- Minor wording variations that maintain the same meaning
- Reasonable interpretations of ambiguous instructions
- Natural language variations in phrasing

## Output Format
You must provide your answer in a clean JSON format that can be directly loaded with json.loads() without any modifications. The structure should be:

{{
  "issue_found": true/false,
  "comment": "<state issue in the summary found (if any) in 2-3 lines>"
}}
            """
            if not template:
                self.logger.error("Reflection prompt template has no 'template' field")
                raise Exception("Invalid reflection prompt template structure in MongoDB")

            self.logger.info("Retrieved reflection prompt template from MongoDB")
            return template

        except Exception as e:
            self.logger.error(f"Error retrieving reflection prompt from MongoDB: {e}")
            raise

    async def _save_reflection_to_chat_history(
        self,
        conversation_id: str,
        message_id: str,
        user_email: str,
        reflection_data: Dict[str, Any]
    ) -> None:
        """
        Save reflection data to MongoDB chat history.

        Args:
            conversation_id: Conversation identifier
            message_id: Message identifier (will append '_reflection' to make unique)
            user_email: User's email address
            reflection_data: Combined reflection data to save

        Raises:
            Exception: If saving to MongoDB fails
        """
        try:
            self.logger.debug(
                f"Preparing to save reflection data to chat history for conversation {conversation_id}"
            )

            # Create ChatHistoryManager instance
            chat_history_manager = ChatHistoryManager(
                userid=user_email,
                conversation_id=conversation_id,
                chat_title="",  # Not needed for adding messages to existing conversation
                logger=self.logger
            )

            # Create unique message_id for reflection by appending '_reflection'
            reflection_message_id = f"{message_id}_reflection"

            # Persist reflection data as a new message with role "reflections"
            # This will be stored alongside the user query and assistant response
            persist_response = await chat_history_manager.persist(
                role=chat_history_manager.Role.REFLECTIONS.value,
                message_id=reflection_message_id,
                content=reflection_data,  # Combined reflection data as content
                schema_name=""  # Not applicable for reflection data
            )

            if persist_response.persisted_on_mongo:
                self.logger.info(
                    f"Reflection data successfully persisted to MongoDB for conversation {conversation_id}"
                )
            else:
                self.logger.warning(
                    f"Reflection data was not persisted to MongoDB for conversation {conversation_id}"
                )

        except Exception as e:
            self.logger.error(
                f"Error saving reflection data to chat history: {e}"
            )
            raise

    def _combine_reflection_results(
        self,
        endpoint_result: Dict[str, Any],
        reflection_result: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Combine results from endpoint call and reflection.

        Args:
            endpoint_result: Result from get_reflections endpoint
            reflection_result: Result from LLM reflection

        Returns:
            Dict containing combined results
        """
        return {
            "type": "summary_reflection",
            "timestamp": datetime.now().isoformat(),
            "reflections_data": endpoint_result,
            "reflection_analysis": reflection_result,
            "combined_status": "success" if (
                endpoint_result.get("status") == "success" and
                reflection_result.get("status") == "success"
            ) else "partial_success"
        }
