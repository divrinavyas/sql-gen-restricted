from fastapi import APIRouter
from dotenv import load_dotenv


load_dotenv()



router = APIRouter()

@router.get("/api/{v}/summary")
def summary():
    return {"Status": "Service is up and running"}
