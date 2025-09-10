"""
Unit tests for ResponseReviewService.

This module tests the ResponseReviewService class functionality including:
- Response review logic and LLM integration
- Prompt generation for quality assessment
- JSON parsing and result handling
- WebSocket notification sending
- Error handling and recovery
"""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.models.query import BackendData, BackendResponse, FinalResponse, SummaryResponse
from app.services.response_review_service import (
    ErrorTracker,
    ResponseReviewService,
    ReviewError,
    ReviewErrorType,
)


class TestResponseReviewService:
    """Test suite for ResponseReviewService class."""

    def setup_method(self):
        """Set up test fixtures before each test method."""
        self.service = ResponseReviewService(bearer_token="test-token")
        self.original_query = "Test query"
        self.user_email = "test@example.com"
        self.conversation_id = "test_conversation_123"
        self.bearer_token = "test-bearer-token"

    @pytest.fixture
    def mock_llm_client(self):
        """Mock LLM client for testing."""
        return MagicMock()

    @pytest.fixture
    def sample_final_response(self):
        """Sample response for testing."""
        return FinalResponse(
            backend_response=BackendResponse(
                status="success",
                data=BackendData(
                    message_id="test-msg-123",
                    question="What was the sales growth?",
                    framed_question="What was the sales growth?",
                    intent="test",
                    scenario="test_scenario",
                    answer="Sales grew by 15%",
                    sql_query={"query": "SELECT growth FROM sales", "results": [{"growth": 15}]},
                    exec_time={"total": 2.5},
                ),
            ),
            summary_response=SummaryResponse(
                answer="Sales grew by 15%",
                framed_query="What was the sales growth?",
                critical_analysis="Growth is positive",
            ),
            time_taken={"total_time": 2.5},
        )

    @pytest.fixture
    def sample_review_result_with_issues(self):
        """Sample review result with issues."""
        return {
            "has_issues": True,
            "issues": [
                {
                    "issue_type": "factual_inconsistency",
                    "description": "The summary states 15% growth but the data shows 10%",
                    "severity": "high",
                    "evidence": "Summary: 15%, Data: 10%",
                    "impact": "Could lead to incorrect business decisions",
                }
            ],
            "suggestion": "Please verify the growth calculation or ask for more detailed data",
            "confidence": "high",
        }

    @pytest.fixture
    def sample_review_result_no_issues(self):
        """Sample review result with no issues."""
        return {"has_issues": False, "confidence": "high"}

    @pytest.mark.asyncio
    async def test_review_response_success_with_issues(self, mock_llm_client, sample_final_response, sample_review_result_with_issues):
        """Test successful review response that finds issues."""
        # Arrange
        with patch("app.services.response_review_service.PepXLlama") as mock_pepx_llama, patch.object(self.service, "_send_notification") as mock_send_notification:
            mock_pepx_llama.return_value = mock_llm_client
            mock_llm_client.invoke = AsyncMock(return_value={"response": json.dumps(sample_review_result_with_issues)})
            mock_send_notification.return_value = None

            # Mock the entire parsing pipeline to return a valid result
            with patch.object(self.service, "_parse_review_result") as mock_parse, patch.object(self.service, "_extract_llm_content") as mock_extract:
                mock_extract.return_value = json.dumps(sample_review_result_with_issues)
                mock_parse.return_value = sample_review_result_with_issues

                # Act
                await self.service.review_response(
                    response=sample_final_response,
                    original_query=self.original_query,
                    user_email=self.user_email,
                    conversation_id=self.conversation_id,
                    bearer_token=self.bearer_token,
                )

                # Assert
                mock_llm_client.invoke.assert_called_once()
                mock_send_notification.assert_called_once()

    @pytest.mark.asyncio
    async def test_review_response_success_no_issues(self, mock_llm_client, sample_final_response, sample_review_result_no_issues):
        """Test successful review response that finds no issues."""
        # Arrange
        with patch("app.services.response_review_service.PepXLlama") as mock_pepx_llama, patch.object(self.service, "_send_notification") as mock_send_notification:
            mock_pepx_llama.return_value = mock_llm_client
            mock_llm_client.invoke = AsyncMock(return_value={"response": json.dumps(sample_review_result_no_issues)})

            # Act
            await self.service.review_response(
                response=sample_final_response, original_query=self.original_query, user_email=self.user_email, conversation_id=self.conversation_id, bearer_token=self.bearer_token
            )

            # Assert
            mock_llm_client.invoke.assert_called_once()
            mock_send_notification.assert_not_called()  # No issues, so no notification

    @pytest.mark.asyncio
    async def test_review_response_llm_timeout(self, mock_llm_client, sample_final_response):
        """Test review response with LLM timeout error."""
        # Arrange
        with patch("app.services.response_review_service.PepXLlama") as mock_pepx_llama:
            mock_pepx_llama.return_value = mock_llm_client
            mock_llm_client.invoke = AsyncMock(side_effect=asyncio.TimeoutError())

            # Act & Assert - Should not raise exception (background task)
            await self.service.review_response(
                response=sample_final_response, original_query=self.original_query, user_email=self.user_email, conversation_id=self.conversation_id, bearer_token=self.bearer_token
            )

            mock_llm_client.invoke.assert_called_once()

    @pytest.mark.asyncio
    async def test_review_response_llm_connection_error(self, mock_llm_client, sample_final_response):
        """Test review response with LLM connection error."""
        # Arrange
        with patch("app.services.response_review_service.PepXLlama") as mock_pepx_llama:
            mock_pepx_llama.return_value = mock_llm_client
            mock_llm_client.invoke = AsyncMock(side_effect=Exception("Connection failed"))

            # Act & Assert - Should not raise exception (background task)
            await self.service.review_response(
                response=sample_final_response, original_query=self.original_query, user_email=self.user_email, conversation_id=self.conversation_id, bearer_token=self.bearer_token
            )

            mock_llm_client.invoke.assert_called_once()

    def test_extract_response_data_complete_response(self, sample_final_response):
        """Test extracting response data from complete response."""
        # Act
        result = self.service._extract_response_data(sample_final_response, self.original_query)

        # Assert
        assert result is not None
        assert result["original_query"] == self.original_query
        assert "summary" in result
        assert "backend" in result
        assert result["summary"]["answer"] == "Sales grew by 15%"
        assert result["backend"]["answer"] == "Sales grew by 15%"
        assert result["backend"]["answer"] == "Sales grew by 15%"

    def test_extract_response_data_minimal_response(self):
        """Test extracting response data from minimal response."""
        # Arrange
        minimal_response = FinalResponse(
            backend_response=BackendResponse(
                status="success",
                data=BackendData(
                    message_id="test-msg",
                    question="Test question",
                    framed_question="Test question",
                    intent="test",
                    answer="Test answer",
                ),
            ),
            summary_response=SummaryResponse(
                status="success",
                summary="Test summary",
                final_answer="Test answer",
            ),
            time_taken={},
        )

        # Act
        result = self.service._extract_response_data(minimal_response, "Test query")

        # Assert
        assert result is not None
        assert result["original_query"] == "Test query"
        assert "summary" in result
        assert "backend" in result

    def test_create_review_prompt(self):
        """Test creating review prompt from response data."""
        # Arrange
        response_data = {"summary": {"answer": "Sample response data for testing"}, "backend": {"answer": "Backend answer"}, "original_query": "Test query"}

        # Act
        result = self.service._create_review_prompt(response_data)

        # Assert
        assert result is not None
        assert isinstance(result, str)
        assert "response quality reviewer" in result.lower()
        assert "test query" in result.lower()
        assert "sample response data for testing" in result.lower()

    def test_parse_review_result_valid_json_with_issues(self, sample_review_result_with_issues):
        """Test parsing valid JSON review result with issues."""
        # Arrange
        json_string = json.dumps(sample_review_result_with_issues)

        # Act
        result = self.service._parse_review_result(json_string)

        # Assert
        assert result is not None
        assert result["has_issues"] is True
        assert len(result["issues"]) == 1
        assert result["issues"][0]["issue_type"] == "factual_inconsistency"

    def test_parse_review_result_valid_json_no_issues(self, sample_review_result_no_issues):
        """Test parsing valid JSON review result with no issues."""
        # Arrange
        json_string = json.dumps(sample_review_result_no_issues)

        # Act
        result = self.service._parse_review_result(json_string)

        # Assert
        assert result is not None
        assert result["has_issues"] is False

    def test_parse_review_result_malformed_json(self):
        """Test parsing malformed JSON with fallback strategies."""
        # Arrange
        malformed_json = """
        {
            "has_issues": true,
            "issues": [
                {
                    "issue_type": "factual_inconsistency",
                    "description": "Test issue"
                }
            ]
        """  # Missing closing brace

        # Act - The parsing succeeds with fallback strategy but validation filters it out
        result = self.service._parse_review_result(malformed_json)

        # Assert - Should return None due to validation failure (missing issues in parsed result)
        assert result is None

    def test_parse_review_result_with_markdown(self):
        """Test parsing JSON wrapped in markdown."""
        # Arrange
        markdown_json = """```json
        {"has_issues": false, "confidence": "high"}
        ```"""

        # Act
        result = self.service._parse_review_result(markdown_json)

        # Assert
        assert result is not None
        assert result["has_issues"] is False

    def test_parse_strategy_standard_json(self):
        """Test standard JSON parsing strategy."""
        # Arrange
        valid_json = '{"has_issues": true, "confidence": "high"}'

        # Act
        result = self.service._parse_strategy_standard(valid_json)

        # Assert
        assert result is not None
        assert result["has_issues"] is True

    def test_parse_strategy_repair_quotes(self):
        """Test quote repair parsing strategy."""
        # Arrange
        broken_quotes = '{"has_issues": true, "description": "This has \\"quotes\\" inside"}'

        # Act
        result = self.service._parse_strategy_repair_quotes(broken_quotes)

        # Assert
        assert result is not None
        assert result["has_issues"] is True
        assert "description" in result
        # The test should handle both cases gracefully
        if result:
            assert isinstance(result, dict)

    @pytest.mark.asyncio
    async def test_send_notification_success(self):
        """Test successful notification sending."""
        # Arrange
        issues = {"has_issues": True, "issues": [{"issue_type": "test", "description": "Test issue"}], "confidence": "high"}

        with patch("app.services.response_review_service.connection_manager") as mock_connection_manager:
            mock_connection_manager.send_notification = AsyncMock(return_value=True)

            # Act
            result = await self.service._send_notification(self.user_email, self.conversation_id, issues)

            # Assert
            assert result is True
            mock_connection_manager.send_notification.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_notification_websocket_failure(self):
        """Test notification sending with WebSocket failure."""
        # Arrange
        issues = {"has_issues": True, "issues": [{"issue_type": "test", "description": "Test issue"}], "confidence": "high"}

        with patch("app.services.response_review_service.connection_manager") as mock_connection_manager:
            mock_connection_manager.send_notification_to_user = AsyncMock(side_effect=Exception("WebSocket error"))

            # Act & Assert
            with pytest.raises(ReviewError) as excinfo:
                await self.service._send_notification(self.user_email, self.conversation_id, issues)

            assert excinfo.value.error_type == ReviewErrorType.WEBSOCKET_ERROR

    def test_format_notification_high_priority(self):
        """Test notification formatting for high priority issues."""
        # Arrange
        issues = {
            "has_issues": True,
            "issues": [
                {
                    "issue_type": "factual_inconsistency",
                    "description": "Critical data mismatch",
                    "severity": "high",
                    "evidence": "Data shows 10%, summary says 20%",
                    "impact": "Could lead to wrong decisions",
                }
            ],
            "suggestion": "Verify the data sources",
            "confidence": "high",
        }

        # Act
        result = self.service._format_notification_data(issues, self.conversation_id)

        # Assert
        assert result is not None
        assert result["priority"] == "high"
        assert "Critical data mismatch" in str(result)

    def test_format_notification_medium_priority(self):
        """Test notification formatting for medium priority issues."""
        # Arrange
        issues = {
            "has_issues": True,
            "issues": [
                {
                    "issue_type": "unclear_explanation",
                    "description": "Response could be clearer",
                    "severity": "medium",
                    "evidence": "Technical jargon used",
                    "impact": "May confuse users",
                }
            ],
            "suggestion": "Ask for simpler explanation",
            "confidence": "medium",
        }

        # Act
        result = self.service._format_notification_data(issues, self.conversation_id)

        # Assert
        assert result is not None
        assert result["priority"] == "medium"
        assert "Response could be clearer" in str(result)


class TestReviewError:
    """Test suite for ReviewError class."""

    def test_review_error_complete_creation(self):
        """Test creating ReviewError with all parameters."""
        # Arrange
        original_error = ValueError("Original error")
        context = {"conversation_id": "test123", "user": "test@example.com"}

        # Act
        error = ReviewError(
            error_type=ReviewErrorType.LLM_TIMEOUT_ERROR,
            message="LLM request timed out",
            original_error=original_error,
            context=context,
        )

        # Assert
        assert error.error_type == ReviewErrorType.LLM_TIMEOUT_ERROR
        assert error.message == "LLM request timed out"
        assert error.original_error == original_error
        assert error.context == context

    def test_review_error_minimal_creation(self):
        """Test creating ReviewError with minimal parameters."""
        # Act
        error = ReviewError(error_type=ReviewErrorType.JSON_PARSING_ERROR, message="Parse failed")

        # Assert
        assert error.error_type == ReviewErrorType.JSON_PARSING_ERROR
        assert error.message == "Parse failed"
        assert error.original_error is None
        assert error.context == {}  # Should default to empty dict

    def test_review_error_string_representation(self):
        """Test string representation of ReviewError."""
        # Arrange
        error = ReviewError(error_type=ReviewErrorType.VALIDATION_ERROR, message="Validation failed")

        # Assert
        assert str(error) == "validation_error: Validation failed"


class TestErrorTracker:
    """Test suite for ErrorTracker class."""

    def setup_method(self):
        """Set up test fixtures before each test method."""
        self.error_tracker = ErrorTracker()
        self.conversation_id = "test_conversation_123"

    def test_error_tracker_initialization(self):
        """Test ErrorTracker initialization."""
        # Assert
        assert self.error_tracker.error_counts == {}
        assert self.error_tracker.last_errors == {}
        assert self.error_tracker.circuit_breaker_threshold == 5

    def test_record_error(self):
        """Test recording an error."""
        # Arrange
        error = ReviewError(error_type=ReviewErrorType.LLM_TIMEOUT_ERROR, message="LLM timeout")

        # Act
        self.error_tracker.record_error(self.conversation_id, error)

        # Assert
        assert self.conversation_id in self.error_tracker.error_counts
        assert self.error_tracker.error_counts[self.conversation_id]["llm_timeout_error"] == 1

    def test_record_multiple_errors(self):
        """Test recording multiple errors of same type."""
        # Arrange
        error1 = ReviewError(error_type=ReviewErrorType.LLM_TIMEOUT_ERROR, message="First timeout")
        error2 = ReviewError(error_type=ReviewErrorType.LLM_TIMEOUT_ERROR, message="Second timeout")

        # Act
        self.error_tracker.record_error(self.conversation_id, error1)
        self.error_tracker.record_error(self.conversation_id, error2)

        # Assert
        assert self.error_tracker.error_counts[self.conversation_id]["llm_timeout_error"] == 2

    def test_record_different_error_types(self):
        """Test recording different types of errors."""
        # Arrange
        error1 = ReviewError(error_type=ReviewErrorType.LLM_TIMEOUT_ERROR, message="Timeout error")
        error2 = ReviewError(error_type=ReviewErrorType.JSON_PARSING_ERROR, message="JSON error")

        # Act
        self.error_tracker.record_error(self.conversation_id, error1)
        self.error_tracker.record_error(self.conversation_id, error2)

        # Assert
        assert self.error_tracker.error_counts[self.conversation_id]["llm_timeout_error"] == 1
        assert self.error_tracker.error_counts[self.conversation_id]["json_parsing_error"] == 1

    def test_should_skip_review_no_errors(self):
        """Test circuit breaker with no errors."""
        # Act
        result = self.error_tracker.should_skip_review(self.conversation_id)

        # Assert
        assert result is False

    def test_should_skip_review_below_threshold(self):
        """Test circuit breaker below threshold."""
        # Arrange
        for i in range(3):
            error = ReviewError(error_type=ReviewErrorType.LLM_TIMEOUT_ERROR, message=f"Error {i}")
            self.error_tracker.record_error(self.conversation_id, error)

        # Act
        result = self.error_tracker.should_skip_review(self.conversation_id)

        # Assert
        assert result is False

    def test_should_skip_review_at_threshold(self):
        """Test circuit breaker at threshold."""
        # Arrange
        for i in range(5):
            error = ReviewError(error_type=ReviewErrorType.LLM_TIMEOUT_ERROR, message=f"Error {i}")
            self.error_tracker.record_error(self.conversation_id, error)

        # Act
        result = self.error_tracker.should_skip_review(self.conversation_id)

        # Assert
        assert result is True

    def test_get_error_summary_no_errors(self):
        """Test getting error summary for conversation with no errors."""
        # Act
        summary = self.error_tracker.get_error_summary("nonexistent_conversation")

        # Assert
        assert summary["total_errors"] == 0
        assert summary["error_types"] == {}
        assert summary["recent_errors"] == 0
        # The early return doesn't include circuit_breaker_active for non-existent conversations

    def test_get_error_summary_with_errors(self):
        """Test getting error summary for conversation with errors."""
        # Arrange
        error1 = ReviewError(error_type=ReviewErrorType.LLM_TIMEOUT_ERROR, message="Timeout")
        error2 = ReviewError(error_type=ReviewErrorType.JSON_PARSING_ERROR, message="JSON error")
        self.error_tracker.record_error(self.conversation_id, error1)
        self.error_tracker.record_error(self.conversation_id, error2)

        # Act
        summary = self.error_tracker.get_error_summary(self.conversation_id)

        # Assert
        assert summary["total_errors"] == 2
        assert summary["error_types"]["llm_timeout_error"] == 1
        assert summary["error_types"]["json_parsing_error"] == 1
        assert summary["recent_errors"] == 2
        assert summary["circuit_breaker_active"] is False


class TestServiceFactoryFunctions:
    """Test suite for service factory functions."""

    @patch("app.services.response_review_service._service_config")
    def test_is_response_review_enabled_with_settings(self, mock_service_config):
        """Test checking if response review is enabled with settings."""
        # Arrange
        mock_service_config.enabled = True

        # Import and test
        from app.services.response_review_service import is_response_review_enabled

        # Act
        result = is_response_review_enabled()

        # Assert
        assert result is True

    @patch("app.services.response_review_service._service_config")
    def test_get_response_review_service(self, mock_service_config):
        """Test creating response review service instance."""
        # Arrange
        mock_service_config.enabled = True

        # Import and test
        from app.services.response_review_service import get_response_review_service

        # Act
        service = get_response_review_service("test-token")

        # Assert
        assert service is not None
        assert isinstance(service, ResponseReviewService)

    @pytest.mark.asyncio
    async def test_review_response_async_function(self):
        """Test async review response function."""
        # Arrange
        from app.models.query import BackendData, BackendResponse, FinalResponse, SummaryResponse

        response = FinalResponse(
            backend_response=BackendResponse(
                status="success",
                data=BackendData(
                    message_id="test-msg",
                    question="Test question",
                    framed_question="Test question",
                    intent="test",
                    answer="Test answer",
                ),
            ),
            summary_response=SummaryResponse(
                status="success",
                summary="Test summary",
                final_answer="Test answer",
            ),
            time_taken={},
        )

        with patch("app.services.response_review_service.is_response_review_enabled") as mock_enabled:
            mock_enabled.return_value = False

            # Import and test
            from app.services.response_review_service import review_response_async

            # Act
            result = await review_response_async(response, "test query", "test@example.com", "conv123", "token")

            # Assert
            assert result is False  # Service disabled
