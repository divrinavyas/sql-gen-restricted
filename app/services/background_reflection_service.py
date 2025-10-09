"""
Background Reflection Service for Summary Quality Analysis.

This module handles the background process that runs after summary generation,
performing parallel reflection tasks including external endpoint calls and LLM-based
summary quality analysis.
"""

import asyncio
import json
import re
from datetime import datetime
from typing import Dict, Any

import aiohttp

from app.services import get_ssl_context
from app.services.chat_history import ChatHistoryManager
from app.services.query_llama import PepXLlama
from app.utils.keyvault_secrets import get_settings
from app.utils.mongo_connector import MongoAdapter, MongoCollections, QueryBuilder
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
                reflection_result=reflection_result,
                user_id=user_email,
                conversation_id=conversation_id,
                message_id=message_id
            )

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

            # WebSocket message maintains original structure with nested data
            websocket_message = {
                    "type": "summary_reflection_complete",
                    "conversation_id": conversation_id,
                    "message_id": message_id,
                    "data": combined_result,  # Keep original "data" key for WebSocket
                    "timestamp": datetime.now().isoformat()
                }

            print("===== WebSocket Message =====")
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

            # Extract the response text
            response_text = reflection_response.get("response", "")

            # Parse JSON from response (removing code blocks if present)
            parsed_reflection = self._parse_llm_json_response(response_text)

            return {
                "status": "success",
                "final_reflection": parsed_reflection,
                "timestamp": datetime.now().isoformat()
            }

        except Exception as e:
            self.logger.error(
                f"Error performing summary reflection for conversation {conversation_id}: {e}"
            )
            raise

    def _parse_llm_json_response(self, response_text: str) -> Dict[str, Any]:
        """
        Parse JSON from LLM response, handling code blocks and other formatting.

        Args:
            response_text: Raw response text from LLM

        Returns:
            Dict containing parsed JSON

        Raises:
            json.JSONDecodeError: If JSON cannot be parsed
        """
        try:
            # Remove markdown code blocks if present
            cleaned_text = response_text.strip()

            # Remove ```json and ``` markers
            if cleaned_text.startswith("```"):
                # Find the actual JSON content between code blocks
                lines = cleaned_text.split("\n")
                json_lines = []
                in_code_block = False

                for line in lines:
                    if line.strip().startswith("```"):
                        in_code_block = not in_code_block
                        continue
                    if in_code_block or not line.strip().startswith("```"):
                        json_lines.append(line)

                cleaned_text = "\n".join(json_lines).strip()

            # Try to parse JSON
            parsed = json.loads(cleaned_text)
            return parsed

        except json.JSONDecodeError as e:
            self.logger.error(f"Failed to parse LLM JSON response: {e}")
            self.logger.error(f"Response text was: {response_text}")
            # Return error structure instead of raising
            return {
                "issue_found": None,
                "comment": f"Failed to parse LLM response: {str(e)}"
            }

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
CRITICAL: You must return ONLY a raw JSON object. Do NOT wrap it in markdown code blocks or use any backticks.
Do NOT include ```json or ``` markers.
Return the JSON directly as plain text.

The JSON structure must be:
{{
  "issue_found": true or false,
  "comment": "state issue in the summary found (if any) in 2-3 lines"
}}

Example of correct output:
{{"issue_found": false, "comment": "The summary accurately addresses all requirements."}}

Example of INCORRECT output (do not do this):
```json
{{"issue_found": false, "comment": "..."}}
```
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
        Update the assistant message in MongoDB to add reflections data.

        Instead of creating a new message, we update the existing assistant message
        to add the reflections object inside content.summary_response.

        Args:
            conversation_id: Conversation identifier
            message_id: Message identifier
            user_email: User's email address
            reflection_data: Reflections dict to add to assistant message

        Raises:
            Exception: If updating MongoDB fails
        """
        try:
            self.logger.debug(
                f"Updating assistant message with reflection data for conversation {conversation_id}"
            )

            # Connect to MongoDB
            mongo_adapter = MongoAdapter(logger=self.logger)
            query_builder = QueryBuilder()

            # Build query to find the specific conversation and assistant message
            query = (
                query_builder
                .add_condition("conversationId", "=", conversation_id)
                .add_condition("userId", "=", user_email)
                .build()
            )

            # First, fetch the conversation to locate the assistant message
            conversations = await mongo_adapter.execute_query(
                collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
                query=query,
                limit=1
            )

            if not conversations or len(conversations) == 0:
                self.logger.error(
                    f"Conversation {conversation_id} not found for user {user_email}"
                )
                raise Exception(f"Conversation {conversation_id} not found")

            conversation = conversations[0]
            print("conversation found")
            messages = conversation.get("messages", [])

            # Find the assistant message with matching message_id
            message_index = None
            for idx, msg in enumerate(messages):
                if msg.get("message_id") == message_id and msg.get("role") == "assistant":
                    message_index = idx
                    break

            if message_index is None:
                self.logger.error(
                    f"Assistant message with ID {message_id} not found in conversation {conversation_id}"
                )
                raise Exception(f"Assistant message {message_id} not found")

            print("message found")
            # Update the message content to add reflections
            # The reflections should be added at content.summary_response.reflections
            if "content" not in messages[message_index]:
                messages[message_index]["content"] = {}

            if "summary_response" not in messages[message_index]["content"]:
                messages[message_index]["content"]["summary_response"] = {}

            # Add reflections at the same level as answer, calculations, etc.
            messages[message_index]["content"]["summary_response"]["reflections"] = reflection_data

            # Update the conversation in MongoDB
            update_query = {
                "conversationId": conversation_id,
                "userId": user_email
            }
            update_operation = {
                "$set": {"messages": messages}
            }

            print("===== Updated message with reflections =====")
            print(messages)
            print("============================================")

            await mongo_adapter.update_document(
                collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
                query=update_query,
                update=update_operation
            )

            self.logger.info(
                f"Successfully updated assistant message with reflection data for conversation {conversation_id}"
            )

        except Exception as e:
            self.logger.error(
                f"Error updating assistant message with reflection data: {e}"
            )
            raise

    def _combine_reflection_results(
        self,
        endpoint_result: Dict[str, Any],
        reflection_result: Dict[str, Any],
        user_id: str,
        conversation_id: str,
        message_id: str
    ) -> Dict[str, Any]:
        """
        Combine results from endpoint call and LLM reflection.

        The endpoint returns reflections from multiple steps (query_decomposition, etc.)
        The LLM returns final_reflection for summary quality.
        We combine them into a single reflections object.

        Args:
            endpoint_result: Result from get_reflections endpoint with reflections dict
            reflection_result: Result from LLM with final_reflection
            user_id: User email for metadata
            conversation_id: Conversation ID for metadata
            message_id: Message ID for metadata

        Returns:
            Dict containing all reflections in a single object
        """
        # Extract reflections from endpoint
        reflections_dict = {}

        if endpoint_result.get("status") == "success":
            endpoint_data = endpoint_result.get("data", {})
            endpoint_reflections = endpoint_data.get("reflections", {})
            reflections_dict = endpoint_reflections.copy()

        # Add final_reflection from LLM with metadata to match other reflections
        if reflection_result.get("status") == "success":
            final_reflection_data = reflection_result.get("final_reflection", {})
            
            # Add metadata fields to match other reflection objects
            final_reflection_with_metadata = {
                **final_reflection_data,  # issue_found, comment from LLM
                "status": "success",
                "timestamp": reflection_result.get("timestamp", datetime.now().isoformat()),
                "user_id": user_id,
                "conversation_id": conversation_id,
                "message_id": message_id,
                "reflection_type": "summary"
            }
            
            reflections_dict["final_reflection"] = final_reflection_with_metadata

        return reflections_dict
