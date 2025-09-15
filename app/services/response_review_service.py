"""
Response Review Service for analyzing query responses and detecting quality issues.

This service uses LLM to analyze generated responses for potential quality issues
and sends notifications via WebSocket when improvements are needed.
"""

import asyncio
import json
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional

from app.models.query import FinalResponse
from app.services.query_llama import PepXLlama
from app.utils.logger import get_logger
from app.utils.websocket_manager import connection_manager

logger = get_logger()


class ReviewErrorType(Enum):
    """Enumeration of different types of review errors for comprehensive error handling."""

    LLM_CONNECTION_ERROR = "llm_connection_error"
    LLM_TIMEOUT_ERROR = "llm_timeout_error"
    LLM_RESPONSE_ERROR = "llm_response_error"
    DATA_EXTRACTION_ERROR = "data_extraction_error"
    PROMPT_GENERATION_ERROR = "prompt_generation_error"
    JSON_PARSING_ERROR = "json_parsing_error"
    WEBSOCKET_ERROR = "websocket_error"
    VALIDATION_ERROR = "validation_error"
    CONFIGURATION_ERROR = "configuration_error"
    AUTHENTICATION_ERROR = "authentication_error"
    UNKNOWN_ERROR = "unknown_error"


class ReviewError(Exception):
    """Custom exception class for review service errors with detailed context."""

    def __init__(self, error_type: ReviewErrorType, message: str, original_error: Exception = None, context: Dict = None):
        """
        Initialize review error with comprehensive context.

        Args:
            error_type: Type of error from ReviewErrorType enum
            message: Human-readable error message
            original_error: Original exception that caused this error
            context: Additional context information
        """
        self.error_type = error_type
        self.message = message
        self.original_error = original_error
        self.context = context or {}
        self.timestamp = datetime.now()

        super().__init__(f"{error_type.value}: {message}")


class ErrorTracker:
    """Track and aggregate errors for monitoring and circuit breaker patterns."""

    def __init__(self):
        self.error_counts = {}
        self.last_errors = {}
        self.circuit_breaker_threshold = 5
        self.circuit_breaker_window = 300  # 5 minutes

    def record_error(self, conversation_id: str, error: ReviewError):
        """Record an error for tracking and circuit breaker logic."""
        now = datetime.now()

        if conversation_id not in self.error_counts:
            self.error_counts[conversation_id] = {}
            self.last_errors[conversation_id] = []

        error_type = error.error_type.value
        self.error_counts[conversation_id][error_type] = self.error_counts[conversation_id].get(error_type, 0) + 1

        # Keep track of recent errors for circuit breaker
        self.last_errors[conversation_id].append({"timestamp": now, "error_type": error_type, "message": error.message})

        # Clean old errors outside the window
        cutoff_time = now.timestamp() - self.circuit_breaker_window
        self.last_errors[conversation_id] = [err for err in self.last_errors[conversation_id] if err["timestamp"].timestamp() > cutoff_time]

    def should_skip_review(self, conversation_id: str) -> bool:
        """Check if review should be skipped due to circuit breaker."""
        if conversation_id not in self.last_errors:
            return False

        recent_errors = len(self.last_errors[conversation_id])
        return recent_errors >= self.circuit_breaker_threshold

    def get_error_summary(self, conversation_id: str) -> Dict:
        """Get error summary for a conversation."""
        if conversation_id not in self.error_counts:
            return {"total_errors": 0, "error_types": {}, "recent_errors": 0}

        recent_errors = len(self.last_errors.get(conversation_id, []))
        return {
            "total_errors": sum(self.error_counts[conversation_id].values()),
            "error_types": self.error_counts[conversation_id].copy(),
            "recent_errors": recent_errors,
            "circuit_breaker_active": recent_errors >= self.circuit_breaker_threshold,
        }


# Global error tracker instance
_error_tracker = ErrorTracker()


class ResponseReviewService:
    """
    Service for reviewing query responses and identifying quality issues.

    Uses LLM to analyze responses for:
    - Factual inconsistencies between data and summary
    - Logical errors or contradictions
    - Missing important information from the data
    - Misinterpretation of the original query
    - Incomplete or unclear explanations
    """

    def __init__(self, bearer_token: str = ""):
        """
        Initialize the response review service.

        Args:
            bearer_token: Authorization token for LLM service
        """
        self.llm_client = PepXLlama(
            bearer_token=bearer_token,
            model="llama-3.3-70b-optimized",
            max_token=1000,
            temperature=0.1,  # Low temperature for consistent analysis
            top_n=1,
            logger=logger,
        )
        logger.info("ResponseReviewService initialized")

    async def review_response(self, response: FinalResponse, original_query: str, user_email: str, conversation_id: str, bearer_token: str = "") -> None:
        """
        Review the response for potential issues and notify the user if found with comprehensive error handling.
        This runs as a background task and does not block the main query flow.

        Args:
            response: The generated response to review
            original_query: The original user query
            user_email: User's email address
            conversation_id: Conversation identifier
            bearer_token: Authorization token for LLM service
        """
        # Check circuit breaker to avoid repeated failures
        if _error_tracker.should_skip_review(conversation_id):
            logger.warning(f"Skipping review for conversation {conversation_id} due to circuit breaker")
            return

        try:
            logger.info(f"Starting background review of response for conversation {conversation_id}")

            # Update LLM client with current token if provided with validation
            try:
                if bearer_token:
                    self.llm_client = PepXLlama(bearer_token=bearer_token, model="llama-3.3-70b-optimized", max_token=1000, temperature=0.1, top_n=1, logger=logger)
            except Exception as e:
                raise ReviewError(
                    ReviewErrorType.CONFIGURATION_ERROR,
                    f"Failed to configure LLM client: {str(e)}",
                    original_error=e,
                    context={"conversation_id": conversation_id, "bearer_token_provided": bool(bearer_token)},
                )

            # Extract response content for review with error handling
            try:
                response_to_review = self._extract_response_data(response, original_query)
                if not response_to_review:
                    raise ReviewError(ReviewErrorType.DATA_EXTRACTION_ERROR, "Failed to extract response data", context={"conversation_id": conversation_id})
            except ReviewError:
                raise
            except Exception as e:
                raise ReviewError(
                    ReviewErrorType.DATA_EXTRACTION_ERROR, f"Error extracting response data: {str(e)}", original_error=e, context={"conversation_id": conversation_id}
                )

            # Create review prompt for LLM with error handling
            try:
                prompt = self._create_review_prompt(response_to_review)
                if not prompt:
                    raise ReviewError(ReviewErrorType.PROMPT_GENERATION_ERROR, "Failed to generate review prompt", context={"conversation_id": conversation_id})
            except ReviewError:
                raise
            except Exception as e:
                raise ReviewError(
                    ReviewErrorType.PROMPT_GENERATION_ERROR, f"Error creating review prompt: {str(e)}", original_error=e, context={"conversation_id": conversation_id}
                )

            # Send to LLM for review with timeout and error handling
            try:
                review_result = await asyncio.wait_for(
                    self.llm_client.invoke(prompt),
                    timeout=30.0,  # 30 second timeout
                )
                if not review_result:
                    raise ReviewError(ReviewErrorType.LLM_RESPONSE_ERROR, "LLM service returned empty result", context={"conversation_id": conversation_id})
            except asyncio.TimeoutError:
                raise ReviewError(ReviewErrorType.LLM_TIMEOUT_ERROR, "LLM service call timed out after 30 seconds", context={"conversation_id": conversation_id})
            except Exception as e:
                if "connection" in str(e).lower() or "network" in str(e).lower():
                    error_type = ReviewErrorType.LLM_CONNECTION_ERROR
                elif "auth" in str(e).lower() or "unauthorized" in str(e).lower():
                    error_type = ReviewErrorType.AUTHENTICATION_ERROR
                else:
                    error_type = ReviewErrorType.LLM_RESPONSE_ERROR
                raise ReviewError(error_type, f"LLM service call failed: {str(e)}", original_error=e, context={"conversation_id": conversation_id})

            # Extract content from LLM response with error handling
            try:
                llm_content = self._extract_llm_content(review_result)
                if not llm_content:
                    raise ReviewError(
                        ReviewErrorType.LLM_RESPONSE_ERROR,
                        "Failed to extract content from LLM response",
                        context={"conversation_id": conversation_id, "review_result": str(review_result)[:500]},
                    )
            except ReviewError:
                raise
            except Exception as e:
                raise ReviewError(ReviewErrorType.LLM_RESPONSE_ERROR, f"Error extracting LLM content: {str(e)}", original_error=e, context={"conversation_id": conversation_id})

            # Parse the result to determine if there are issues with error handling
            try:
                issues_found = self._parse_review_result(llm_content)
            except Exception as e:
                raise ReviewError(
                    ReviewErrorType.JSON_PARSING_ERROR,
                    f"Error parsing review result: {str(e)}",
                    original_error=e,
                    context={"conversation_id": conversation_id, "llm_content": str(llm_content)[:500]},
                )

            # Send notification if issues found
            if issues_found:
                try:
                    await self._send_notification(user_email, conversation_id, issues_found)
                    logger.info(f"Response issues found and notification sent for conversation {conversation_id}")
                except Exception as e:
                    # Log warning but don't fail the review if notification fails
                    logger.warning(
                        f"Failed to send notification for conversation {conversation_id}: {str(e)}",
                        extra={"conversation_id": conversation_id, "user_email": user_email, "issues_found": issues_found},
                    )
            else:
                logger.info(f"No issues found in response for conversation {conversation_id}")

        except ReviewError as e:
            # Handle known review errors with specific logging and tracking
            _error_tracker.record_error(conversation_id, e)
            logger.error(
                f"Review error for conversation {conversation_id}: {e.message}",
                extra={
                    "error_type": e.error_type.value,
                    "conversation_id": conversation_id,
                    "user_email": user_email,
                    "context": e.context,
                    "original_error": str(e.original_error) if e.original_error else None,
                },
            )
            # Don't raise the exception to avoid affecting the main query flow

        except Exception as e:
            # Handle unexpected errors
            error = ReviewError(
                ReviewErrorType.UNKNOWN_ERROR,
                f"Unexpected error during response review: {str(e)}",
                original_error=e,
                context={"conversation_id": conversation_id, "user_email": user_email},
            )
            _error_tracker.record_error(conversation_id, error)
            logger.error(
                f"Unexpected error in response review for conversation {conversation_id}: {str(e)}",
                extra={"conversation_id": conversation_id, "user_email": user_email, "error_type": "unknown_error"},
            )
            # Don't raise the exception to avoid affecting the main query flow

    def _extract_response_data(self, response: FinalResponse, original_query: str) -> Dict[str, Any]:
        """
        Extract relevant data from the response for review with comprehensive error handling.

        Args:
            response: The FinalResponse object
            original_query: The original user query

        Returns:
            Dict containing extracted response data

        Raises:
            ReviewError: If critical data extraction fails
        """
        try:
            if not response:
                raise ReviewError(ReviewErrorType.VALIDATION_ERROR, "Response object is None or empty", context={"original_query": original_query})

            # Extract summary data with error handling
            summary_data = {}
            try:
                if response.summary_response:
                    summary_data = {
                        "answer": getattr(response.summary_response, "answer", ""),
                        "calculations": getattr(response.summary_response, "calculations", ""),
                        "assumptions": getattr(response.summary_response, "assumptions", ""),
                        "additional_information": getattr(response.summary_response, "additional_information", ""),
                        "framed_query": getattr(response.summary_response, "framed_query", ""),
                        "critical_analysis": getattr(response.summary_response, "critical_analysis", ""),
                    }
            except Exception as e:
                logger.warning(f"Error extracting summary data: {str(e)}")
                summary_data = {"extraction_error": str(e)}

            # Extract backend data with error handling
            backend_data = {}
            try:
                if response.backend_response and response.backend_response.data:
                    backend_data = {
                        "answer": getattr(response.backend_response.data, "answer", ""),
                        "intent": getattr(response.backend_response.data, "intent", ""),
                        "scenario": getattr(response.backend_response.data, "scenario", ""),
                        "framed_question": getattr(response.backend_response.data, "framed_question", ""),
                        "glossary": getattr(response.backend_response.data, "glossary", []),
                        "terms": getattr(response.backend_response.data, "terms", []),
                        "error": getattr(response.backend_response.data, "error", None),
                    }
            except Exception as e:
                logger.warning(f"Error extracting backend data: {str(e)}")
                backend_data = {"extraction_error": str(e)}

            # Extract SQL outputs with error handling
            sql_data = []
            try:
                if response.sql_outputs:
                    for sql_output in response.sql_outputs:
                        try:
                            if hasattr(sql_output, "queries"):
                                for query in sql_output.queries:
                                    sql_data.append(
                                        {
                                            "user_query": getattr(query, "user_query", ""),
                                            "sql_query": getattr(query, "sql_query", ""),
                                            "status": getattr(query, "status", ""),
                                            "error": getattr(query, "error", None),
                                        }
                                    )
                        except Exception as e:
                            logger.warning(f"Error extracting SQL output: {str(e)}")
                            sql_data.append({"extraction_error": str(e)})
            except Exception as e:
                logger.warning(f"Error extracting SQL outputs: {str(e)}")
                sql_data = [{"extraction_error": str(e)}]

            # Validate that we have some data to review
            has_content = summary_data.get("answer") or backend_data.get("answer") or sql_data

            if not has_content:
                raise ReviewError(
                    ReviewErrorType.DATA_EXTRACTION_ERROR,
                    "No meaningful content extracted from response for review",
                    context={"original_query": original_query, "summary_keys": list(summary_data.keys()), "backend_keys": list(backend_data.keys()), "sql_count": len(sql_data)},
                )

            return {
                "original_query": original_query,
                "summary": summary_data,
                "backend": backend_data,
                "sql_outputs": sql_data,
                "has_error": bool(backend_data.get("error")) or any(sql.get("error") for sql in sql_data),
            }

        except ReviewError:
            # Re-raise review errors
            raise
        except Exception as e:
            # Wrap unexpected errors
            raise ReviewError(
                ReviewErrorType.DATA_EXTRACTION_ERROR, f"Unexpected error during response data extraction: {str(e)}", original_error=e, context={"original_query": original_query}
            )

    def _create_review_prompt(self, response_data: Dict[str, Any]) -> str:
        """
        Create a comprehensive prompt for the LLM to review the response.

        This method implements the comprehensive prompt template design for T002.2
        with detailed instructions for each of the 5 main issue categories.

        Args:
            response_data: Extracted response data

        Returns:
            str: Formatted comprehensive prompt for LLM review
        """
        summary_text = response_data.get("summary", {}).get("answer", "")
        calculations = response_data.get("summary", {}).get("calculations", "")
        assumptions = response_data.get("summary", {}).get("assumptions", "")
        critical_analysis = response_data.get("summary", {}).get("critical_analysis", "")
        backend_answer = response_data.get("backend", {}).get("answer", "")
        backend_intent = response_data.get("backend", {}).get("intent", "")
        backend_scenario = response_data.get("backend", {}).get("scenario", "")
        sql_outputs = response_data.get("sql_outputs", [])
        has_error = response_data.get("has_error", False)

        # Format SQL information with more detail
        sql_info = ""
        if sql_outputs:
            sql_entries = []
            for i, sql in enumerate(sql_outputs[:3]):  # Limit to first 3 queries
                status = sql.get("status", "Unknown")
                query_text = sql.get("sql_query", "N/A")[:300]  # More context
                user_query = sql.get("user_query", "N/A")[:200]
                error = sql.get("error", None)

                entry = f"SQL {i + 1}:\n  User Intent: {user_query}\n  Query: {query_text}...\n  Status: {status}"
                if error:
                    entry += f"\n  Error: {str(error)[:200]}"
                sql_entries.append(entry)
            sql_info = "\n\n".join(sql_entries)

        # Determine query complexity for context
        query_complexity = "simple" if len(response_data["original_query"]) < 50 else "complex"

        return f"""You are an expert AI response quality reviewer for business intelligence queries. \
Your role is to identify issues that could mislead business users or provide incorrect insights.

CONTEXT:
Original Query: "{response_data["original_query"]}"
Query Complexity: {query_complexity}
System Error Present: {has_error}

RESPONSE COMPONENTS TO REVIEW:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

SUMMARY ANSWER:
{summary_text[:1500] if summary_text else "[NO SUMMARY PROVIDED]"}

CALCULATIONS/METHODOLOGY:
{calculations[:800] if calculations else "[NO CALCULATIONS PROVIDED]"}

ASSUMPTIONS MADE:
{assumptions[:800] if assumptions else "[NO ASSUMPTIONS PROVIDED]"}

CRITICAL ANALYSIS:
{critical_analysis[:800] if critical_analysis else "[NO CRITICAL ANALYSIS PROVIDED]"}

BACKEND PROCESSING:
Answer: {backend_answer[:600] if backend_answer else "[NO BACKEND ANSWER]"}
Intent: {backend_intent[:300] if backend_intent else "[NO INTENT DETECTED]"}
Scenario: {backend_scenario[:300] if backend_scenario else "[NO SCENARIO IDENTIFIED]"}

SQL EXECUTION DETAILS:
{sql_info if sql_info else "[NO SQL QUERIES EXECUTED]"}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

COMPREHENSIVE REVIEW CRITERIA:

1. FACTUAL INCONSISTENCY ANALYSIS:
   - Do the numbers/facts in the summary match the SQL results?
   - Are calculations arithmetically correct?
   - Do conclusions align with the actual data presented?
   - Are percentages, trends, and comparisons accurate?

2. LOGICAL ERROR DETECTION:
   - Are there contradictory statements within the response?
   - Do the assumptions logically support the conclusions?
   - Is the reasoning chain coherent and valid?
   - Are there impossible or implausible claims?

3. MISSING CRITICAL INFORMATION:
   - Are important data points or context omitted?
   - Should caveats or limitations be mentioned?
   - Are relevant business implications overlooked?
   - Is the time period or scope adequately specified?

4. QUERY MISINTERPRETATION:
   - Does the response actually answer what was asked?
   - Are there signs the system misunderstood the intent?
   - Does the backend intent match the original query?
   - Are the wrong metrics or dimensions being analyzed?

5. UNCLEAR/INCOMPLETE EXPLANATION:
   - Are technical terms explained for business users?
   - Is the response actionable and clear?
   - Are the methodology and assumptions transparent?
   - Could the explanation confuse or mislead users?

SEVERITY GUIDELINES:
- HIGH: Could lead to incorrect business decisions or significant misunderstanding
- MEDIUM: May cause confusion but unlikely to lead to major errors
- LOW: Minor clarity issues or small omissions

REVIEW INSTRUCTIONS:
- Focus on issues that could impact business decision-making
- Consider the user's likely expertise level (business analyst, not data scientist)
- Flag any technical errors or methodological problems
- Prioritize clarity and accuracy over minor stylistic concerns
- If errors are present in SQL execution, assess impact on final answer

OUTPUT FORMAT:
If you identify ANY quality issues, respond with:
{{
    "has_issues": true,
    "issues": [
        {{
            "issue_type": "factual_inconsistency|logical_error|missing_information|query_misinterpretation|unclear_explanation",
            "description": "Specific, actionable description of what is wrong",
            "severity": "high|medium|low",
            "evidence": "Quote or reference the problematic part",
            "impact": "How this could affect business users"
        }}
    ],
    "suggestion": "Specific recommendation for user to improve query or interpret results",
    "confidence": "high|medium|low"
}}

If no significant issues are found, respond with:
{{
    "has_issues": false,
    "confidence": "high|medium|low"
}}

CRITICAL: Respond ONLY with valid JSON. No additional text, explanations, or formatting marks."""

    def _extract_llm_content(self, llm_response: Dict[str, Any]) -> str:
        """
        Extract content from LLM response.

        Args:
            llm_response: Response from LLM service

        Returns:
            str: Extracted content
        """
        try:
            if isinstance(llm_response, dict):
                # PepXLlama returns response in "response" key, not "content"
                return llm_response.get("response", "")
            elif isinstance(llm_response, str):
                return llm_response
            else:
                logger.warning(f"Unexpected LLM response format: {type(llm_response)}")
                return str(llm_response)
        except Exception as e:
            logger.error(f"Error extracting LLM content: {e}")
            return ""

    def _parse_review_result(self, review_result: str) -> Optional[Dict]:
        """
        Parse the LLM review result to extract issues with comprehensive error handling.

        This method implements robust JSON parsing for T002.3 with multiple fallback strategies
        to handle malformed JSON gracefully.

        Args:
            review_result: Raw result from LLM

        Returns:
            Dict with issues if found, None otherwise

        Raises:
            ReviewError: If parsing fails completely or result is invalid
        """
        if not review_result or not review_result.strip():
            raise ReviewError(ReviewErrorType.VALIDATION_ERROR, "Empty or None review result received from LLM", context={"review_result_type": type(review_result).__name__})

        # Define valid issue types and severity levels for validation
        valid_issue_types = {"factual_inconsistency", "logical_error", "missing_information", "query_misinterpretation", "unclear_explanation", "unknown"}
        valid_severities = {"high", "medium", "low"}
        valid_confidence_levels = {"high", "medium", "low"}

        # Try multiple parsing strategies with comprehensive error handling
        parsing_strategies = [
            ("standard", self._parse_strategy_standard),
            ("repair_quotes", self._parse_strategy_repair_quotes),
            ("extract_json", self._parse_strategy_extract_json_object),
            ("fallback_regex", self._parse_strategy_fallback_regex),
        ]

        result = None
        last_error = None

        for strategy_name, strategy in parsing_strategies:
            try:
                result = strategy(review_result.strip())
                if result:
                    logger.debug(f"Successfully parsed result using strategy: {strategy_name}")
                    break
            except json.JSONDecodeError as e:
                last_error = e
                logger.debug(f"JSON parsing strategy '{strategy_name}' failed: {str(e)}")
                continue
            except Exception as e:
                last_error = e
                logger.debug(f"Parsing strategy '{strategy_name}' failed: {str(e)}")
                continue

        if not result:
            raise ReviewError(
                ReviewErrorType.JSON_PARSING_ERROR,
                "All JSON parsing strategies failed for review result",
                original_error=last_error,
                context={
                    "review_result_preview": review_result[:200] + "..." if len(review_result) > 200 else review_result,
                    "result_length": len(review_result),
                    "strategies_tried": [name for name, _ in parsing_strategies],
                },
            )

        # Comprehensive validation and sanitization with error handling
        try:
            validated_result = self._validate_and_sanitize_result(result, valid_issue_types, valid_severities, valid_confidence_levels)
            return validated_result
        except Exception as e:
            raise ReviewError(
                ReviewErrorType.VALIDATION_ERROR,
                f"Result validation failed: {str(e)}",
                original_error=e,
                context={"parsed_result": result, "valid_issue_types": list(valid_issue_types), "valid_severities": list(valid_severities)},
            )

    def _parse_strategy_standard(self, result_text: str) -> Optional[Dict]:
        """Standard JSON parsing with basic cleaning."""
        # Remove markdown code blocks
        if result_text.startswith("```json"):
            result_text = result_text[7:]
        elif result_text.startswith("```"):
            result_text = result_text[3:]
        if result_text.endswith("```"):
            result_text = result_text[:-3]

        # Remove any leading/trailing whitespace and common prefixes
        result_text = result_text.strip()
        if result_text.startswith("Result:") or result_text.startswith("Response:"):
            result_text = result_text.split(":", 1)[1].strip()

        return json.loads(result_text)

    def _parse_strategy_repair_quotes(self, result_text: str) -> Optional[Dict]:
        """Attempt to repair common quote-related JSON issues."""
        import re

        # Clean and normalize the text
        result_text = self._clean_json_text(result_text)

        # Fix common quote issues
        # Replace smart quotes with regular quotes
        result_text = re.sub(r'["""]', '"', result_text)
        result_text = re.sub(r"[''']", "'", result_text)

        # Fix single quotes in JSON (replace with double quotes for property names)
        result_text = re.sub(r"'([^']+)':", r'"\1":', result_text)

        # Handle trailing commas
        result_text = re.sub(r",(\s*[}\]])", r"\1", result_text)

        return json.loads(result_text)

    def _parse_strategy_extract_json_object(self, result_text: str) -> Optional[Dict]:
        """Extract JSON object from mixed content."""
        import re

        # Try to find JSON object boundaries
        json_pattern = r"\{.*\}"
        matches = re.findall(json_pattern, result_text, re.DOTALL)

        for match in matches:
            try:
                # Clean the extracted JSON
                cleaned = self._clean_json_text(match)
                return json.loads(cleaned)
            except Exception:
                continue

        return None

    def _parse_strategy_fallback_regex(self, result_text: str) -> Optional[Dict]:
        """Fallback strategy using regex to extract key information."""
        import re

        # Try to extract basic structure using regex
        has_issues_match = re.search(r'"has_issues":\s*(true|false)', result_text, re.IGNORECASE)

        if not has_issues_match:
            return None

        has_issues = has_issues_match.group(1).lower() == "true"

        result = {"has_issues": has_issues}

        if has_issues:
            # Extract issues array
            issues = []
            issue_patterns = [
                r'"issue_type":\s*"([^"]+)".*?"description":\s*"([^"]+)".*?"severity":\s*"([^"]+)"',
                r'"description":\s*"([^"]+)".*?"issue_type":\s*"([^"]+)".*?"severity":\s*"([^"]+)"',
            ]

            for pattern in issue_patterns:
                matches = re.findall(pattern, result_text, re.DOTALL | re.IGNORECASE)
                for match in matches:
                    if len(match) >= 3:
                        issue = {
                            "issue_type": match[0] if pattern.startswith('"issue_type"') else match[1],
                            "description": match[1] if pattern.startswith('"issue_type"') else match[0],
                            "severity": match[2],
                            "evidence": "",
                            "impact": "",
                        }
                        issues.append(issue)

            if issues:
                result["issues"] = issues

            # Extract suggestion
            suggestion_match = re.search(r'"suggestion":\s*"([^"]+)"', result_text, re.IGNORECASE)
            if suggestion_match:
                result["suggestion"] = suggestion_match.group(1)

        # Extract confidence
        confidence_match = re.search(r'"confidence":\s*"([^"]+)"', result_text, re.IGNORECASE)
        if confidence_match:
            result["confidence"] = confidence_match.group(1)

        return result

    def _clean_json_text(self, text: str) -> str:
        """Clean text for better JSON parsing."""
        # Remove markdown blocks
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]

        # Remove common prefixes
        prefixes = ["Result:", "Response:", "JSON:", "Output:"]
        for prefix in prefixes:
            if text.strip().startswith(prefix):
                text = text.split(prefix, 1)[1].strip()

        return text.strip()

    def _validate_and_sanitize_result(self, result: Dict, valid_issue_types: set, valid_severities: set, valid_confidence_levels: set) -> Optional[Dict]:
        """Validate and sanitize the parsed result."""
        try:
            # Validate basic structure
            if not isinstance(result, dict):
                logger.warning("Parsed result is not a dictionary")
                return None

            # Validate has_issues field
            has_issues = result.get("has_issues", False)
            if not isinstance(has_issues, bool):
                # Try to convert string to boolean
                if isinstance(has_issues, str):
                    has_issues = has_issues.lower() in ("true", "1", "yes")
                    result["has_issues"] = has_issues
                else:
                    logger.warning("has_issues field is not a boolean")
                    return None

            # If no issues, validate confidence and return
            if not has_issues:
                confidence = result.get("confidence", "medium")
                if confidence not in valid_confidence_levels:
                    logger.warning(f"Invalid confidence level: {confidence}, defaulting to medium")
                    result["confidence"] = "medium"
                return result

            # Validate issues structure for positive cases
            issues = result.get("issues", [])
            if not isinstance(issues, list):
                logger.warning("Issues field is not a list")
                return None

            if not issues:
                logger.warning("has_issues is true but no issues provided")
                return None

            # Validate and sanitize each issue
            valid_issues = []
            for i, issue in enumerate(issues):
                if not isinstance(issue, dict):
                    logger.warning(f"Issue {i} is not a dictionary, skipping")
                    continue

                # Validate required fields
                issue_type = issue.get("issue_type", "").strip()
                description = issue.get("description", "").strip()

                if not issue_type or not description:
                    logger.warning(f"Issue {i} missing required fields, skipping")
                    continue

                # Validate and sanitize issue_type
                if issue_type not in valid_issue_types:
                    logger.warning(f"Invalid issue_type '{issue_type}', defaulting to 'unknown'")
                    issue_type = "unknown"

                # Validate and sanitize severity
                severity = issue.get("severity", "medium").strip().lower()
                if severity not in valid_severities:
                    logger.warning(f"Invalid severity '{severity}', defaulting to 'medium'")
                    severity = "medium"

                # Create validated issue
                validated_issue = {
                    "issue_type": issue_type,
                    "description": description[:500],  # Limit description length
                    "severity": severity,
                    "evidence": str(issue.get("evidence", "")).strip()[:300],  # Limit evidence length
                    "impact": str(issue.get("impact", "")).strip()[:300],  # Limit impact length
                }
                valid_issues.append(validated_issue)

            if not valid_issues:
                logger.warning("No valid issues found despite has_issues=true")
                return None

            # Update result with validated issues
            result["issues"] = valid_issues

            # Validate and sanitize suggestion
            suggestion = result.get("suggestion", "Consider rephrasing your query for better results.")
            if not isinstance(suggestion, str):
                suggestion = str(suggestion)
            result["suggestion"] = suggestion.strip()[:500]  # Limit suggestion length

            # Validate confidence
            confidence = result.get("confidence", "medium").strip().lower()
            if confidence not in valid_confidence_levels:
                logger.warning(f"Invalid confidence level: {confidence}, defaulting to medium")
                confidence = "medium"
            result["confidence"] = confidence

            # Log successful parsing stats
            severity_counts = {}
            for issue in valid_issues:
                sev = issue["severity"]
                severity_counts[sev] = severity_counts.get(sev, 0) + 1

            logger.info(f"Successfully parsed {len(valid_issues)} issues with severities: {severity_counts}")

            return result

        except Exception as e:
            logger.error(f"Error validating result: {e}")
            return None

    async def _send_notification(self, user_email: str, conversation_id: str, issues: Dict) -> bool:
        """
        Send comprehensive notification to the user about identified issues with error handling.

        This method implements enhanced notification logic for T002.4 with proper formatting,
        priority handling, retry logic, and comprehensive metadata.

        Args:
            user_email: User's email address
            conversation_id: Conversation identifier
            issues: Dictionary containing issue information

        Returns:
            bool: True if notification was sent successfully, False otherwise

        Raises:
            ReviewError: If notification fails completely
        """
        try:
            # Validate inputs
            if not user_email or not conversation_id:
                raise ReviewError(
                    ReviewErrorType.VALIDATION_ERROR,
                    "Invalid user_email or conversation_id for notification",
                    context={"user_email": bool(user_email), "conversation_id": bool(conversation_id)},
                )

            if not issues or not isinstance(issues, dict):
                raise ReviewError(
                    ReviewErrorType.VALIDATION_ERROR, "Invalid issues data for notification", context={"issues_type": type(issues).__name__, "issues_empty": not issues}
                )

            # Analyze issues for notification priority and formatting with error handling
            try:
                notification_data = self._format_notification_data(issues, conversation_id)
            except Exception as e:
                raise ReviewError(
                    ReviewErrorType.DATA_EXTRACTION_ERROR,
                    f"Failed to format notification data: {str(e)}",
                    original_error=e,
                    context={"conversation_id": conversation_id, "issues_keys": list(issues.keys())},
                )

            # Create comprehensive notification with enhanced structure
            try:
                notification = {
                    "type": "response_quality_alert",
                    "subtype": "quality_issues_detected",
                    "conversation_id": conversation_id,
                    "timestamp": datetime.now().isoformat(),
                    "priority": notification_data["priority"],
                    "summary": notification_data["summary"],
                    "details": {
                        "issues": notification_data["formatted_issues"],
                        "suggestion": notification_data["suggestion"],
                        "action_items": notification_data["action_items"],
                        "confidence": issues.get("confidence", "medium"),
                    },
                    "metadata": {
                        "issue_count": len(issues.get("issues", [])),
                        "severity_breakdown": notification_data["severity_breakdown"],
                        "issue_categories": notification_data["issue_categories"],
                        "review_timestamp": datetime.now().isoformat(),
                        "confidence_level": issues.get("confidence", "medium"),
                        "notification_id": f"{conversation_id}_{int(datetime.now().timestamp())}",
                        "version": "1.0",
                    },
                    "display_options": {
                        "show_immediately": notification_data["priority"] in ["high", "critical"],
                        "auto_dismiss": notification_data["priority"] == "low",
                        "dismiss_timeout": notification_data["dismiss_timeout"],
                        "icon": notification_data["icon"],
                        "color": notification_data["color"],
                    },
                    "user_context": {"user_email": user_email, "conversation_id": conversation_id, "notification_timestamp": datetime.now().isoformat()},
                }
            except Exception as e:
                raise ReviewError(
                    ReviewErrorType.DATA_EXTRACTION_ERROR,
                    f"Failed to create notification structure: {str(e)}",
                    original_error=e,
                    context={"conversation_id": conversation_id, "notification_data_keys": list(notification_data.keys())},
                )

            # Send with retry logic and error handling
            try:
                success = await self._send_notification_with_retry(user_email, conversation_id, notification)
                if not success:
                    raise ReviewError(
                        ReviewErrorType.WEBSOCKET_ERROR,
                        "Failed to send notification after retry attempts",
                        context={"user_email": user_email, "conversation_id": conversation_id, "notification_id": notification["metadata"]["notification_id"]},
                    )

                # Log successful notification
                self._log_notification_attempt(True, user_email, conversation_id, notification_data)
                return True

            except ReviewError:
                raise
            except Exception as e:
                raise ReviewError(
                    ReviewErrorType.WEBSOCKET_ERROR,
                    f"Error during notification sending: {str(e)}",
                    original_error=e,
                    context={"user_email": user_email, "conversation_id": conversation_id},
                )

        except ReviewError:
            # Re-raise review errors
            raise
        except Exception as e:
            # Wrap unexpected errors
            raise ReviewError(
                ReviewErrorType.WEBSOCKET_ERROR,
                f"Unexpected error during notification process: {str(e)}",
                original_error=e,
                context={"user_email": user_email, "conversation_id": conversation_id},
            )

    def _format_notification_data(self, issues: Dict, conversation_id: str) -> Dict:
        """
        Format issues data into user-friendly notification structure.

        Args:
            issues: Raw issues data from LLM review
            conversation_id: Conversation identifier

        Returns:
            Dict containing formatted notification data
        """
        issues_list = issues.get("issues", [])

        # Calculate priority based on severity levels
        severity_counts = {"high": 0, "medium": 0, "low": 0}
        issue_types = set()

        for issue in issues_list:
            severity = issue.get("severity", "medium")
            severity_counts[severity] += 1
            issue_types.add(issue.get("issue_type", "unknown"))

        # Determine overall priority
        if severity_counts["high"] > 0:
            priority = "high"
        elif severity_counts["medium"] > 2:
            priority = "medium"
        elif severity_counts["medium"] > 0:
            priority = "medium"
        else:
            priority = "low"

        # Create user-friendly summary
        total_issues = len(issues_list)
        if total_issues == 1:
            summary = "1 quality issue detected in your response"
        else:
            summary = f"{total_issues} quality issues detected in your response"

        if severity_counts["high"] > 0:
            summary += f" ({severity_counts['high']} high priority)"

        # Format individual issues with user-friendly descriptions
        formatted_issues = []
        for i, issue in enumerate(issues_list):
            formatted_issue = {
                "id": f"issue_{i + 1}",
                "type": issue.get("issue_type", "unknown"),
                "title": self._get_issue_title(issue.get("issue_type", "unknown")),
                "description": issue.get("description", ""),
                "severity": issue.get("severity", "medium"),
                "evidence": issue.get("evidence", ""),
                "impact": issue.get("impact", ""),
                "user_friendly_explanation": self._get_user_friendly_explanation(issue),
                "recommended_action": self._get_recommended_action(issue),
            }
            formatted_issues.append(formatted_issue)

        # Generate actionable suggestions
        action_items = self._generate_action_items(issues_list, issue_types)

        # Create enhanced suggestion
        base_suggestion = issues.get("suggestion", "Consider rephrasing your query for better results.")
        enhanced_suggestion = self._enhance_suggestion(base_suggestion, issue_types, severity_counts)

        return {
            "priority": priority,
            "summary": summary,
            "formatted_issues": formatted_issues,
            "suggestion": enhanced_suggestion,
            "action_items": action_items,
            "severity_breakdown": severity_counts,
            "issue_categories": list(issue_types),
            "dismiss_timeout": self._get_dismiss_timeout(priority),
            "icon": self._get_priority_icon(priority),
            "color": self._get_priority_color(priority),
        }

    def _get_issue_title(self, issue_type: str) -> str:
        """Get user-friendly title for issue type."""
        titles = {
            "factual_inconsistency": "Data Accuracy Issue",
            "logical_error": "Logic Problem",
            "missing_information": "Incomplete Information",
            "query_misinterpretation": "Query Understanding Issue",
            "unclear_explanation": "Clarity Issue",
            "unknown": "Quality Concern",
        }
        return titles.get(issue_type, "Quality Issue")

    def _get_user_friendly_explanation(self, issue: Dict) -> str:
        """Create user-friendly explanation for the issue."""
        issue_type = issue.get("issue_type", "unknown")
        description = issue.get("description", "")

        explanations = {
            "factual_inconsistency": f"The numbers or facts in the response may not match the underlying data. {description}",
            "logical_error": f"There appears to be a contradiction or logical problem in the reasoning. {description}",
            "missing_information": f"Important information that could help you understand the results is missing. {description}",
            "query_misinterpretation": f"The system may have misunderstood what you were asking for. {description}",
            "unclear_explanation": f"The explanation could be clearer or more detailed. {description}",
            "unknown": f"A quality issue was detected. {description}",
        }

        return explanations.get(issue_type, description)

    def _get_recommended_action(self, issue: Dict) -> str:
        """Get recommended action based on issue type."""
        issue_type = issue.get("issue_type", "unknown")
        severity = issue.get("severity", "medium")

        actions = {
            "factual_inconsistency": "Review the data carefully and consider asking for specific metrics or time periods.",
            "logical_error": "Try rephrasing your question to be more specific about what you want to analyze.",
            "missing_information": "Ask for additional context or specify what additional details you need.",
            "query_misinterpretation": "Rephrase your question with more specific terms or examples.",
            "unclear_explanation": "Ask for a more detailed explanation or request clarification on specific points.",
            "unknown": "Consider rephrasing your query or asking for more detailed information.",
        }

        base_action = actions.get(issue_type, "Consider rephrasing your query.")

        if severity == "high":
            return f"⚠️ {base_action} This issue could significantly impact the accuracy of your results."
        elif severity == "medium":
            return f"💡 {base_action}"
        else:
            return f"ℹ️ {base_action}"

    def _generate_action_items(self, issues_list: list, issue_types: set) -> list:
        """Generate specific action items based on detected issues."""
        action_items = []

        if "factual_inconsistency" in issue_types:
            action_items.append("Double-check key numbers against the raw data")

        if "query_misinterpretation" in issue_types:
            action_items.append("Try rephrasing your question with more specific terms")

        if "missing_information" in issue_types:
            action_items.append("Ask for additional context or specify time periods")

        if "unclear_explanation" in issue_types:
            action_items.append("Request a more detailed breakdown of the analysis")

        if "logical_error" in issue_types:
            action_items.append("Review the reasoning and consider alternative approaches")

        # Always include a general action item
        if not action_items:
            action_items.append("Review the response and consider if it fully answers your question")
        else:
            action_items.append("Consider asking follow-up questions for clarification")

        return action_items

    def _enhance_suggestion(self, base_suggestion: str, issue_types: set, severity_counts: Dict) -> str:
        """Enhance the base suggestion with specific guidance."""
        if severity_counts["high"] > 0:
            prefix = "⚠️ Important: "
        elif severity_counts["medium"] > 1:
            prefix = "💡 Recommendation: "
        else:
            prefix = "ℹ️ Tip: "

        # Add specific guidance based on issue types
        specific_guidance = []
        if "factual_inconsistency" in issue_types:
            specific_guidance.append("verify key numbers")
        if "query_misinterpretation" in issue_types:
            specific_guidance.append("rephrase with more specific terms")
        if "missing_information" in issue_types:
            specific_guidance.append("ask for additional context")

        if specific_guidance:
            enhanced = f"{prefix}{base_suggestion} Specifically, try to {', '.join(specific_guidance)}."
        else:
            enhanced = f"{prefix}{base_suggestion}"

        return enhanced

    def _get_dismiss_timeout(self, priority: str) -> int:
        """Get auto-dismiss timeout in seconds based on priority."""
        timeouts = {
            "high": 0,  # Never auto-dismiss
            "medium": 30,  # 30 seconds
            "low": 15,  # 15 seconds
        }
        return timeouts.get(priority, 20)

    def _get_priority_icon(self, priority: str) -> str:
        """Get icon based on priority."""
        icons = {"high": "⚠️", "medium": "💡", "low": "ℹ️"}
        return icons.get(priority, "📝")

    def _get_priority_color(self, priority: str) -> str:
        """Get color scheme based on priority."""
        colors = {"high": "red", "medium": "orange", "low": "blue"}
        return colors.get(priority, "gray")

    async def _send_notification_with_retry(self, user_email: str, conversation_id: str, notification: Dict) -> bool:
        """
        Send notification with comprehensive retry logic and error handling.

        Args:
            user_email: User's email address
            conversation_id: Conversation identifier
            notification: Formatted notification data

        Returns:
            bool: True if notification was sent successfully

        Raises:
            ReviewError: If all retry attempts fail
        """
        max_retries = 3
        retry_delay = 1  # seconds
        last_error = None

        for attempt in range(max_retries):
            try:
                # Validate connection manager
                if not connection_manager:
                    raise ReviewError(
                        ReviewErrorType.WEBSOCKET_ERROR, "WebSocket connection manager is not available", context={"attempt": attempt + 1, "max_retries": max_retries}
                    )

                success = await connection_manager.send_notification(user_email, conversation_id, notification)
                if success:
                    logger.debug(f"Notification sent successfully on attempt {attempt + 1}")
                    return True

                # Log failed attempt
                logger.debug(f"Notification attempt {attempt + 1} returned False")
                last_error = Exception(f"Connection manager returned False on attempt {attempt + 1}")

                if attempt < max_retries - 1:
                    logger.debug(f"Notification attempt {attempt + 1} failed, retrying in {retry_delay}s")
                    await asyncio.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff

            except Exception as e:
                last_error = e
                logger.warning(
                    f"Notification attempt {attempt + 1} failed with error: {str(e)}",
                    extra={"attempt": attempt + 1, "max_retries": max_retries, "user_email": user_email, "conversation_id": conversation_id, "error_type": type(e).__name__},
                )

                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff

        # All attempts failed
        raise ReviewError(
            ReviewErrorType.WEBSOCKET_ERROR,
            f"Failed to send notification after {max_retries} attempts",
            original_error=last_error,
            context={
                "user_email": user_email,
                "conversation_id": conversation_id,
                "max_retries": max_retries,
                "notification_id": notification.get("metadata", {}).get("notification_id", "unknown"),
            },
        )

    def _log_notification_attempt(self, success: bool, user_email: str, conversation_id: str, notification_data: Dict) -> None:
        """
        Log notification attempt with comprehensive context.

        Args:
            success: Whether notification was sent successfully
            user_email: User's email address
            conversation_id: Conversation identifier
            notification_data: Formatted notification data
        """
        if success:
            logger.info(
                f"Quality issue notification sent successfully - "
                f"User: {user_email}, Conversation: {conversation_id}, "
                f"Priority: {notification_data['priority']}, "
                f"Issues: {len(notification_data['formatted_issues'])}, "
                f"Severities: {notification_data['severity_breakdown']}"
            )
        else:
            logger.warning(
                f"Failed to send quality issue notification after retries - "
                f"User: {user_email}, Conversation: {conversation_id}, "
                f"Priority: {notification_data['priority']}, "
                f"Issues: {len(notification_data['formatted_issues'])}"
            )

        # Log detailed breakdown for debugging
        logger.debug(f"Notification details - Categories: {notification_data['issue_categories']}, Summary: {notification_data['summary']}")


# Service Module Configuration and Factory Functions
class ResponseReviewServiceConfig:
    """Configuration class for Response Review Service."""

    def __init__(
        self,
        enabled: bool = True,
        model: str = "llama-3.3-70b-optimized",
        max_tokens: int = 1000,
        temperature: float = 0.1,
        review_timeout: int = 30,
        max_retries: int = 3,
        retry_delay: float = 1.0,
    ):
        """
        Initialize service configuration.

        Args:
            enabled: Whether the review service is enabled
            model: LLM model to use for reviews
            max_tokens: Maximum tokens for LLM responses
            temperature: LLM temperature for consistency
            review_timeout: Timeout for review operations (seconds)
            max_retries: Maximum retry attempts for notifications
            retry_delay: Initial delay between retries (seconds)
        """
        self.enabled = enabled
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.review_timeout = review_timeout
        self.max_retries = max_retries
        self.retry_delay = retry_delay


# Global service configuration
_service_config = ResponseReviewServiceConfig()
_service_instance = None


def configure_response_review_service(config: ResponseReviewServiceConfig) -> None:
    """
    Configure the global response review service.

    Args:
        config: Service configuration object
    """
    global _service_config, _service_instance
    _service_config = config
    # Reset instance to pick up new configuration
    _service_instance = None
    logger.info(f"Response review service configured - Enabled: {config.enabled}")


def get_response_review_service(bearer_token: str = "") -> ResponseReviewService:
    """
    Get or create the global response review service instance.

    Args:
        bearer_token: Authorization token for LLM service

    Returns:
        ResponseReviewService: Global service instance
    """
    global _service_instance, _service_config

    if not _service_config.enabled:
        logger.warning("Response review service is disabled")
        return None

    if _service_instance is None:
        logger.info("Creating new response review service instance")
        _service_instance = ResponseReviewService(bearer_token=bearer_token)

        # Apply configuration
        _service_instance.llm_client.model = _service_config.model
        _service_instance.llm_client.max_token = _service_config.max_tokens
        _service_instance.llm_client.temperature = _service_config.temperature

    return _service_instance


def is_response_review_enabled() -> bool:
    """
    Check if response review service is enabled.

    Returns:
        bool: True if service is enabled
    """
    return _service_config.enabled


async def health_check() -> Dict[str, Any]:
    """
    Perform health check on the response review service.

    Returns:
        Dict containing health status information
    """
    health_status = {
        "service": "response_review_service",
        "status": "healthy",
        "enabled": _service_config.enabled,
        "configuration": {
            "model": _service_config.model,
            "max_tokens": _service_config.max_tokens,
            "temperature": _service_config.temperature,
            "timeout": _service_config.review_timeout,
        },
        "timestamp": datetime.now().isoformat(),
        "version": "1.0.0",
    }

    if not _service_config.enabled:
        health_status["status"] = "disabled"
        return health_status

    try:
        # Test service availability
        service = get_response_review_service()
        if service is None:
            health_status["status"] = "unavailable"
            health_status["error"] = "Service instance not available"
        else:
            # Test LLM client
            if hasattr(service.llm_client, "model"):
                health_status["llm_model"] = service.llm_client.model
            health_status["instance_id"] = id(service)

    except Exception as e:
        health_status["status"] = "unhealthy"
        health_status["error"] = str(e)
        logger.error(f"Health check failed for response review service: {e}")

    return health_status


async def review_response_async(response: FinalResponse, original_query: str, user_email: str, conversation_id: str, bearer_token: str = "") -> bool:
    """
    Convenience function to review a response asynchronously.

    Args:
        response: The FinalResponse object to review
        original_query: Original user query
        user_email: User's email address
        conversation_id: Conversation identifier
        bearer_token: Authorization token

    Returns:
        bool: True if review was initiated successfully
    """
    if not is_response_review_enabled():
        logger.debug("Response review service is disabled, skipping review")
        return False

    try:
        service = get_response_review_service(bearer_token)
        if service is None:
            logger.warning("Response review service not available")
            return False

        # Start review as background task
        await service.review_response(response, original_query, user_email, conversation_id, bearer_token)
        return True

    except Exception as e:
        logger.error(f"Failed to initiate response review: {e}")
        return False


def get_service_info() -> Dict[str, Any]:
    """
    Get information about the response review service.

    Returns:
        Dict containing service information
    """
    return {
        "name": "Response Review Service",
        "version": "1.0.0",
        "description": "LLM-based response quality analysis with WebSocket notifications",
        "enabled": _service_config.enabled,
        "configuration": {
            "model": _service_config.model,
            "max_tokens": _service_config.max_tokens,
            "temperature": _service_config.temperature,
            "review_timeout": _service_config.review_timeout,
            "max_retries": _service_config.max_retries,
        },
        "features": [
            "Quality issue detection",
            "WebSocket notifications",
            "Multi-strategy JSON parsing",
            "Priority-based alerts",
            "Retry logic with exponential backoff",
            "Comprehensive error handling",
            "Circuit breaker patterns",
            "Error tracking and monitoring",
        ],
        "supported_issue_types": ["factual_inconsistency", "logical_error", "missing_information", "query_misinterpretation", "unclear_explanation"],
    }


def get_error_tracker_summary(conversation_id: str = None) -> Dict:
    """
    Get error tracking summary for monitoring and debugging.

    Args:
        conversation_id: Optional conversation ID to get specific summary

    Returns:
        Dict containing error tracking information
    """
    if conversation_id:
        return _error_tracker.get_error_summary(conversation_id)
    else:
        # Return global summary
        return {
            "tracked_conversations": len(_error_tracker.error_counts),
            "circuit_breaker_threshold": _error_tracker.circuit_breaker_threshold,
            "circuit_breaker_window": _error_tracker.circuit_breaker_window,
            "total_conversations_with_errors": len([conv_id for conv_id, errors in _error_tracker.error_counts.items() if sum(errors.values()) > 0]),
            "conversations_with_circuit_breaker_active": len([conv_id for conv_id in _error_tracker.error_counts.keys() if _error_tracker.should_skip_review(conv_id)]),
        }


def reset_error_tracker(conversation_id: str = None) -> None:
    """
    Reset error tracker for a specific conversation or globally.

    Args:
        conversation_id: Optional conversation ID to reset specific tracking
    """
    if conversation_id:
        if conversation_id in _error_tracker.error_counts:
            del _error_tracker.error_counts[conversation_id]
        if conversation_id in _error_tracker.last_errors:
            del _error_tracker.last_errors[conversation_id]
        logger.info(f"Reset error tracking for conversation {conversation_id}")
    else:
        _error_tracker.error_counts.clear()
        _error_tracker.last_errors.clear()
        logger.info("Reset global error tracking")


async def shutdown_service() -> None:
    """
    Gracefully shutdown the response review service.
    """
    global _service_instance

    if _service_instance is not None:
        logger.info("Shutting down response review service")
        # Perform any cleanup if needed
        _service_instance = None
        logger.info("Response review service shutdown complete")


# Global service instance (backward compatibility)
# This will be deprecated in favor of get_response_review_service()
response_reviewer = None


def _get_legacy_service() -> ResponseReviewService:
    """Get service instance for backward compatibility."""
    global response_reviewer
    if response_reviewer is None:
        response_reviewer = get_response_review_service()
    return response_reviewer


# Module metadata
__version__ = "1.0.0"
__author__ = "GitHub Copilot"
__description__ = "Response Review Service with WebSocket Notifications"

# Export main interfaces
__all__ = [
    "ResponseReviewService",
    "ResponseReviewServiceConfig",
    "ReviewError",
    "ReviewErrorType",
    "ErrorTracker",
    "configure_response_review_service",
    "get_response_review_service",
    "is_response_review_enabled",
    "health_check",
    "review_response_async",
    "get_service_info",
    "get_error_tracker_summary",
    "reset_error_tracker",
    "shutdown_service",
    "response_reviewer",  # Legacy support
]
