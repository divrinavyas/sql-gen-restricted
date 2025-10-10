"""
Security configuration for allowed domains and SSRF protection.

This module defines the allowed domains and security settings for HTTP requests
to prevent SSRF attacks.
"""

import re
from typing import List

from app.utils.security_validator import AllowedDomain

IDENTIFIER_ALLOWLIST_REGEX = r"^[A-Za-z0-9_\-]+$"


def get_identifier_allowlist_pattern() -> re.Pattern:
    """Return compiled regex for identifiers used in downstream requests.

    Allows override via settings.identifier_allowlist_regex when provided.
    """

    try:
        from app.utils.keyvault_secrets import get_settings

        settings = get_settings()
        override_pattern = getattr(settings, "identifier_allowlist_regex", None)
        pattern = override_pattern or IDENTIFIER_ALLOWLIST_REGEX
    except Exception:
        pattern = IDENTIFIER_ALLOWLIST_REGEX

    return re.compile(pattern)


def get_allowed_domains_from_env() -> List[AllowedDomain]:
    """
    Get allowed domains from environment configuration.

    This function should be updated with the actual PepsiCo domain allowlist
    based on your organization's security requirements.

    Returns:
        List of allowed domains for HTTP requests
    """
    from app.utils.keyvault_secrets import get_settings

    settings = get_settings()
    allowed_domains = []

    # SQL Exec service domain
    if hasattr(settings, "sql_exec_hostname") and settings.sql_exec_hostname:
        try:
            from urllib.parse import urlparse

            parsed = urlparse(settings.sql_exec_hostname)
            if parsed.hostname:
                allowed_domains.append(AllowedDomain(domain=parsed.hostname, port=parsed.port, schemes=[parsed.scheme or "https"]))
        except Exception:
            pass

    # Knowledge Graph service domain
    if hasattr(settings, "kg_hostname") and settings.kg_hostname:
        try:
            from urllib.parse import urlparse

            parsed = urlparse(settings.kg_hostname)
            if parsed.hostname:
                allowed_domains.append(AllowedDomain(domain=parsed.hostname, port=parsed.port, schemes=[parsed.scheme or "https"]))
        except Exception:
            pass

    # PepGenX LLM service (if configured)
    if hasattr(settings, "restricted_pepgenx_hostname") and settings.restricted_pepgenx_hostname:
        try:
            from urllib.parse import urlparse

            parsed = urlparse(settings.restricted_pepgenx_hostname)
            if parsed.hostname:
                allowed_domains.append(AllowedDomain(domain=parsed.hostname, port=parsed.port, schemes=[parsed.scheme or "https"]))
        except Exception:
            pass

    # QA Backend service (if configured)
    if hasattr(settings, "qa_backend_hostname") and settings.qa_backend_hostname:
        try:
            from urllib.parse import urlparse

            parsed = urlparse(settings.qa_backend_hostname)
            if parsed.hostname:
                allowed_domains.append(AllowedDomain(domain=parsed.hostname, port=parsed.port, schemes=[parsed.scheme or "https"]))
        except Exception:
            pass

    # Summary Service (if configured)
    if hasattr(settings, "summary_service_hostname") and settings.summary_service_hostname:
        try:
            from urllib.parse import urlparse

            parsed = urlparse(settings.summary_service_hostname)
            if parsed.hostname:
                allowed_domains.append(AllowedDomain(domain=parsed.hostname, port=parsed.port, schemes=[parsed.scheme or "https"]))
        except Exception:
            pass

    # # --- LOCAL DEVELOPMENT ONLY: DO NOT COMMIT THIS BLOCK ---
    # allowed_domains.append(AllowedDomain(domain="localhost", schemes=["http", "https"]))
    # allowed_domains.append(AllowedDomain(domain="127.0.0.1", schemes=["http", "https"]))
    # # --- END LOCAL DEVELOPMENT BLOCK ---

    return allowed_domains


# Allowed request payload fields for different endpoints
ALLOWED_PAYLOAD_FIELDS = {
    "sql_exec": [
        "sql_query",
        "user_id",
        "conversation_id",
        "is_sdvs",
        "schema_name",
        # Additional fields discovered in codebase analysis
        "assumptions",
        "error",
        "is_empty",
        "response",
        "sql_query_label",
        "status",
        "user_query",
    ],
    "token_exchange": ["okta_token", "user_id", "conversation_id"],
    "knowledge_graph": [
        "search",
        "source_glossary_panel",
        "terms",
        "tables",
        "action_ref",
        "types_ref",
        "columns",
        "name",
        "schema_name",
        # Additional fields discovered in codebase analysis
        "action_type",
        "before_data",
        "business_types",  # Required for /api/v1/tlm/terms_for_business_types endpoint
        "conversation_id",
        "is_sdvs",
        "okta_token",
        "received_input",
        "service_name",
        "sql_query",
        "user_id",
        "validation_type",
        # TLM endpoint fields
        "glossary_id",
        "glossary_document",
        "update_description_only",
        "term",
        "description",
        "businessType",
        "synonyms",
        "isReviewed",
        "isPepProvided",
        "hidden",
        "summary",
        "sub_metrics",
        "term_definition",
        "calculated_by",
        "startindex",
        "endindex",
        "sort_by_ascending",
        "filter",
        "old_type",
        "new_type",
    ],
    "pepgenx_llm": [
        "prompt",
        "max_tokens",
        "temperature",
        "model",
        "messages",
        # Additional fields discovered in codebase analysis
        "custom_prompt",
        "frequency_penalty",
        "generation_model",
        "presence_penalty",
        "raw_response",
        "restricted_guardail_input",
        "restricted_guardail_output",
        "tools_choice",
        "top_p",
    ],
}


def get_allowed_fields_for_endpoint(endpoint_type: str) -> List[str]:
    """
    Get allowed payload fields for a specific endpoint type.

    Args:
        endpoint_type: Type of endpoint (sql_exec, token_exchange, etc.)

    Returns:
        List of allowed field names for the endpoint
    """
    return ALLOWED_PAYLOAD_FIELDS.get(endpoint_type, [])
