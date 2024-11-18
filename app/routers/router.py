from fastapi import APIRouter
from dotenv import load_dotenv
from app.routers import queries


load_dotenv()



router = APIRouter()
router.include_router(queries.router)
