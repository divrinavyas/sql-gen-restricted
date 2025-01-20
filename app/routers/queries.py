import base64
import traceback
import uuid
from time import time
from io import BytesIO
import pandas as pd
from fastapi import APIRouter, Depends, BackgroundTasks
from fastapi import File, UploadFile, HTTPException

from app.models.query import QueryPayload, FinalResponse, NotFoundResponse, ErrorResponse
from app.routers import get_bearer_token, get_user_email
# from app.services.blob_storage_service import Prefix, AzureBlobStorage
from app.services.query_service import execute_query_logic
from app.utils.logger import get_logger

router = APIRouter()

@router.post(
    "/api/v2/execute_query", 
    response_model=FinalResponse, responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}}
    )
async def execute_query(payload: QueryPayload, bearer_token: str = Depends(get_bearer_token),userid: str = Depends(get_user_email)):
    response = await execute_query_logic(payload, bearer_token, userid)
    return response


async def process_queries(questions_df: pd.DataFrame, bearer_token: str, userid: str):
    try:
        # Initialize results list
        logger = get_logger()
        start = time()
        results = []
        questions_df=questions_df
        # Process each query in the DataFrame
        for _, row in questions_df.iterrows():
            query = row["Queries"]
            logger.info(f"Executing for {query}")
            start_time = time()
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

                # Extract backend_response and ensure all nested keys are captured
                backend_response = result.get("backend_response", {})
                sql_outputs = result.get("sql_outputs", [])
                summary_response = result.get("summary_response", {}).get("response", "")
                calculations = result.get("calculations", "")
                time_taken = result.get("time_taken", {})
                model_used = result.get("summary_response", {}).get("deployment_id", "")
                model_usage = result.get("summary_response", {}).get("usage", "")
                # Flatten glossary details
                glossary = backend_response.get('data').get("glossary", [])
                glossary_details = "; ".join([
                    f"Term: {item.get('term', '')}, Business Type: {', '.join(item.get('business_type', []))}, "
                    f"Definition: {item.get('definition', '')}, Synonyms: {', '.join(item.get('synonyms', []))}"
                    for item in glossary
                ])

                # Flatten terms and missing terms
                terms = ", ".join(backend_response.get('data').get("terms", []))
                terms_missing = ", ".join(backend_response.get('data').get("terms_missing_in_glossary", []))

                # Initialize a dictionary for SQL result columns
                sql_result_columns = {}

                # Process each SQL output and add it as a separate column
                for idx, sql_output in enumerate(sql_outputs, start=1):
                    column_key = f"sql_res_{idx}"
                    sql_result_columns[column_key] = {
                        "query": sql_output.get("user_query", ""),
                        "assumptions": sql_output.get("assumptions", {}),
                        "response_values": sql_output.get("response", {}).get("values", []),
                        "sql_query": sql_output.get("sql_query", ""),
                    }

                # Append the collected data
                result_entry = {
                    "query": query,
                    "framed_question": backend_response.get("data", {}).get("framed_question", ""),
                    "intent": backend_response.get("data", {}).get("intent", ""),
                    "scenario": backend_response.get("data", {}).get("scenario", ""),
                    "answer": backend_response.get("data", {}).get("answer", ""),
                    "sql_query": backend_response.get('data').get("sql_query", []),
                    "calculations": calculations,
                    "summary_response": summary_response,
                }

                # Add SQL result columns to the result entry
                result_entry.update(sql_result_columns)

                results.append(result_entry)
                logger.info(f"Time taken: {time() - start_time}")
            except Exception as e:
                # Handle exceptions and capture errors
                results.append({
                    "query": query,
                    "framed_question": "",
                    "intent": "",
                    "terms": "",
                    "terms_missing_in_glossary": "",
                    "glossary_details": "",
                    "total_dashboards": 0,
                    "sql_outputs": [],
                    "summary_response": "",
                    "calculations":"",
                    "model": "",
                    "model_usage": {},
                    "time_logs": {},
                    "status": "Error",
                    "error": str(e),
                    "completed": False
                })
        # Convert results to a DataFrame
        results_df = pd.DataFrame(results)

        # Save results DataFrame to a CSV file in the root of the project
        results_df.to_csv("results.csv", index=False)
        logger.info("Total time taken: ", time()-start)
        logger.info("Done!")
    except Exception as e:
        # Log the error for debugging
        error_trace = traceback.format_exc()
        logger.debug(f"Error in background processing: {str(e)}\n{error_trace}")


@router.post("/test_suit")
async def test_suit(
    background_tasks: BackgroundTasks,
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

        # Schedule background job
        background_tasks.add_task(process_queries, questions_df, bearer_token, userid)
        return {"message": "File uploaded successfully. Processing in the background."}
    except Exception as e:
        error_trace = traceback.format_exc()
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}\n{error_trace}")


# @router.post("/api/v2/get_image")
# async def get_snapshot_image(snapshot_blob_url: str):
#     logger = get_logger()
#     logger.info("Received request to fetch image from URL: %s", snapshot_blob_url)
#     blob_name = snapshot_blob_url.split("/")[-1]
#     logger.info("Extracted blob name: %s", blob_name)

#     blob_storage = AzureBlobStorage()
#     try:
#         logger.info("Attempting to download blob: %s from folder: %s", blob_name, Prefix.THUMBNAIL.value)
#         file_obj_stream = await blob_storage.download_file(folder_name=Prefix.THUMBNAIL.value, blob_name=blob_name)

#         if file_obj_stream:
#             logger.info("Blob downloaded successfully. Encoding to base64.")
#             encoded_file_stream = base64.b64encode(file_obj_stream).decode('utf-8')
#         else:
#             logger.warning("Blob download returned None or empty stream.")
#             encoded_file_stream = ""
#     except Exception as e:
#         logger.error("An error occurred while downloading the blob: %s", str(e))
#         return {"error": "Failed to download or process the blob."}

#     logger.info("Returning encoded file stream.")
#     return encoded_file_stream