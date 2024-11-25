import pytest
from unittest.mock import AsyncMock, patch
from app.services.query_service import execute_query_logic, timed_request, BACKEND_API_URL, SQL_EXEC_API_URL, SUMMARY_API_URL
from app.models.query import QueryPayload
from fastapi import HTTPException
from aiohttp import ClientError


@pytest.mark.asyncio
async def test_execute_query_logic_all_apis_called(mocker):
    # Mock data
    payload = QueryPayload(
        query="Is the NOPBT for PBNA in P5 better or worse than forecast?",
        chat_title="1122",
        conversation_id="123",
        message_id=""
    )
    auth_token = "your_auth-token"
    user_email = "your_user_email"

    # Mock Backend API response
    backend_response = {
        "status": "success",
        "data": {
            "message_id": "",
            "question": "Is the NOPBT for PBNA in P5 better or worse than forecast?",
            "framed_question": "Is the NOPBT for PBNA in P5 better or worse than the forecasted NOPBT?",
            "intent": "comparison",
            "terms": [
            "NOPBT",
            "PBNA"
            ],
            "glossary": [],
            "answer": "",
            "dashboards": [],
            "total_dashboards": 0,
            "sql_query": [
            {
                "subquery": "What is the NOPBT for PBNA in P5 2024?",
                "sql": "SELECT double(SUM(`fct`.`AMT`)) AS NOPBT_Amt FROM `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`hfm_pl_glbl_fct` fct INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`plmetric_dim` a ON a.`SK_ACC_ID` = fct.`SK_ACC_ID` INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`period_dim` p ON p.`SK_PERIOD_ID` = fct.`SK_PERIOD_ID` INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`scenarioref_dim` s ON s.`SK_SCENARIO_ID` = fct.`SK_SCENARIO_ID` INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`market_dim` m ON m.`SK_MRKT_ID` = fct.`SK_MRKT_ID` INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`entity_dim` e ON e.`SK_ENTITY_ID` = fct.`SK_ENTITY_ID` WHERE e.`Pre_alloc_ind` = 1 AND a.`METRIC_NM` = 'NOPBT' AND p.`PERIOD` = 'P5' AND p.`YEAR_SCENRO_VRSN` = '2024' AND s.`SCENARIO` = 'Actual (vs FCST)' AND s.`REPORT_TYPE` = 'CC - LFL' AND fct.`UNIT` = s.`UNIT` AND m.`SECTOR` = 'PBNA';",
                "type": "sql"
            },
            {
                "subquery": "What is the forecasted NOPBT for PBNA in P5?",
                "sql": "SELECT double(SUM(fct.AMT)) AS NOPBTAmt FROM `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`hfm_pl_glbl_fct` fct INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`plmetric_dim` a ON a.SK_ACC_ID = fct.SK_ACC_ID INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`period_dim` p ON p.SK_PERIOD_ID = fct.SK_PERIOD_ID INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`scenarioref_dim` s ON s.SK_SCENARIO_ID = fct.SK_SCENARIO_ID INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`market_dim` m ON m.SK_MRKT_ID = fct.SK_MRKT_ID INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`entity_dim` e ON e.SK_ENTITY_ID = fct.SK_ENTITY_ID WHERE e.Pre_alloc_ind = 1 AND a.METRIC_NM = 'NOPBT' AND p.PERIOD = 'P5' AND p.YEAR_SCENRO_VRSN = '2024' AND s.SCENARIO = 'P4F' AND s.REPORT_TYPE = 'CC - Reported' AND fct.UNIT = s.UNIT AND m.SECTOR = 'PBNA';",
                "type": "sql"
            },
            {
                "subquery": "Is the NOPBT for PBNA in P5 better or worse than the forecasted NOPBT?",
                "sql": "",
                "type": "calculation"
            }
            ]
        }
    }
    sql_exec_response_sum = {
        "code": "200",
        "status": "success",
        "message": "Query executed successfully",
        "data": [
            [
            352812894.28480375
            ]
        ],
        "error": "null"
    }
    sql_exec_response_sum2 = {
        "code": "200",
        "status": "success",
        "message": "Query executed successfully",
        "data": [
            [
            321292617.01112723
            ]
        ],
        "error": "null"
    }
    summary_response = {
        "response": "Based on your query, the total revenue is $2.32 billion, and the average revenue is $1.62 billion.",
        "deployment_id": "meta-llama-3-1-70b-instruct-3",
        "usage": {
            "prompt_tokens": 300,
            "completion_tokens": 120,
            "total_tokens": 420
        },
        "status": "success"
    }

    # Mock timed_request function
    mock_timed_request = mocker.patch("app.services.query_service.timed_request", AsyncMock())
    mock_timed_request.side_effect = [
        (backend_response, 0.2),  # Backend API
        (sql_exec_response_sum, 0.3),  # SQL Exec API 1
        (sql_exec_response_sum2, 0.4),  # SQL Exec API 2
        (summary_response, 0.5),  # Summary API
    ]

    # Call the function
    result = await execute_query_logic(payload, auth_token, user_email)

    # Assertions
    assert result["backend_response"] == backend_response
    assert len(result["sql_outputs"]) == 2
    assert result["sql_outputs"][0]["response"] == 352812894.28480375
    assert result["sql_outputs"][1]["response"] == 321292617.01112723


    # Ensure APIs were called the correct number of times
    assert mock_timed_request.call_count == 4


@pytest.mark.asyncio
async def test_execute_query_logic_no_sql_queries(mocker):
    # Mock data
    payload = QueryPayload(
        query="what is net revenue?",
        chat_title="1122",
        conversation_id="123",
        message_id=""
    )
    
    auth_token = "your_auth-token"
    user_email = "your_user_email"

    # Mock Backend API response without SQL queries
    backend_response = {
        "status": "success",
        "data": {
            "message_id": "",
            "question": "what is net revenue?",
            "framed_question": "What is net revenue?",
            "intent": "definition",
            "terms": [
                "net revenue"
            ],
            "glossary": [
                {
                "term": "Net Revenue",
                "definition": "Net Revenue performance is a key indicator of our businesses growth. It is comprehensive measure that captures the impacts of pricing, mix, and D&A elements. We measure its growth in Constant Currency (to remove the impact of ForEx) and  keep track of the spread between volume growth and net revenue growth to assess our pricing effectiveness."
                }
            ],
            "answer": "Here are the definitions for the requested terms:",
            "dashboards": [],
            "total_dashboards": 0,
            "sql_query": []
        }
    }

    # Call the function
    result = await execute_query_logic(payload, auth_token, user_email)

    # Assertions
    assert result["backend_response"] == backend_response
    assert result["sql_outputs"] == []  # No SQL outputs
    assert result["time_taken"]["sql_exec_time"] == 0
    assert result["time_taken"]["summary_api_time"] == 0


@pytest.mark.asyncio
async def test_timed_request_exception():
    # Mock parameters
    method = "POST"
    url = "http://example.com/api/v1/test"
    headers = {"x-authorization-token": "Bearer test-token"}
    payload = {"key": "value"}

    # Mock aiohttp.ClientSession.request to raise an exception
    with patch("aiohttp.ClientSession.request", side_effect=ClientError("Mocked connection error")):
        with pytest.raises(HTTPException) as exc_info:
            await timed_request(method, url, headers=headers, payload=payload)

        # Assert that the exception was raised with the correct details
        assert exc_info.value.status_code == 500
        assert "Request failed: Mocked connection error" in exc_info.value.detail