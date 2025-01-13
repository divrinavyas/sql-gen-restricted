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
        query="Is the COGS for PBNA in P7 better or worse than forecast?",
        chat_title="1122",
        conversation_id="123",
        message_id=""
    )
    auth_token = "your_auth-token"
    user_email = "your_user_email"

    # Mock Backend API response
    backend_response = {
   "status":"success",
   "data":{
      "message_id":"",
      "question":"Is the COGS for PBNA in P7 better or worse than forecast?",
      "framed_question":"Is the COGS for PBNA in P7 better or worse than forecast?",
      "intent":"comparison",
      "scenario":"Forecast",
      "terms":[
         "COGS",
         "PBNA",
         "P7",
         "comparison with forecast"
      ],
      "glossary":[
         {
            "term":"COGS",
            "synonyms":[
               
            ],
            "business_type":[
               "metric"
            ],
            "definition":"Cost of Goods Sold refers to the direct costs of producing the goods sold by a company. This amount includes the cost of the materials and labor directly used to create the good. however, it excludes indirect expenses, such as selling or distribution costs "
         },
         {
            "term":"P7",
            "synonyms":[
               
            ],
            "business_type":[
               "Period"
            ],
            "definition":""
         },
         {
            "term":"PBNA",
            "synonyms":[
               
            ],
            "business_type":[
               "Sector"
            ],
            "definition":"PepsiCo Beverages North America (PBNA), which includes our beverage businesses in the United  States and Canada"
         }
      ],
      "answer":"",
      "dashboards":[
         
      ],
      "total_dashboards":0,
      "terms_and_types":{
         "COGS":[
            "metric"
         ],
         "P7":[
            "Period"
         ],
         "PBNA":[
            "Sector"
         ]
      },
      "terms_missing_in_glossary":[
         "comparison with forecast"
      ],
      "sql_query":{
         "code":200,
         "message":"success",
         "sql_responses":[
            {
               "subquery":"What is the COGS for PBNA in P7 in 2024?",
               "sql":"SELECT double(SUM(fct.AMT)) AS COGSAmt FROM `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`hfm_pl_glbl_fct` fct INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`plmetric_dim` a ON a.SK_ACC_ID = fct.SK_ACC_ID INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`period_dim` p ON p.SK_PERIOD_ID = fct.SK_PERIOD_ID INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`scenarioref_dim` s ON s.SK_SCENARIO_ID = fct.SK_SCENARIO_ID INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`market_dim` m ON m.SK_MRKT_ID = fct.SK_MRKT_ID INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`entity_dim` e ON e.SK_ENTITY_ID = fct.SK_ENTITY_ID WHERE e.Pre_alloc_ind = 1 AND a.METRIC_NM = 'COGS' AND p.PERIOD = 'P7' AND p.YEAR_SCENRO_VRSN = '2024' AND s.SCENARIO = 'Actual (vs FCST)' AND s.REPORT_TYPE = 'CC - LFL' AND fct.UNIT = s.UNIT AND m.SECTOR = 'PBNA';",
               "assumptions":{
                  "SCENARIO_VERSION":"Actual (vs FCST)",
                  "REPORT_TYPE":"CC - LFL",
                  "Pre_alloc_ind":1
               },
               "type":"sql"
            },
            {
               "subquery":"What is the forecasted COGS for PBNA in P7 in 2024?",
               "sql":"SELECT double(SUM(fct.AMT)) AS COGSAmt FROM `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`hfm_pl_glbl_fct` fct INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`plmetric_dim` a ON a.SK_ACC_ID = fct.SK_ACC_ID INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`period_dim` p ON p.SK_PERIOD_ID = fct.SK_PERIOD_ID INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`scenarioref_dim` s ON s.SK_SCENARIO_ID = fct.SK_SCENARIO_ID INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`market_dim` m ON m.SK_MRKT_ID = fct.SK_MRKT_ID INNER JOIN `uc_dev_cgf_mdip_01`.`sem_glbl_fincl`.`entity_dim` e ON e.SK_ENTITY_ID = fct.SK_ENTITY_ID WHERE e.Pre_alloc_ind = 1 AND a.METRIC_NM = 'COGS' AND p.PERIOD = 'P7' AND p.YEAR_SCENRO_VRSN = '2024' AND s.SCENARIO = 'P6F' AND s.REPORT_TYPE = 'CC - Reported' AND fct.UNIT = s.UNIT AND m.SECTOR = 'PBNA';",
               "assumptions":{
                  "SCENARIO_VERSION":"P6F",
                  "REPORT_TYPE":"CC - Reported",
                  "Pre_alloc_ind":1
               },
               "type":"sql"
            }
         ]
      }
   }
}
    sql_exec_response_sum = {
        "code": 200,
        "status": "success",
        "message": "Query Executed",
        "data": [
            [
            1097231200.6166356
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
            1089371952.727331
            ]
        ],
        "error": "null"
    }
    expected_sql_outputs = [
        sql_exec_response_sum["data"][0][0],
        sql_exec_response_sum2["data"][0][0],
    ]

    # Call the function
    result = await execute_query_logic(payload, auth_token, user_email)
    # Exclude exec_time from both expected and actual responses
    actual_backend_response = result["backend_response"]
    if "exec_time" in actual_backend_response["data"]:
        del actual_backend_response["data"]["exec_time"]

    print('the actual backend response is', actual_backend_response)
    print('the backend response is', backend_response)

    # Assertions
    assert actual_backend_response == backend_response   
    assert len(result["sql_outputs"]) == 2
    assert "response" in result["summary_response"], "summary_response is missing the 'response' key."
    assert result["summary_response"]["response"]
    # assert result["sql_outputs"][1]["response"][0] == sql_exec_response_sum2['data'][0][0]
    # Validate each SQL output's response object
    for i, sql_output in enumerate(result["sql_outputs"]):
        assert "response" in sql_output, f"SQL output at index {i} is missing the 'response' key."
        assert "values" in sql_output["response"], f"'response' object at index {i} is missing the 'values' key."
        assert sql_output["response"]["values"][0] == expected_sql_outputs[i], \
            f"Mismatch in SQL output at index {i}: Expected {expected_sql_outputs[i]}, got {sql_output['response']['values'][0]}."


@pytest.mark.asyncio
async def test_execute_query_logic_no_sql_queries(mocker):
    # Mock data
    payload = QueryPayload(
        query="what is COGS?",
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
            "question": "what is cogs?",
            "framed_question": "What is COGS?",
            "intent": "definition",
            "terms": [
                "COGS"
            ],
            "glossary": [
                {
                    "term": "COGS",
                    "synonyms": [],
                    "business_type": [
                        "metric"
                    ],
                    "definition": "Cost of Goods Sold refers to the direct costs of producing the goods sold by a company. This amount includes the cost of the materials and labor directly used to create the good. however, it excludes indirect expenses, such as selling or distribution costs "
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
    assert result["backend_response"]["status"] == "success"
    assert result["backend_response"]["data"]["question"] == "what is COGS?"
    assert result["backend_response"]["data"]["intent"] == "definition"
    assert result["backend_response"]["data"]["terms"] == ["COGS"]
    assert result["backend_response"]["data"]["glossary"] == backend_response["data"]["glossary"]
    assert result["backend_response"]["data"]["sql_query"] == []  # No SQL outputs
    assert result["sql_outputs"] == []  # No SQL outputs



@pytest.mark.asyncio
async def test_timed_request_exception():
    # Mock parameters
    method = "POST"
    url = "http://example.com/api/v1/test"
    headers = {"x-authorization-token": "Bearer test-token"}
    payload = {"key": "value"}

    # Mock aiohttp.ClientSession.request to raise an exception
    with patch("aiohttp.ClientSession.request", side_effect=ClientError("Mocked connection error")):
        # Expect a ClientError to be raised
        with pytest.raises(ClientError) as exc_info:
            await timed_request(method, url, headers=headers, payload=payload)

        # Assert the exception details
        assert str(exc_info.value) == "Mocked connection error"
