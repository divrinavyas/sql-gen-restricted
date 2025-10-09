from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.models.query import QueryPayload
from app.services.sdvs_service_v2 import SDVSV2
from app.utils.logger import get_logger
from run import app

auth_token = "mock_test"


@pytest.mark.asyncio
async def test_execute_query_logic_no_sql_queries():
    # Mock data
    payload = QueryPayload(query="what is COGS?", chat_title="1122", conversation_id="123", message_id="")
    user_email = "cgf-backend-autherized-user-email"

    # Mock the execute_query_logic function
    mock_execute_query_logic = AsyncMock()
    with patch("app.services.query_service.execute_query_logic", mock_execute_query_logic):
        # Use FastAPI TestClient
        client = TestClient(app)
        # Make a POST request to the endpoint
        response = client.post(
            "/api/v2/execute_query",
            json=payload.__dict__,
            headers={
                "X-Authorization-Token": auth_token,  # Fixed the header key
                "X-User-Email": user_email,
            },
        )
        result = response.json()
    print(result)
    # Assertions
    assert "backend_response" in result
    assert "status" in result["backend_response"]
    assert "data" in result["backend_response"]
    assert "intent" in result["backend_response"]["data"]
    assert "glossary" in result["backend_response"]["data"]


@pytest.mark.asyncio
async def test_execute_query_logic_all_apis_called():
    # Mock data
    payload = QueryPayload(query="what is the growth of NR in Europe sector in Dec YTD 2024", chat_title="1122", conversation_id="123", message_id="")
    user_email = "cgf-backend-autherized-user-email"

    # Mock the execute_query_logic function
    mock_execute_query_logic = AsyncMock()
    with patch("app.services.query_service.execute_query_logic", mock_execute_query_logic):
        # Use FastAPI TestClient
        client = TestClient(app)
        # Make a POST request to the endpoint
        response = client.post(
            "/api/v2/execute_query",
            json=payload.__dict__,
            headers={
                "X-Authorization-Token": auth_token,  # Fixed the header key
                "X-User-Email": user_email,
            },
        )
        result = response.json()

    # Assertions
    assert "backend_response" in result
    assert len(result["sql_outputs"]) > 0  # With JSON format, summary_response should be a dict with 'answer' key
    assert "answer" in result["summary_response"], "summary_response is missing the 'answer' key."
    assert result["summary_response"]["answer"]


@pytest.mark.asyncio
async def test_sdvs():
    user_email = "ingestion-autherized-user-emai"
    sdvs = SDVSV2()
    logger = get_logger()
    await sdvs.post_terms(
        [
            {"term": "pytest", "description": "", "businessType": ["MU"], "synonyms": [], "isReviewed": True, "isPepProvided": True, "hidden": True},
            {"term": "pytest1", "description": "", "businessType": ["MU"], "synonyms": [], "isReviewed": True, "isPepProvided": True, "hidden": True},
            {"term": "pytest2", "description": "", "businessType": ["Country"], "synonyms": [], "isReviewed": True, "isPepProvided": True, "hidden": True},
        ],
        logger,
        user_email,
    )

    # Define a mock function to replace fetch_sql_data
    async def mock_fetch_sql_data(*args, **kwargs):
        return [[1, "table1", "CNTRY_NAME", "COLUMN_TYPE", "pytest1"], [1, "table1", "CNTRY_NAME", "COLUMN_TYPE", "Pytest2"], [2, "table2", "UNIT_TYPE", "COLUMN_TYPE", "pytest3"]]

    # Patch the fetch_sql_data method with the mock function
    with patch.object(SDVSV2, "fetch_sql_data_domain", new=mock_fetch_sql_data):
        # Use FastAPI TestClient
        client = TestClient(app)
        response = client.get(
            "/api/v2/sdvs",
            headers={
                "X-Authorization-Token": auth_token,  # Fixed the header key
                "X-User-Email": user_email,
            },
        )
        result = response
        # Assertions
        print("result: ", result)
        assert result.status_code == 200
        # Use FastAPI TestClient
        client = TestClient(app)
        response = client.get(
            "/api/v2/sdvs",
            headers={
                "X-Authorization-Token": auth_token,  # Fixed the header key
            },
        )
        result = response
        # Assertions
        print("result: ", result)
        assert result.status_code == 401
        user_email = "xyz@pepsico.com"
        client = TestClient(app)
        response = client.get(
            "/api/v2/sdvs",
            headers={
                "X-Authorization-Token": auth_token,  # Fixed the header key
                "X-User-Email": user_email,
            },
        )
        result = response
        # Assertions
        print("result: ", result)
        assert result.status_code == 500


@pytest.mark.asyncio
async def test_execute_query_with_background_task_integration():
    """Test that execute_query endpoint works with background task integration."""
    with (
        patch("app.controller.query_controller.QueryExecutionPipeline.execute") as mock_pipeline_execute,
        patch("app.services.response_review_service.get_response_review_service") as mock_get_review_service,
    ):
        client = TestClient(app)

        # Setup mocks
        from app.models.query import BackendData, BackendResponse, QueryExecutionPipelineResponse, SummaryResponse

        # Create a proper mock response object
        mock_backend_data = BackendData(
            message_id="test-msg-456",
            question="Show me total sales for Q1 2024",
            framed_question="Show me total sales for Q1 2024",
            intent="data_query",
            glossary=[],
            dashboard_preamble="Test dashboard preamble",
            answer="Test backend answer",
            exec_time={},
        )
        mock_backend_response = BackendResponse(status="success", data=mock_backend_data)
        mock_summary_response = SummaryResponse(answer="Test summary response")

        mock_pipeline_response = QueryExecutionPipelineResponse(backend_response=mock_backend_response, sql_outputs=[], summary_response=mock_summary_response, time_taken={})
        mock_pipeline_execute.return_value = mock_pipeline_response

        # Mock review service instance
        mock_review_instance = AsyncMock()
        mock_get_review_service.return_value = mock_review_instance

        # Test payload
        query_payload = {"query": "Show me total sales for Q1 2024", "chat_title": "Test Chat", "conversation_id": "test-conv-123", "message_id": "test-msg-456"}

        headers = {"X-Authorization-Token": "test-token", "X-User-Email": "test@example.com"}

        # Execute request
        response = client.post("/api/v2/execute_query", json=query_payload, headers=headers)

        # Verify response
        assert response.status_code == 200
        data = response.json()
        assert "backend_response" in data
        assert "summary_response" in data

        # Verify main query flow still works
        mock_pipeline_execute.assert_called_once()

        # Verify background task registration doesn't break main flow
        # The background task should be registered but not affect the main response
        assert data["backend_response"]["status"] == "success"
        assert data["summary_response"]["answer"] == "Test summary response"


@pytest.mark.asyncio
async def test_execute_query_background_task_with_feature_flag_disabled():
    """Test execute_query with background task when feature flag is disabled."""
    with (
        patch("app.controller.query_controller.QueryExecutionPipeline.execute") as mock_pipeline_execute,
        patch("app.services.response_review_service.is_response_review_enabled") as mock_feature_flag,
    ):
        client = TestClient(app)

        # Setup mocks - feature flag disabled
        from app.models.query import BackendData, BackendResponse, QueryExecutionPipelineResponse, SummaryResponse

        mock_feature_flag.return_value = False

        # Create a proper mock response object
        mock_backend_data = BackendData(
            message_id="test-msg-456",
            question="Show me total sales for Q1 2024",
            framed_question="Show me total sales for Q1 2024",
            intent="data_query",
            glossary=[],
            dashboard_preamble="Test dashboard preamble",
            answer="Test backend answer",
            exec_time={},
        )
        mock_backend_response = BackendResponse(status="success", data=mock_backend_data)
        mock_summary_response = SummaryResponse(answer="Test summary response")

        mock_pipeline_response = QueryExecutionPipelineResponse(backend_response=mock_backend_response, sql_outputs=[], summary_response=mock_summary_response, time_taken={})
        mock_pipeline_execute.return_value = mock_pipeline_response

        # Test payload
        query_payload = {"query": "Show me total sales for Q1 2024", "chat_title": "Test Chat", "conversation_id": "test-conv-123", "message_id": "test-msg-456"}

        headers = {"X-Authorization-Token": "test-token", "X-User-Email": "test@example.com"}

        # Execute request
        response = client.post("/api/v2/execute_query", json=query_payload, headers=headers)

        # Verify response
        assert response.status_code == 200
        data = response.json()
        assert "backend_response" in data
        assert "summary_response" in data

        # Verify main query flow works even when background task is disabled
        mock_pipeline_execute.assert_called_once()
        assert data["backend_response"]["status"] == "success"
        assert data["summary_response"]["answer"] == "Test summary response"


@pytest.mark.asyncio
async def test_execute_query_background_task_error_handling():
    """Test that background task errors don't affect main query response."""
    with (
        patch("app.controller.query_controller.QueryExecutionPipeline.execute") as mock_pipeline_execute,
        patch("app.services.response_review_service.is_response_review_enabled") as mock_feature_flag,
        patch("app.services.response_review_service.get_response_review_service") as mock_get_review_service,
    ):
        client = TestClient(app)

        # Setup mocks
        from app.models.query import BackendData, BackendResponse, QueryExecutionPipelineResponse, SummaryResponse

        mock_feature_flag.return_value = True

        # Create a proper mock response object
        mock_backend_data = BackendData(
            message_id="test-msg-456",
            question="Show me total sales for Q1 2024",
            framed_question="Show me total sales for Q1 2024",
            intent="data_query",
            glossary=[],
            dashboard_preamble="Test dashboard preamble",
            answer="Test backend answer",
            exec_time={},
        )
        mock_backend_response = BackendResponse(status="success", data=mock_backend_data)
        mock_summary_response = SummaryResponse(answer="Test summary response")

        mock_pipeline_response = QueryExecutionPipelineResponse(backend_response=mock_backend_response, sql_outputs=[], summary_response=mock_summary_response, time_taken={})
        mock_pipeline_execute.return_value = mock_pipeline_response

        # Mock review service to raise exception
        mock_get_review_service.side_effect = Exception("Review service error")

        # Test payload
        query_payload = {"query": "Show me total sales for Q1 2024", "chat_title": "Test Chat", "conversation_id": "test-conv-123", "message_id": "test-msg-456"}

        headers = {"X-Authorization-Token": "test-token", "X-User-Email": "test@example.com"}

        # Execute request
        response = client.post("/api/v2/execute_query", json=query_payload, headers=headers)

        # Verify main response is still successful despite background task error
        assert response.status_code == 200
        data = response.json()
        assert "backend_response" in data
        assert "summary_response" in data
        assert data["backend_response"]["status"] == "success"
        assert data["summary_response"]["answer"] == "Test summary response"
