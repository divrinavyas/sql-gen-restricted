import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch
from run import app  # Import your FastAPI app instance
from app.services.query_service import timed_request
from app.models.query import QueryPayload
from fastapi import HTTPException
from aiohttp import ClientError
from io import BytesIO
import pandas as pd


@pytest.mark.asyncio
async def test_execute_query_logic_no_sql_queries(mocker):
    # Mock data
    payload = QueryPayload(
        query="what is COGS?",
        chat_title="1122",
        conversation_id="123",
        message_id=""
    )
    auth_token = "eyJraWQiOiJNWGNuTHA3eS1OdXVxMWZ4ZTkyVWJBMWY0VXc2UGY0WExMdkFBZkRaQVo4IiwiYWxnIjoiUlMyNTYifQ.eyJ2ZXIiOjEsImp0aSI6IkFULndaVGI3dmw1ampyQV9FLTNER2VJdGRKWTBwTkpYZFhEd2VmWjVQUThmT2MiLCJpc3MiOiJodHRwczovL3NlY3VyZS5pdGUucGVwc2ljby5jb20vb2F1dGgyL2RlZmF1bHQiLCJhdWQiOiJhcGk6Ly9kZWZhdWx0IiwiaWF0IjoxNzM3NTcxMjI0LCJleHAiOjE3Mzc1NzQ4MjQsImNpZCI6IjBvYTJiMDBieXM2S0d0ekZpMGg4IiwidWlkIjoiMDB1MXdtZ2Jqanh4M3RKcDMwaDgiLCJzY3AiOlsiZW1haWwiLCJvcGVuaWQiLCJwcm9maWxlIl0sImF1dGhfdGltZSI6MTczNzU1NjkyNSwic3ViIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20iLCJncGlkIjoiMDk0MTY1ODEiLCJHUElEIjoiMDk0MTY1ODEiLCJGaXJzdE5hbWUiOiJTb2hhaWwiLCJwZXBhcHBtaWViYWNocm9sZXMiOltdLCJkaXNwbGF5bmFtZSI6IlNvaGFpbCBNb2hhbW1lZCIsInBlcGFwcG1pZWJhY2h3YXJlaG91c2UiOltdLCJwZXBSZWdpc3RlcmVkIjoidHJ1ZSIsIkxhc3ROYW1lIjoiTW9oYW1tZWQiLCJsb2NhbGUiOiJlbl9VUyIsImVtYWlsIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20ifQ.RqAjpg_wFV5JTr_KUFFthWS4JP4DNdhe4Alt23CMIqy-DbrWdMzui7se_xH0qZKMW7iusyRy0PYRiUk64buQIFihTL7Qi7OiV32JJccEc1EtunHRTwvKtomnsFppCrFcYoeXeHu2M4JjCwvclCep_BGbl4Y0SN-A6L06yec9fOZALj0hBP5lE4AV6FTm1Mxw3CCD41onv4scxYWolrU9Gx9TJ3EZVJnG5EYqFYtSIOmzEG7mx-mzUuc1FHiPzwy0xoGMyz_HisiTLsFQ7ny3Ss0g5gN4xfh2JFbOOSP_0WyoTbRBZoaihn5Ods5GxkYKrj_dRbdAQJ4vuX80ilSFyg"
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
        headers={"Authorization": auth_token, "X-User-Email": user_email}
        print('the headers are', headers)
        # Make a POST request to the endpoint
        response = client.post(
            "/api/v2/execute_query",
            json=payload.dict(),
            headers={
                "X-Authorization-Token": auth_token,  # Fixed the header key
                "X-User-Email": user_email
            }        
            )
        result = response.json()
        print('the result is ', result)
    # Assertions
    assert result["backend_response"]["status"] == backend_response["status"]
    assert result["backend_response"]["data"]["question"] == backend_response['data']['question']
    assert result["backend_response"]["data"]["intent"] == backend_response['data']['intent']
    assert result["backend_response"]["data"]["terms"] == backend_response['data']['terms']
    assert result["backend_response"]["data"]["glossary"] == backend_response["data"]["glossary"]
    assert result["backend_response"]["data"]["sql_query"] == []  # No SQL outputs
    assert result["sql_outputs"] == []  # No SQL outputs


@pytest.mark.asyncio
async def test_execute_query_logic_all_apis_called(mocker):
    # Mock data
    payload = QueryPayload(
        query="What is the difference in Net Revenue vs Plan in September 2024 for Europe",
        chat_title="1122",
        conversation_id="123",
        message_id=""
    )
    auth_token = "eyJraWQiOiJNWGNuTHA3eS1OdXVxMWZ4ZTkyVWJBMWY0VXc2UGY0WExMdkFBZkRaQVo4IiwiYWxnIjoiUlMyNTYifQ.eyJ2ZXIiOjEsImp0aSI6IkFULndaVGI3dmw1ampyQV9FLTNER2VJdGRKWTBwTkpYZFhEd2VmWjVQUThmT2MiLCJpc3MiOiJodHRwczovL3NlY3VyZS5pdGUucGVwc2ljby5jb20vb2F1dGgyL2RlZmF1bHQiLCJhdWQiOiJhcGk6Ly9kZWZhdWx0IiwiaWF0IjoxNzM3NTcxMjI0LCJleHAiOjE3Mzc1NzQ4MjQsImNpZCI6IjBvYTJiMDBieXM2S0d0ekZpMGg4IiwidWlkIjoiMDB1MXdtZ2Jqanh4M3RKcDMwaDgiLCJzY3AiOlsiZW1haWwiLCJvcGVuaWQiLCJwcm9maWxlIl0sImF1dGhfdGltZSI6MTczNzU1NjkyNSwic3ViIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20iLCJncGlkIjoiMDk0MTY1ODEiLCJHUElEIjoiMDk0MTY1ODEiLCJGaXJzdE5hbWUiOiJTb2hhaWwiLCJwZXBhcHBtaWViYWNocm9sZXMiOltdLCJkaXNwbGF5bmFtZSI6IlNvaGFpbCBNb2hhbW1lZCIsInBlcGFwcG1pZWJhY2h3YXJlaG91c2UiOltdLCJwZXBSZWdpc3RlcmVkIjoidHJ1ZSIsIkxhc3ROYW1lIjoiTW9oYW1tZWQiLCJsb2NhbGUiOiJlbl9VUyIsImVtYWlsIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20ifQ.RqAjpg_wFV5JTr_KUFFthWS4JP4DNdhe4Alt23CMIqy-DbrWdMzui7se_xH0qZKMW7iusyRy0PYRiUk64buQIFihTL7Qi7OiV32JJccEc1EtunHRTwvKtomnsFppCrFcYoeXeHu2M4JjCwvclCep_BGbl4Y0SN-A6L06yec9fOZALj0hBP5lE4AV6FTm1Mxw3CCD41onv4scxYWolrU9Gx9TJ3EZVJnG5EYqFYtSIOmzEG7mx-mzUuc1FHiPzwy0xoGMyz_HisiTLsFQ7ny3Ss0g5gN4xfh2JFbOOSP_0WyoTbRBZoaihn5Ods5GxkYKrj_dRbdAQJ4vuX80ilSFyg"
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
        headers={"Authorization": auth_token, "X-User-Email": user_email}
        print('the headers are', headers)
        # Make a POST request to the endpoint
        response = client.post(
            "/api/v2/execute_query",
            json=payload.dict(),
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
    # Validate each SQL output's response object
    for i, sql_output in enumerate(result["sql_outputs"]):
        assert "response" in sql_output, f"SQL output at index {i} is missing the 'response' key."
        assert "values" in sql_output["response"], f"'response' object at index {i} is missing the 'values' key."
        assert sql_output["response"]["values"][0] == expected_sql_outputs[i], \
            f"Mismatch in SQL output at index {i}: Expected {expected_sql_outputs[i]}, got {sql_output['response']['values'][0]}."




@pytest.mark.asyncio
async def test_test_suit_endpoint(mocker):
    # Mock headers
    auth_token = "eyJraWQiOiJNWGNuTHA3eS1OdXVxMWZ4ZTkyVWJBMWY0VXc2UGY0WExMdkFBZkRaQVo4IiwiYWxnIjoiUlMyNTYifQ.eyJ2ZXIiOjEsImp0aSI6IkFULno2ajRrS09fT3h5TUVkSGNuVHpLalRmN0VYX0tMWmx2U1JKWGRKczNIOEUiLCJpc3MiOiJodHRwczovL3NlY3VyZS5pdGUucGVwc2ljby5jb20vb2F1dGgyL2RlZmF1bHQiLCJhdWQiOiJhcGk6Ly9kZWZhdWx0IiwiaWF0IjoxNzM3NTY3NjUwLCJleHAiOjE3Mzc1NzEyNTAsImNpZCI6IjBvYTJiMDBieXM2S0d0ekZpMGg4IiwidWlkIjoiMDB1MXdtZ2Jqanh4M3RKcDMwaDgiLCJzY3AiOlsib3BlbmlkIiwicHJvZmlsZSIsImVtYWlsIl0sImF1dGhfdGltZSI6MTczNzU1NjkyNSwic3ViIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20iLCJncGlkIjoiMDk0MTY1ODEiLCJHUElEIjoiMDk0MTY1ODEiLCJGaXJzdE5hbWUiOiJTb2hhaWwiLCJwZXBhcHBtaWViYWNocm9sZXMiOltdLCJkaXNwbGF5bmFtZSI6IlNvaGFpbCBNb2hhbW1lZCIsInBlcGFwcG1pZWJhY2h3YXJlaG91c2UiOltdLCJwZXBSZWdpc3RlcmVkIjoidHJ1ZSIsIkxhc3ROYW1lIjoiTW9oYW1tZWQiLCJsb2NhbGUiOiJlbl9VUyIsImVtYWlsIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20ifQ.K2PXQLIdvaLihtyUai4xwfrIXhqmntdC_ByIFRM6kcvEhiLc20-AX1m05I4gfUPhMUyca_-22pOH8U3kurJrDJbpims2Udgixu2X8giJiRmKD7msaWcvNuIIe2A3xf4gfzqAnYEuJJTdhPIJdZz3V-d4gJE5y8GIj_-UuBq3rrsCo61QlXvbnKkraDnXci3GAgmr-fAlWUeKtrJf6sccViAree9iCKImZOSW8nZLu9dtVjRDVPjYudg0rejwxpTqM46cy8gzMtUIgzpRqpzpdrnQmXu1IXr2HYqjzxqryyDISOq7Uhcd1EcRPrGLDm9NJ9JoOWjVP0klmALk5XfpZ"
    user_email = "sohail.mohammed.contractor@pepsico.com"

    # Mock the background task
    mock_process_queries = AsyncMock(return_value=None)
    with patch("app.routers.queries.process_queries", mock_process_queries):
        # Create a mock Excel file
        data = {"Queries": ["What is COGS?", "what is net revenue"]}
        df = pd.DataFrame(data)
        excel_file = BytesIO()
        df.to_excel(excel_file, index=False)
        excel_file.seek(0)

        # Use FastAPI TestClient
        client = TestClient(app)
        headers = {
            "X-Authorization-Token": auth_token,
            "X-User-Email": user_email,
        }

        # Perform the POST request
        response = client.post(
            "/test_suit",
            headers=headers,
            files={"file": ("Test_Suit.xlsx", excel_file, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )

        # Assert response
        assert response.status_code == 200
        result = response.json()
        assert result["message"] == "File uploaded successfully. Processing in the background."

        # Verify that the mock_process_queries was called with correct arguments
        mock_process_queries.assert_called_once()
        args = mock_process_queries.call_args[0]
        uploaded_df = args[0]  # The first argument is the DataFrame
        assert "Queries" in uploaded_df.columns
        assert uploaded_df["Queries"].tolist() == ["What is COGS?", "what is net revenue"]


@pytest.mark.asyncio
async def test_timed_request_exception():
    # Mock parameters
    method = "POST"
    url = "https://example.com/api/v1/test"
    headers = {"x-authorization-token": "Bearer test-token"}
    payload = {"key": "value"}

    # Mock aiohttp.ClientSession.request to raise an exception
    with patch("aiohttp.ClientSession.request", side_effect=ClientError("Mocked connection error")):
        # Expect a ClientError to be raised
        with pytest.raises(ClientError) as exc_info:
            await timed_request(method, url, headers=headers, payload=payload)

        # Assert the exception details
        assert str(exc_info.value) == "Mocked connection error"
