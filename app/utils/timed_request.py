import aiohttp
from aiohttp import ClientTimeout

from app.services import get_ssl_context
from app.utils.keyvault_secrets import get_settings
from app.utils.security_validator import validate_request_payload, validate_response_data, validate_url_for_request

settings = get_settings()
timeout = ClientTimeout(total=15 * 60)  # 15 minutes


async def timed_request(method, url, headers=None, payload=None, params=None, logger=None):
    # Validate URL before making request
    try:
        validated_url = validate_url_for_request(url)
    except ValueError as e:
        logger.error(f"URL validation failed for {url}: {e}")
        raise Exception(403, f"URL validation failed: {str(e)}", "")

    # Validate payload if provided
    if payload:
        try:
            # Determine endpoint type for field validation
            endpoint_type = None
            if "sql-exec" in url or "execute" in url:
                endpoint_type = "sql_exec"
            elif "exchange_token" in url:
                endpoint_type = "token_exchange"
            elif "knowledge" in url or "glossary" in url:
                endpoint_type = "knowledge_graph"

            if endpoint_type:
                from app.config.security_config import get_allowed_fields_for_endpoint

                allowed_fields = get_allowed_fields_for_endpoint(endpoint_type)
                payload = validate_request_payload(payload, allowed_fields)
            else:
                payload = validate_request_payload(payload)
        except ValueError as e:
            logger.error(f"Payload validation failed: {e}")
            raise Exception(400, f"Payload validation failed: {str(e)}", "")

    ssl_context = get_ssl_context()

    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.request(method, validated_url, headers=headers, json=payload, params=params, ssl=ssl_context) as response:
            if response.status == 200:
                response_json = await response.json()
                logger.info(f"Response received from service: {validated_url}")
                return response_json

            # Handle error
            status_code = response.status
            tb = ""
            message = ""
            try:
                response_json = await response.json()
                status_code = validate_response_data(response_json, "status_code", status_code)
                detail = validate_response_data(response_json, "detail", None)
                if isinstance(detail, dict):
                    message = validate_response_data(detail, "message", str(response_json))
                    tb = validate_response_data(detail, "traceback", "")
                else:
                    message = validate_response_data(response_json, "message", str(response_json))
            except Exception:
                message = await response.text()

            raise Exception(status_code, message, tb)
