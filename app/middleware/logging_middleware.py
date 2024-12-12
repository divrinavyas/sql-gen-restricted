import time
import uuid
import json
from datetime import datetime
from fastapi import FastAPI, Request, Response
from typing import Callable
from app.utils.logger import transaction_context, user_context, get_logger


class LoggingMiddleware:
    def __init__(self, app: FastAPI):
        self.app = app
        self.logger = get_logger()

    async def __call__(self, request: Request, call_next: Callable) -> Response:
        transaction_id = str(uuid.uuid4())
        try:
            body = await request.json()
            transaction_id = body.get("transaction_id")
            user_id = body.get("user_id", "")
        except Exception as e:
            print(e)
            user_id = ""

        # Set context variables
        transaction_token = transaction_context.set(transaction_id)
        user_token = user_context.set(user_id)

        timestamp = datetime.utcnow().isoformat()
        start_time = time.time()

        try:
            # Log request
            await self._log_request(request, transaction_id, user_id, timestamp)

            # Process request
            response = await call_next(request)

            # Calculate duration and log response
            duration = (time.time() - start_time) * 1000
            await self._log_response(response, transaction_id, user_id, duration)

            return response

        except Exception as e:
            duration = (time.time() - start_time) * 1000
            await self._log_error(e, transaction_id, user_id, duration)
            raise e

        finally:
            # Reset context variables
            transaction_context.reset(transaction_token)
            user_context.reset(user_token)

    async def _log_request(
        self, request: Request, transaction_id: str, user_id: str, timestamp: str
    ):
        body = await self._get_request_body(request)
        log_data = {
            "timestamp": timestamp,
            "transaction_id": transaction_id,
            "user_id": user_id,
            "request": {
                "method": request.method,
                "url": str(request.url),
                "headers": dict(request.headers),
                "body": body,
                "path_params": request.path_params,
                "client_ip": request.client.host if request.client else None,
            },
        }

        self.logger.info(f"Incoming request: {json.dumps(log_data)}")

    async def _log_response(
        self, response: Response, transaction_id: str, user_id: str, duration: float
    ):
        body = await self._get_response_body(response)

        log_data = {
            "transaction_id": transaction_id,
            "user_id": user_id,
            "response": {
                "status_code": response.status_code,
                "headers": dict(response.headers),
                "body": body,
            },
            "duration_ms": duration,
        }

        self.logger.info(f"Outgoing response: {json.dumps(log_data)}")

    async def _log_error(
        self, error: Exception, transaction_id: str, user_id: str, duration: float
    ):
        log_data = {
            "transaction_id": transaction_id,
            "user_id": user_id,
            "error": {
                "type": type(error).__name__,
                "message": str(error),
                "traceback": str(error.__traceback__),
            },
            "duration_ms": duration,
        }

        self.logger.error(f"Request error: {json.dumps(log_data)}")

    @staticmethod
    async def _get_request_body(request: Request) -> dict:
        try:
            body = await request.body()
            return json.loads(body)
        except Exception as e:
            print(e)
            return {}

    @staticmethod
    async def _get_response_body(response: Response) -> dict:
        try:
            body = response.body.decode()
            return json.loads(body)
        except Exception as e:
            print(e)
            return {}
