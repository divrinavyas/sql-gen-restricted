from unittest.mock import AsyncMock, patch
import pytest
from aiohttp import ClientError
from fastapi.testclient import TestClient
from app.models.query import QueryPayload
from app.services.query_service import timed_request
from run import app

@pytest.mark.asyncio
async def test_execute_query_logic_no_sql_queries():
    # Mock data
    payload = QueryPayload(
        query="what is COGS?",
        chat_title="1122",
        conversation_id="123",
        message_id=""
    )
    auth_token = "eyJraWQiOiJNWGNuTHA3eS1OdXVxMWZ4ZTkyVWJBMWY0VXc2UGY0WExMdkFBZkRaQVo4IiwiYWxnIjoiUlMyNTYifQ.eyJ2ZXIiOjEsImp0aSI6IkFULkdic1dyenZHNldiWGpneFJUSGxIX0w0eDNjUDVUVnh2UmRQMVBBZ1h4RTQiLCJpc3MiOiJodHRwczovL3NlY3VyZS5pdGUucGVwc2ljby5jb20vb2F1dGgyL2RlZmF1bHQiLCJhdWQiOiJhcGk6Ly9kZWZhdWx0IiwiaWF0IjoxNzM4MDY3NzQ3LCJleHAiOjE3MzgwNzEzNDcsImNpZCI6IjBvYTJiMDBieXM2S0d0ekZpMGg4IiwidWlkIjoiMDB1MXdtZ2Jqanh4M3RKcDMwaDgiLCJzY3AiOlsicHJvZmlsZSIsImVtYWlsIiwib3BlbmlkIl0sImF1dGhfdGltZSI6MTczODA2NDE1Nywic3ViIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20iLCJncGlkIjoiMDk0MTY1ODEiLCJHUElEIjoiMDk0MTY1ODEiLCJGaXJzdE5hbWUiOiJTb2hhaWwiLCJwZXBhcHBtaWViYWNocm9sZXMiOltdLCJkaXNwbGF5bmFtZSI6IlNvaGFpbCBNb2hhbW1lZCIsInBlcGFwcG1pZWJhY2h3YXJlaG91c2UiOltdLCJwZXBSZWdpc3RlcmVkIjoidHJ1ZSIsIkxhc3ROYW1lIjoiTW9oYW1tZWQiLCJsb2NhbGUiOiJlbl9VUyIsImVtYWlsIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20ifQ.riFivXKDkKYpQUSxZZQgbhmlN2Vor1lTWOBs6Ib_4G_TyYqw_wKsJpIAkGcdtAWhwPlxA6e0cZmJCSRgaEna8WFHlhR0Hhd2BD6dMt3lhKdEyP7OM5KSy18-94gT_o0WE6FO4t0IyqilLqPN-mVQ5JGc8xerM4YwZDW_BF9Zfau_wtp3B714Iosglx1KWTsXCO-2cJcdO2zkRIs-OKwd7BoBCqQd0WyS0QrjJyzzEIRd-PUgNrrqW1kZP9PWZNvjLSlKvVovhHLw0vM1dRdUoGJ0V8HM2RyYLLOum2Nbbc5EFTmRgB74fbiBtGucKW878mgMVrRpwskos7oLfgMzUA"
    user_email = "sohail.mohammed.contractor@pepsico.com"

    # Mock Backend API response without SQL queries
    backend_response = {
        "status": "success",
        "data": {
            "message_id": "",
            "question": "what is COGS?",
            "framed_question": "What is COGS?",
            "intent": "definition",
            "terms": [
                "COGS",
                "2025"
            ],
            "glossary": [
                {
                    "term": "COGS",
                    "synonyms": [],
                    "business_type": [
                        "metric"
                    ],
                    "definition": "Cost of Goods Sold refers to the direct costs of producing the goods sold by a company. This amount includes the cost of the materials and labor directly used to create the good. however, it excludes indirect expenses, such as selling or distribution costs "
                },
               {
                  "term": "2025",
                  "synonyms": [],
                  "business_type": [
                     "Year"
                  ],
                  "definition": "2025 refers to the fiscal or calendar year 2025 in Pepsico's business operations."
               }
            ],
            "answer": "Here are the definitions for the requested terms:",
            "dashboards": [],
            "total_dashboards": 0,
            "sql_query": []
        }
    }
    # Mock the execute_query_logic function
    mock_execute_query_logic = AsyncMock(return_value=backend_response)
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
    assert result["backend_response"]["status"] == backend_response["status"]
    assert result["backend_response"]["data"]["question"] == backend_response['data']['question']
    assert result["backend_response"]["data"]["intent"] == backend_response['data']['intent']
    assert result["backend_response"]["data"]["glossary"] == backend_response["data"]["glossary"]


@pytest.mark.asyncio
async def test_execute_query_logic_all_apis_called():
    # Mock data
    payload = QueryPayload(
        query="What is the difference in Net Revenue vs Plan in September 2024 for Europe",
        chat_title="1122",
        conversation_id="123",
        message_id=""
    )
    auth_token = "eyJraWQiOiJNWGNuTHA3eS1OdXVxMWZ4ZTkyVWJBMWY0VXc2UGY0WExMdkFBZkRaQVo4IiwiYWxnIjoiUlMyNTYifQ.eyJ2ZXIiOjEsImp0aSI6IkFULkdic1dyenZHNldiWGpneFJUSGxIX0w0eDNjUDVUVnh2UmRQMVBBZ1h4RTQiLCJpc3MiOiJodHRwczovL3NlY3VyZS5pdGUucGVwc2ljby5jb20vb2F1dGgyL2RlZmF1bHQiLCJhdWQiOiJhcGk6Ly9kZWZhdWx0IiwiaWF0IjoxNzM4MDY3NzQ3LCJleHAiOjE3MzgwNzEzNDcsImNpZCI6IjBvYTJiMDBieXM2S0d0ekZpMGg4IiwidWlkIjoiMDB1MXdtZ2Jqanh4M3RKcDMwaDgiLCJzY3AiOlsicHJvZmlsZSIsImVtYWlsIiwib3BlbmlkIl0sImF1dGhfdGltZSI6MTczODA2NDE1Nywic3ViIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20iLCJncGlkIjoiMDk0MTY1ODEiLCJHUElEIjoiMDk0MTY1ODEiLCJGaXJzdE5hbWUiOiJTb2hhaWwiLCJwZXBhcHBtaWViYWNocm9sZXMiOltdLCJkaXNwbGF5bmFtZSI6IlNvaGFpbCBNb2hhbW1lZCIsInBlcGFwcG1pZWJhY2h3YXJlaG91c2UiOltdLCJwZXBSZWdpc3RlcmVkIjoidHJ1ZSIsIkxhc3ROYW1lIjoiTW9oYW1tZWQiLCJsb2NhbGUiOiJlbl9VUyIsImVtYWlsIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20ifQ.riFivXKDkKYpQUSxZZQgbhmlN2Vor1lTWOBs6Ib_4G_TyYqw_wKsJpIAkGcdtAWhwPlxA6e0cZmJCSRgaEna8WFHlhR0Hhd2BD6dMt3lhKdEyP7OM5KSy18-94gT_o0WE6FO4t0IyqilLqPN-mVQ5JGc8xerM4YwZDW_BF9Zfau_wtp3B714Iosglx1KWTsXCO-2cJcdO2zkRIs-OKwd7BoBCqQd0WyS0QrjJyzzEIRd-PUgNrrqW1kZP9PWZNvjLSlKvVovhHLw0vM1dRdUoGJ0V8HM2RyYLLOum2Nbbc5EFTmRgB74fbiBtGucKW878mgMVrRpwskos7oLfgMzUA"
    user_email = "sohail.mohammed.contractor@pepsico.com"

    # Mock Backend API response
    sql_exec_response_sum = {
        "code": 200,
        "status": "success",
        "message": "Query Executed",
        "data": [
            [
            1019129198.184874
            ]
        ],
        "error": "null"
    }
    sql_exec_response_sum2 = {
        "code": 200,
        "status": "success",
        "message": "Query Executed",
        "data": [
            [
            1044737551.8863165
            ]
        ],
        "error": "null"
    }
    expected_sql_outputs = [
        sql_exec_response_sum["data"][0][0],
        sql_exec_response_sum2["data"][0][0],
    ]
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
    # Exclude exec_time from both expected and actual responses
    actual_backend_response = result["backend_response"]
    if "exec_time" in actual_backend_response["data"]:
        del actual_backend_response["data"]["exec_time"]


    # Assertions
    assert "backend_response" in result
    assert len(result["sql_outputs"]) == 2
    assert "response" in result["summary_response"], "summary_response is missing the 'response' key."
    assert result["summary_response"]["response"]
    # Validate each SQL output's  response object
    for i, sql_output in enumerate(result["sql_outputs"]):
        assert "response" in sql_output, f"SQL output at index {i} is missing the 'response' key."
        assert "values" in sql_output["response"], f"'response' object at index {i} is missing the 'values' key."
        assert sql_output["response"]["values"][0] == expected_sql_outputs[i], \
            f"Mismatch in SQL output at index {i}: Expected {expected_sql_outputs[i]}, got {sql_output['response']['values'][0]}."

@pytest.mark.asyncio
async def test_timed_request_exception():
    # Mock parameters
    method = "POST"
    url = "https://example.com/api/v1/test"
    auth_token = "sample_token"

    headers = {"x-authorization-token": auth_token}
    payload = {"key": "value"}

    # Mock aiohttp.ClientSession.request to raise an exception
    with patch("aiohttp.ClientSession.request", side_effect=ClientError("Mocked connection error")):
        # Expect a ClientError to be raised
        with pytest.raises(ClientError) as exc_info:
            await timed_request(method, url, headers=headers, payload=payload)

        # Assert the exception details
        assert str(exc_info.value) == "Mocked connection error"

