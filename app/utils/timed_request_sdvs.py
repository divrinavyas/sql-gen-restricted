from aiohttp import ClientTimeout

from app.config.security_config import get_allowed_fields_for_endpoint
from app.services import get_ssl_context
from app.utils.keyvault_secrets import get_settings
from app.utils.security_validator import create_secure_http_session, get_secure_request_params, validate_request_payload, validate_response_data, validate_url_for_request

settings = get_settings()
timeout = ClientTimeout(total=15 * 60)  # 15 minutes


async def timed_request(method, url, headers=None, payload=None, params=None, logger=None, custom_timeout=None):
    ssl_context = get_ssl_context()

    # Use custom timeout if provided, otherwise use default
    request_timeout = ClientTimeout(total=custom_timeout) if custom_timeout else timeout

    log = logger

    try:
        validated_url = validate_url_for_request(url)
    except ValueError as exc:
        if log:
            log.error({"action": "url_validation_failed", "url": url, "error": str(exc)})
        raise Exception(403, f"URL validation failed: {str(exc)}", "")

    # Validate payload for allowed fields when provided
    if payload is not None:
        try:
            endpoint_type = None
            if "schema" in validated_url or "/tlm/" in validated_url or "/sdvs/" in validated_url:
                endpoint_type = "knowledge_graph"
            elif "sql" in validated_url or "query" in validated_url:
                endpoint_type = "sql_exec"

            if log:
                log.debug(f"Endpoint type detected: {endpoint_type} for URL: {validated_url}")
                log.debug(f"Original payload before validation: {payload}")

            allowed_fields = get_allowed_fields_for_endpoint(endpoint_type) if endpoint_type else None
            payload = validate_request_payload(payload, allowed_fields)

            if log:
                log.debug(f"Payload after validation: {payload}")
        except ValueError as exc:
            if log:
                log.error({"action": "payload_validation_failed", "error": str(exc)})
            raise Exception(400, f"Payload validation failed: {str(exc)}", "")

    if params is not None:
        try:
            params = validate_request_payload(params)
        except ValueError as exc:
            if log:
                log.error({"action": "params_validation_failed", "error": str(exc)})
            raise Exception(400, f"Query parameter validation failed: {str(exc)}", "")

    # Create secure HTTP session with SSRF protection
    async with create_secure_http_session(timeout=request_timeout, ssl_context=ssl_context) as session:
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
                if log:
                    log.info({"action": "timed_request_success", "url": safe_url})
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
