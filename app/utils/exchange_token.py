import traceback

import aiohttp

from app.services import get_ssl_context
from app.utils.keyvault_secrets import get_settings
from app.utils.security_validator import validate_request_payload, validate_response_data, validate_url_for_request

settings = get_settings()


async def exchange_token(bearer_token: str, user_id: str, conversation_id: str, logger):
    """
    Exchanges an Okta bearer token for a Microsoft token using the SQL-Exec service.

    Args:
        bearer_token: The Okta token to exchange
        user_id: The user ID for the token exchange
        conversation_id: The conversation ID for tracking purposes
        logger: Logger instance for logging

    Returns:
        str: The Microsoft token for Databricks authentication
    """
    try:
        logger.info("Initiating token exchange with SQL-Exec service")
        sql_exec_host = settings.sql_exec_hostname
        exchange_token_url = f"{sql_exec_host}/api/v1/exchange_token"

        # Validate URL before making request
        try:
            validated_url = validate_url_for_request(exchange_token_url)
        except ValueError as e:
            logger.error(f"URL validation failed for token exchange: {e}")
            return None

        payload = {
            "okta_token": bearer_token,
            "user_id": user_id,
            "conversation_id": conversation_id,
        }

        # Validate payload
        try:
            from app.config.security_config import get_allowed_fields_for_endpoint

            allowed_fields = get_allowed_fields_for_endpoint("token_exchange")
            payload = validate_request_payload(payload, allowed_fields)
        except ValueError as e:
            logger.error(f"Payload validation failed for token exchange: {e}")
            return None

        ssl_context = get_ssl_context()

        async with aiohttp.ClientSession() as session:
            async with session.post(validated_url, json=payload, ssl=ssl_context) as response:
                if response.status != 200:
                    logger.error(f"Token exchange failed with status {response.status}")
                    error_detail = await response.text()
                    logger.error(f"Error details: {error_detail}")
                    return None

                response_data = await response.json()
                microsoft_token = validate_response_data(response_data, "microsoft_token", "")
                logger.info("Token exchange completed successfully")
                return microsoft_token
    except Exception as e:
        logger.error(f"Error during token exchange: {str(e)}")
        logger.error(traceback.format_exc())
        return None
