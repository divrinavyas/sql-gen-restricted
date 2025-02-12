from unittest.mock import AsyncMock, patch
import pytest
from aiohttp import ClientError
from run import app
from fastapi.testclient import TestClient
from app.models.query import QueryPayload
from app.services.query_service import timed_request
from app.utils.logger import get_logger
from app.services.sdvs_service import SDVS


@pytest.mark.asyncio
async def test_execute_query_logic_no_sql_queries():
    # Mock data
    payload = QueryPayload(
        query="what is COGS?",
        chat_title="1122",
        conversation_id="123",
        message_id=""
    )
    auth_token = "access token"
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
                "X-User-Email": user_email
            }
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
    payload = QueryPayload(
        query="what is the growth of NR in Europe sector in Dec YTD 2024",
        chat_title="1122",
        conversation_id="123",
        message_id=""
    )
    auth_token = "access token"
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
                "X-User-Email": user_email
            }
            )
        result = response.json()

    # Assertions
    assert "backend_response" in result
    assert len(result["sql_outputs"]) > 0
    assert "response" in result["summary_response"], "summary_response is missing the 'response' key."
    assert result["summary_response"]["response"]

@pytest.mark.asyncio
async def test_sdvs():
    auth_token = "access token"
    user_email = "ingestion-autherized-user-emai"
    
    sdvs=SDVS()
    logger = get_logger()
    await sdvs.post_terms( [
            {
            "term": "pytest",
            "description": "",
            "businessType": [
                "MU"
            ],
            "synonyms": [
            ],
            "isReviewed": True,
            "isPepProvided": True,
            "hidden": True
            },
            {
            "term": "pytest1",
            "description": "",
            "businessType": [
                "MU"
            ],
            "synonyms": [
            ],
            "isReviewed": True,
            "isPepProvided": True,
            "hidden": True
            },
         {  "term": "pytest2",
            "description": "",
            "businessType": [
                "Country"
            ],
            "synonyms": [
            ],
            "isReviewed": True,
            "isPepProvided": True,
            "hidden": True}

        ]
       , logger,user_email)
    
    # Define a mock function to replace fetch_sql_data
    async def mock_fetch_sql_data(*args, **kwargs):
        return [
            [1, "table1", "CNTRY_NAME", "COLUMN_TYPE","pytest1"],
            [1, "table1", "CNTRY_NAME", "COLUMN_TYPE","Pytest2"],
            [2, "table2", "UNIT_TYPE", "COLUMN_TYPE","pytest3"]
        ]

    # Patch the fetch_sql_data method with the mock function
    with patch.object(SDVS, 'fetch_sql_data_domain', new=mock_fetch_sql_data):
        # Use FastAPI TestClient
        client = TestClient(app)
        response = client.get(
            "/api/v2/sdvs",
            
            headers={
                "X-Authorization-Token": auth_token,  # Fixed the header key
                "X-User-Email": user_email
            }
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
            
            }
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
                "X-User-Email": user_email
            }
            )
        result = response
        # Assertions
        print("result: ", result)
        assert result.status_code == 500
