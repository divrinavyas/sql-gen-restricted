import traceback
import uuid
from io import BytesIO
from turtledemo.forest import randomfd

import pandas as pd
from fastapi import APIRouter, Depends
from fastapi import File, UploadFile, HTTPException

from app.models.query import QueryPayload, FinalResponse, NotFoundResponse, ErrorResponse
from app.routers import get_bearer_token, get_user_email
from app.services.query_service import execute_query_logic

router = APIRouter()

@router.post(
    "/api/v2/execute_query", 
    response_model=FinalResponse, responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}}
    )
async def execute_query(payload: QueryPayload, bearer_token: str = Depends(get_bearer_token),userid: str = Depends(get_user_email)):
    try:
        response = await execute_query_logic(payload, bearer_token, userid)
        return response
    except Exception as e:
        tb = traceback.format_exc()
        raise HTTPException(
            status_code=500,  # HTTP status code for Request Timeout
            detail={
                "code": 500,
                "status": "failed",
                "data": [],
                "message": f"Failed. Reason {e}",
                "traceback": tb
            },
        )


@router.post("/test_suit")
async def test_suit(file: UploadFile = File(...), bearer_token: str = Depends(get_bearer_token),userid: str = Depends(get_user_email)):
    try:
        # Read the uploaded file as a DataFrame
        content = await file.read()
        questions_df = pd.read_excel(BytesIO(content))

        # Ensure 'query' column exists
        if 'Queries' not in questions_df.columns:
            raise HTTPException(status_code=400, detail="CSV must contain a 'query' column.")
        questions_df = questions_df[:2]
        # Create a results DataFrame to store intermediate results
        results = []

        # Process each question
        for index, row in questions_df.iterrows():
            query = row['Queries']
            try:
                random_id = str(uuid.uuid4())
                payload = QueryPayload(query=query, chat_title="test", conversation_id=random_id,
                                        message_id=random_id)
                result = await execute_query_logic(payload, bearer_token, userid)

                # Record intermediate results
                results.append({
                    "query": query,
                    "backend_response": result.get("backend_response", {}),
                    "sql_outputs": result.get("sql_outputs", []),
                    "summary_response": result.get("summary_response", {}).get("response", ""),
                    "time_taken": result.get("time_taken", {}),
                    "status": "Success",
                    "error": ""
                })
            except Exception as e:
                # Capture traceback and continue
                error_trace = traceback.format_exc()
                results.append({
                    "query": query,
                    "backend_response": None,
                    "sql_outputs": None,
                    "summary_response": None,
                    "time_taken": None,
                    "status": "Failed",
                    "error": str(e) + "\n" + error_trace
                })

        # Convert results to a DataFrame
        results_df = pd.DataFrame(results)

        # Save results to an Excel file
        output_buffer = BytesIO()
        results_df.to_excel(output_buffer, index=False, engine='openpyxl')
        output_buffer.seek(0)

        # Return the Excel file as a response
        return {
            "message": "Processing completed.",
            "file_content": output_buffer.getvalue()
        }

    except Exception as e:
        error_trace = traceback.format_exc()
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}\n{error_trace}")

