import logging

import uvicorn
from app.routers.summary import router as summary_router
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

logging.getLogger("azure.identity").setLevel(logging.ERROR)
logging.getLogger("azure.keyvault.secrets").setLevel(logging.ERROR)
logging.getLogger("azure.core.pipeline.policies.http_logging_policy").setLevel(
    logging.ERROR
)
logging.getLogger("azure").setLevel(logging.ERROR)
logging.getLogger("urllib3").setLevel(logging.ERROR)
logging.getLogger("azure.storage.blob").setLevel(logging.ERROR)

# APP
app = FastAPI(
    title="Cockpit-GenAI-SUMMARY", version="0.1.0", summary="Cockpit Restricted SUMMARY"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(summary_router, tags=["SQLExec"])

@app.get("/alive_check")
async def read_root():
    return {"Your service is running fine!!"}


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    uvicorn.run("run:app", host="localhost", port=6165)
