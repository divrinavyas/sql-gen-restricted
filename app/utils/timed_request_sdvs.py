
import aiohttp
from aiohttp import ClientTimeout

from app.services import get_ssl_context
from app.utils.keyvault_secrets import get_settings

settings = get_settings()
timeout = ClientTimeout(total=15 * 60)  # 15 minutes

async def timed_request(
    method, url, headers=None, payload=None, params=None, logger=None
):
    ssl_context = get_ssl_context()

    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.request(
            method, url, headers=headers, json=payload, params=params, ssl=ssl_context
        ) as response:
            if response.status == 200:
                response_json = await response.json()
                logger.info(f"Response received from service: {url}")
                return response_json

            # Handle error
            status_code = response.status
            tb = ""
            message = ""
            try:
                response_json = await response.json()
                status_code = response_json.get("status_code", status_code)
                detail = response_json.get("detail")
                if isinstance(detail, dict):
                    message = detail.get("message", str(response_json))
                    tb = detail.get("traceback", "")
                else:
                    message = response_json.get("message", str(response_json))
            except Exception:
                message = await response.text()

            raise Exception(status_code, message, tb)
