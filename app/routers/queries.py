import traceback
import uuid
from io import BytesIO
import pandas as pd
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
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
            status_code=e.status_code,  # HTTP status code for Request Timeout
            detail=str(e)
        )


@router.post("/test_suit")
async def test_suit(
    file: UploadFile = File(...),
    bearer_token: str = Depends(get_bearer_token),
    userid: str = Depends(get_user_email),
):
    try:
        # Read the uploaded file into a DataFrame
        content = await file.read()
        questions_df = pd.read_excel(BytesIO(content))

        # Validate 'Queries' column existence
        if "Queries" not in questions_df.columns:
            raise HTTPException(status_code=400, detail="Excel file must contain a 'Queries' column.")

        # Limit processing to the first two rows for testing purposes
        questions_df = questions_df.head(2)

        # Initialize results list
        results = []

        # Process each query in the DataFrame
        for _, row in questions_df.iterrows():
            query = row["Queries"]
            random_id = str(uuid.uuid4())
            payload = QueryPayload(
                query=query,
                chat_title="test",
                conversation_id=random_id,
                message_id=random_id,
            )

            try:
                # Execute query logic and capture result
                result = await execute_query_logic(payload, bearer_token, userid)

                # Append success result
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
                # Capture error details for failed queries
                results.append({
                    "query": query,
                    "backend_response": None,
                    "sql_outputs": None,
                    "summary_response": None,
                    "time_taken": None,
                    "status": "Failed",
                    "error": f"{str(e)}\n{traceback.format_exc()}"
                })

        # Convert results to a DataFrame
        results_df = pd.DataFrame(results)

        # Save results DataFrame to an Excel file in-memory
        output_buffer = BytesIO()
        results_df.to_excel(output_buffer, index=False, engine="openpyxl")
        output_buffer.seek(0)

        # Return the Excel file as a downloadable response
        return StreamingResponse(
            output_buffer,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=queries_results.xlsx"},
        )

    except Exception as e:
        # Capture and return the overall error details
        error_trace = traceback.format_exc()
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}\n{error_trace}")

