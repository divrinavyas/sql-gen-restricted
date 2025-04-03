import logging
import os
import uvicorn
from app.routers import queries,sdvs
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
#Disable /docs in Production
keyvault_env = os.getenv("KEYVAULT_ENV", "")
if keyvault_env == "P-":
        app = FastAPI(
        title="Cockpit-GenAI-Query", version="0.1.0", summary="Cockpit Restricted Query",docs_url=None, redoc_url=None
    )
else:
    app = FastAPI(
        title="Cockpit-GenAI-Query", version="0.1.0", summary="Cockpit Restricted Query"
    )
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(queries.router, tags=["Query"])
app.include_router(sdvs.router, tags=["SDVS"])

@app.get("/alive_check")
async def read_root():
    return {"Your service is running fine!!"}


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    uvicorn.run("run:app", host="localhost", timeout_keep_alive=600, port=6165)
