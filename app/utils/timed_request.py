from aiohttp import ClientTimeout

from app.config.security_config import get_allowed_fields_for_endpoint
from app.services import get_ssl_context
from app.utils.keyvault_secrets import get_settings
from app.utils.security_validator import create_secure_http_session, get_secure_request_params, validate_request_payload, validate_response_data, validate_url_for_request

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
    if payload is not None:
        try:
            # Log payload type for debugging
            logger.debug(f"Processing payload of type: {type(payload)}")

            # Determine endpoint type for field validation
            endpoint_type = None
            if "sql-exec" in url or "execute" in url:
                endpoint_type = "sql_exec"
            elif "exchange_token" in url:
                endpoint_type = "token_exchange"
            elif "knowledge" in url or "glossary" in url or "/tlm/" in url:  # Added /tlm/ check for SDVS endpoints
                endpoint_type = "knowledge_graph"

            # Log endpoint type for debugging
            logger.debug(f"Detected endpoint type: {endpoint_type}")

            try:
                if endpoint_type:
                    allowed_fields = get_allowed_fields_for_endpoint(endpoint_type)
                    logger.debug(f"Validating payload with allowed fields for {endpoint_type}")
                    payload = validate_request_payload(payload, allowed_fields)
                else:
                    logger.debug("Validating payload without field restrictions")
                    payload = validate_request_payload(payload)

                logger.info("Payload validation successful")
            except Exception as validation_error:
                logger.error(f"Payload validation error: {validation_error}")
                raise ValueError(f"Payload validation error: {str(validation_error)}")

        except ValueError as e:
            logger.error(f"Payload validation failed: {e}")
            raise Exception(400, f"Payload validation failed: {str(e)}", "")
        except Exception as e:
            logger.error(f"Unexpected error during payload validation: {e}")
            raise Exception(500, f"Unexpected error during payload validation: {str(e)}", "")

    ssl_context = get_ssl_context()

    # Create secure HTTP session with SSRF protection
    async with create_secure_http_session(timeout=timeout, ssl_context=ssl_context) as session:
        # Get secure request parameters to prevent SSRF
        secure_params = get_secure_request_params()

        # SECURITY: validated_url has been verified against allowlist in validate_url_for_request()
        # The URL is reconstructed from validated components and is safe from SSRF attacks
        # Only domains explicitly configured in security_config.py are permitted
        safe_url = validated_url  # Explicitly mark as safe after allowlist validation

        async with session.request(
            method,
            safe_url,  # Use allowlist-validated URL only
            headers=headers,
            json=payload,
            params=params,
            **secure_params,  # Apply SSRF protection parameters
        ) as response:
            if response.status == 200:
                response_json = await response.json()
                logger.info(f"Response received from service: {safe_url}")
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
