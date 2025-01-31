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
    auth_token = "eyJraWQiOiJNWGNuTHA3eS1OdXVxMWZ4ZTkyVWJBMWY0VXc2UGY0WExMdkFBZkRaQVo4IiwiYWxnIjoiUlMyNTYifQ.eyJ2ZXIiOjEsImp0aSI6IkFULkJyS2NDcWdFbVZOU0dZVTZNaHk2RXBtbDRBc0NkQTh5QjdCU0l4b3ZGejQiLCJpc3MiOiJodHRwczovL3NlY3VyZS5pdGUucGVwc2ljby5jb20vb2F1dGgyL2RlZmF1bHQiLCJhdWQiOiJhcGk6Ly9kZWZhdWx0IiwiaWF0IjoxNzM4MzM1MDkwLCJleHAiOjE3MzgzMzg2OTAsImNpZCI6IjBvYTJiMDBieXM2S0d0ekZpMGg4IiwidWlkIjoiMDB1MXdtZ2Jqanh4M3RKcDMwaDgiLCJzY3AiOlsiZW1haWwiLCJwcm9maWxlIiwib3BlbmlkIl0sImF1dGhfdGltZSI6MTczODMyNDM2Mywic3ViIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20iLCJncGlkIjoiMDk0MTY1ODEiLCJHUElEIjoiMDk0MTY1ODEiLCJGaXJzdE5hbWUiOiJTb2hhaWwiLCJwZXBhcHBtaWViYWNocm9sZXMiOltdLCJkaXNwbGF5bmFtZSI6IlNvaGFpbCBNb2hhbW1lZCIsInBlcGFwcG1pZWJhY2h3YXJlaG91c2UiOltdLCJwZXBSZWdpc3RlcmVkIjoidHJ1ZSIsIkxhc3ROYW1lIjoiTW9oYW1tZWQiLCJsb2NhbGUiOiJlbl9VUyIsImVtYWlsIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20ifQ.bijcuKdgs6MXshcheuCYAKt-Nt2nWnLDKFlsfXCMlhGgQgzj0VYOPqLRoG5cJv8aOmthDzbkrd4Pyk4YmgGYamdyJOGO6AnpGSK6tB570Aj_9DNYtrsc-vs6fb7IwDH1zq38sjZiQe03WM4LYGTm5zbaS2J4JiBvNEvf3aR0_2jURy-Wuld3IOOSZDyMYNIJfJe65MTMMcyJ5GdM71y-9ffOHXD9-q5qe5Y8WHvXBhnmCmfwVyVQWuAqcqzUj2oNTGdQ1g7axB5yHRNoMW5YVsZIUMwmN4yTBl5o9WxhKwMZxqjyQ9l-nCaOnYcvAzM2JmqdbN2b-SC14W5j57igng"
    user_email = "sohail.mohammed.contractor@pepsico.com"
 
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
    # assert result["backend_response"]["status"] == backend_response["status"]
    # assert result["backend_response"]["data"]["question"] == backend_response['data']['question']
    # assert result["backend_response"]["data"]["intent"] == backend_response['data']['intent']
    # assert result["backend_response"]["data"]["glossary"] == backend_response["data"]["glossary"]
 
 
@pytest.mark.asyncio
async def test_execute_query_logic_all_apis_called():
    # Mock data
    payload = QueryPayload(
        query="what is the growth of NR in Europe sector in Dec YTD 2024",
        chat_title="1122",
        conversation_id="123",
        message_id=""
    )
    auth_token = "eyJraWQiOiJNWGNuTHA3eS1OdXVxMWZ4ZTkyVWJBMWY0VXc2UGY0WExMdkFBZkRaQVo4IiwiYWxnIjoiUlMyNTYifQ.eyJ2ZXIiOjEsImp0aSI6IkFULkJyS2NDcWdFbVZOU0dZVTZNaHk2RXBtbDRBc0NkQTh5QjdCU0l4b3ZGejQiLCJpc3MiOiJodHRwczovL3NlY3VyZS5pdGUucGVwc2ljby5jb20vb2F1dGgyL2RlZmF1bHQiLCJhdWQiOiJhcGk6Ly9kZWZhdWx0IiwiaWF0IjoxNzM4MzM1MDkwLCJleHAiOjE3MzgzMzg2OTAsImNpZCI6IjBvYTJiMDBieXM2S0d0ekZpMGg4IiwidWlkIjoiMDB1MXdtZ2Jqanh4M3RKcDMwaDgiLCJzY3AiOlsiZW1haWwiLCJwcm9maWxlIiwib3BlbmlkIl0sImF1dGhfdGltZSI6MTczODMyNDM2Mywic3ViIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20iLCJncGlkIjoiMDk0MTY1ODEiLCJHUElEIjoiMDk0MTY1ODEiLCJGaXJzdE5hbWUiOiJTb2hhaWwiLCJwZXBhcHBtaWViYWNocm9sZXMiOltdLCJkaXNwbGF5bmFtZSI6IlNvaGFpbCBNb2hhbW1lZCIsInBlcGFwcG1pZWJhY2h3YXJlaG91c2UiOltdLCJwZXBSZWdpc3RlcmVkIjoidHJ1ZSIsIkxhc3ROYW1lIjoiTW9oYW1tZWQiLCJsb2NhbGUiOiJlbl9VUyIsImVtYWlsIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20ifQ.bijcuKdgs6MXshcheuCYAKt-Nt2nWnLDKFlsfXCMlhGgQgzj0VYOPqLRoG5cJv8aOmthDzbkrd4Pyk4YmgGYamdyJOGO6AnpGSK6tB570Aj_9DNYtrsc-vs6fb7IwDH1zq38sjZiQe03WM4LYGTm5zbaS2J4JiBvNEvf3aR0_2jURy-Wuld3IOOSZDyMYNIJfJe65MTMMcyJ5GdM71y-9ffOHXD9-q5qe5Y8WHvXBhnmCmfwVyVQWuAqcqzUj2oNTGdQ1g7axB5yHRNoMW5YVsZIUMwmN4yTBl5o9WxhKwMZxqjyQ9l-nCaOnYcvAzM2JmqdbN2b-SC14W5j57igng"
    user_email = "sohail.mohammed.contractor@pepsico.com"
 
    # Mock Backend API response
    sql_exec_response_sum = {
        "code": 200,
        "status": "success",
        "message": "Query Executed",
        "data": [
            [
            13237633851.781631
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
            12336933287.535238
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
 
    print("Raw Match:", result)
 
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
async def test_sdvs():
    auth_token = "eyJraWQiOiJNWGNuTHA3eS1OdXVxMWZ4ZTkyVWJBMWY0VXc2UGY0WExMdkFBZkRaQVo4IiwiYWxnIjoiUlMyNTYifQ.eyJ2ZXIiOjEsImp0aSI6IkFULkJyS2NDcWdFbVZOU0dZVTZNaHk2RXBtbDRBc0NkQTh5QjdCU0l4b3ZGejQiLCJpc3MiOiJodHRwczovL3NlY3VyZS5pdGUucGVwc2ljby5jb20vb2F1dGgyL2RlZmF1bHQiLCJhdWQiOiJhcGk6Ly9kZWZhdWx0IiwiaWF0IjoxNzM4MzM1MDkwLCJleHAiOjE3MzgzMzg2OTAsImNpZCI6IjBvYTJiMDBieXM2S0d0ekZpMGg4IiwidWlkIjoiMDB1MXdtZ2Jqanh4M3RKcDMwaDgiLCJzY3AiOlsiZW1haWwiLCJwcm9maWxlIiwib3BlbmlkIl0sImF1dGhfdGltZSI6MTczODMyNDM2Mywic3ViIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20iLCJncGlkIjoiMDk0MTY1ODEiLCJHUElEIjoiMDk0MTY1ODEiLCJGaXJzdE5hbWUiOiJTb2hhaWwiLCJwZXBhcHBtaWViYWNocm9sZXMiOltdLCJkaXNwbGF5bmFtZSI6IlNvaGFpbCBNb2hhbW1lZCIsInBlcGFwcG1pZWJhY2h3YXJlaG91c2UiOltdLCJwZXBSZWdpc3RlcmVkIjoidHJ1ZSIsIkxhc3ROYW1lIjoiTW9oYW1tZWQiLCJsb2NhbGUiOiJlbl9VUyIsImVtYWlsIjoiU29oYWlsLk1vaGFtbWVkLkNvbnRyYWN0b3JAcGVwc2ljby5jb20ifQ.bijcuKdgs6MXshcheuCYAKt-Nt2nWnLDKFlsfXCMlhGgQgzj0VYOPqLRoG5cJv8aOmthDzbkrd4Pyk4YmgGYamdyJOGO6AnpGSK6tB570Aj_9DNYtrsc-vs6fb7IwDH1zq38sjZiQe03WM4LYGTm5zbaS2J4JiBvNEvf3aR0_2jURy-Wuld3IOOSZDyMYNIJfJe65MTMMcyJ5GdM71y-9ffOHXD9-q5qe5Y8WHvXBhnmCmfwVyVQWuAqcqzUj2oNTGdQ1g7axB5yHRNoMW5YVsZIUMwmN4yTBl5o9WxhKwMZxqjyQ9l-nCaOnYcvAzM2JmqdbN2b-SC14W5j57igng"
    user_email = "nikhil.singh1.contractor@pepsico.com"
    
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
    with patch.object(SDVS, 'fetch_sql_data', new=mock_fetch_sql_data):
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

    
        
        # update_res =await sdvs.update_terms({}, logger,user_email)
        # del_res = await sdvs.delete_terms('', logger,user_email)
        # assert post_res == []