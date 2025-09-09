"""
Security configuration for allowed domains and SSRF protection.

This module defines the allowed domains and security settings for HTTP requests
to prevent SSRF attacks.
"""

from typing import List

from app.utils.security_validator import AllowedDomain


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
    if hasattr(settings, "knowledge_graph_hostname") and settings.knowledge_graph_hostname:
        try:
            from urllib.parse import urlparse

            parsed = urlparse(settings.knowledge_graph_hostname)
            if parsed.hostname:
                allowed_domains.append(AllowedDomain(domain=parsed.hostname, port=parsed.port, schemes=[parsed.scheme or "https"]))
        except Exception:
            pass

    # PepGenX LLM service (if configured)
    if hasattr(settings, "pepgenx_hostname") and settings.pepgenx_hostname:
        try:
            from urllib.parse import urlparse

            parsed = urlparse(settings.pepgenx_hostname)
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

    # Add common PepsiCo internal domains for Azure infrastructure
    pepsico_internal_domains = [
        # PepsiCo Azure internal domains
        AllowedDomain(domain="pep-cpgpt-cgf-backend.global.gw01.aks01.eus.nonprod.azure.intra.pepsico.com", schemes=["https"]),
        # Add other common PepsiCo internal patterns (should be reviewed by security team)
    ]

    # Add environment-specific domains if available
    if hasattr(settings, "environment"):
        env = getattr(settings, "environment", "").lower()
        if env in ["nonprod", "dev", "test"]:
            # Add additional non-production domains if needed
            pepsico_internal_domains.extend(
                [
                    # Add more nonprod domains here as needed
                ]
            )
        elif env in ["prod", "production"]:
            # Add production-specific domains
            pepsico_internal_domains.extend(
                [
                    # Add production domains here as needed
                ]
            )

    allowed_domains.extend(pepsico_internal_domains)

    # Development/testing domains (should be removed in production)
    if hasattr(settings, "environment") and settings.environment in ["dev", "test", "local"]:
        allowed_domains.extend(
            [
                AllowedDomain(domain="localhost", port=8000, schemes=["http", "https"]),
                AllowedDomain(domain="127.0.0.1", port=8000, schemes=["http", "https"]),
                AllowedDomain(domain="localhost", port=8080, schemes=["http", "https"]),
                AllowedDomain(domain="127.0.0.1", port=8080, schemes=["http", "https"]),
            ]
        )

    # TODO: Add actual PepsiCo production domains here
    # Example production domains (replace with actual domains):
    # allowed_domains.extend([
    #     AllowedDomain(domain="api.pepsico.internal", schemes=["https"]),
    #     AllowedDomain(domain="databricks.pepsico.internal", schemes=["https"]),
    #     AllowedDomain(domain="knowledgegraph.pepsico.internal", schemes=["https"]),
    # ])

    return allowed_domains


# Allowed request payload fields for different endpoints
ALLOWED_PAYLOAD_FIELDS = {
    "sql_exec": ["sql_query", "user_id", "conversation_id", "is_sdvs", "schema_name"],
    "token_exchange": ["okta_token", "user_id", "conversation_id"],
    "knowledge_graph": ["search", "source_glossary_panel", "terms", "tables", "action_ref", "types_ref", "columns", "name", "schema_name"],
    "pepgenx_llm": ["prompt", "max_tokens", "temperature", "model", "messages"],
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
