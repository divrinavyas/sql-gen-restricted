"""
Security validation utilities for preventing SSRF and other security vulnerabilities.

This module provides comprehensive input validation and URL sanitization to prevent
Server-Side Request Forgery (SSRF) attacks and other security vulnerabilities.
"""

import ipaddress
import json
import re
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from pydantic import BaseModel, Field, field_validator

from app.utils.logger import get_logger

logger = get_logger()


class AllowedDomain(BaseModel):
    """Model for allowed domain configuration."""

    domain: str = Field(..., description="Domain name (e.g., api.example.com)")
    port: Optional[int] = Field(None, description="Allowed port (optional)")
    schemes: List[str] = Field(default=["https"], description="Allowed schemes")

    @field_validator("domain")
    @classmethod
    def validate_domain(cls, v):
        """Validate domain format."""
        if not re.match(r"^[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?(\.[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?)*$", v):
            raise ValueError(f"Invalid domain format: {v}")
        return v.lower()

    @field_validator("schemes")
    @classmethod
    def validate_schemes(cls, v):
        """Validate allowed schemes."""
        allowed_schemes = ["http", "https"]
        for scheme in v:
            if scheme.lower() not in allowed_schemes:
                raise ValueError(f"Unsupported scheme: {scheme}")
        return [scheme.lower() for scheme in v]


class SecurityValidator:
    """
    Security validator for HTTP requests and URLs to prevent SSRF attacks.

    This class implements allowlist-based validation for URLs and provides
    secure request parameter validation.
    """

    def __init__(self):
        """Initialize the security validator with default allowed domains."""
        logger.info("Initializing Security Validator")
        self.allowed_domains = self._get_default_allowed_domains()
        self.identifier_pattern = self._get_identifier_pattern()
        logger.info(f"Security Validator initialized with {len(self.allowed_domains)} allowed domains")

        # Log all configured domains at startup
        for i, domain in enumerate(self.allowed_domains):
            logger.info(f"   [{i + 1}] {domain.domain} (schemes: {domain.schemes}, port: {domain.port})")

    def _get_default_allowed_domains(self) -> List[AllowedDomain]:
        """Get default allowed domains for PepsiCo services."""
        try:
            logger.debug("Loading allowed domains from security configuration")
            from app.config.security_config import get_allowed_domains_from_env

            domains = get_allowed_domains_from_env()
            logger.info(f"Loaded {len(domains)} domains from security configuration")
            return domains
        except ImportError:
            # Fallback if security_config is not available
            logger.warning("Security config not found, using fallback domains")
            fallback_domains = [
                AllowedDomain(domain="localhost", port=8000, schemes=["http", "https"]),
                AllowedDomain(domain="127.0.0.1", port=8000, schemes=["http", "https"]),
            ]
            logger.warning(f"Using {len(fallback_domains)} fallback domains")
            return fallback_domains

    def _get_identifier_pattern(self) -> re.Pattern:
        """Load identifier regex pattern from security configuration."""
        try:
            logger.debug("Loading identifier allowlist pattern from security configuration")
            from app.config.security_config import get_identifier_allowlist_pattern

            pattern = get_identifier_allowlist_pattern()
            if isinstance(pattern, re.Pattern):
                return pattern
            return re.compile(str(pattern))
        except ImportError:
            logger.warning("Security config not found, using default identifier pattern")
        except Exception as exc:
            logger.warning(f"Failed to load identifier pattern from configuration: {exc}")

        return re.compile(r"^[A-Za-z0-9_\-]+$")

    def add_allowed_domain(self, domain: AllowedDomain) -> None:
        """Add an allowed domain to the allowlist."""
        logger.info(f"Adding new allowed domain: {domain.domain}")
        logger.debug(f"   Domain details - schemes: {domain.schemes}, port: {domain.port}")
        self.allowed_domains.append(domain)
        logger.info(f"Domain added successfully. Total domains: {len(self.allowed_domains)}")

    def validate_identifier(self, value: Any, field_name: str, allow_empty: bool = False) -> str:
        """Validate identifier strings used in downstream SQL or HTTP requests."""
        if value is None:
            if allow_empty:
                return ""
            raise ValueError(f"{field_name} cannot be None")

        value_str = str(value).strip()
        if not value_str:
            if allow_empty:
                return ""
            raise ValueError(f"{field_name} cannot be empty")

        if not self.identifier_pattern.fullmatch(value_str):
            logger.error(
                {
                    "action": "validate_identifier",
                    "field": field_name,
                    "value": value_str,
                    "message": "Identifier rejected by allowlist pattern",
                }
            )
            raise ValueError(f"Invalid characters detected in {field_name}")

        return value_str

    def is_private_ip(self, ip_str: str) -> bool:
        """Check if an IP address is private/internal."""
        try:
            ip = ipaddress.ip_address(ip_str)
            return ip.is_private or ip.is_loopback or ip.is_link_local
        except ValueError:
            return False

    def validate_url(self, url: str) -> tuple[bool, str]:
        """
        Validate a URL against the allowlist.

        Args:
            url: The URL to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            parsed = urlparse(url)

            # Check scheme
            if not parsed.scheme:
                return False, "URL must include a scheme (http/https)"

            if parsed.scheme.lower() not in ["http", "https"]:
                return False, f"Unsupported scheme: {parsed.scheme}"

            # Check hostname
            if not parsed.hostname:
                return False, "URL must include a hostname"

            # Log detailed validation information
            logger.info(f"Validating URL: {url}")
            logger.info(f"Parsed hostname: {parsed.hostname}, scheme: {parsed.scheme}, port: {parsed.port}")
            logger.debug(f"Total allowed domains configured: {len(self.allowed_domains)}")

            # Log all configured allowed domains for debugging
            for i, domain in enumerate(self.allowed_domains):
                logger.debug(f"Allowed domain [{i + 1}]: {domain.domain} (schemes: {domain.schemes}, port: {domain.port})")

            # Check for IP addresses and prevent access to private networks
            try:
                if self.is_private_ip(parsed.hostname):
                    # Allow localhost/127.0.0.1 only if explicitly in allowlist
                    if not any(domain.domain in ["localhost", "127.0.0.1"] for domain in self.allowed_domains):
                        return False, "Access to private/internal IP addresses is not allowed"
            except ValueError:
                # Not an IP address, continue with domain validation
                pass

            # Check against allowlist
            logger.debug(f"Checking {parsed.hostname} against {len(self.allowed_domains)} allowed domains")
            for i, allowed_domain in enumerate(self.allowed_domains):
                logger.debug(f"Comparing with allowed domain [{i + 1}]: {allowed_domain.domain}")
                if self._matches_domain(parsed, allowed_domain):
                    logger.info(f"URL validation SUCCESS: {parsed.hostname} matches allowed domain {allowed_domain.domain}")
                    return True, ""
                else:
                    logger.debug(f"No match with domain {allowed_domain.domain}")

            logger.warning(f"URL validation FAILED: Domain {parsed.hostname} not in allowlist")
            logger.info(f"Available allowed domains: {[d.domain for d in self.allowed_domains]}")
            return False, f"Domain not in allowlist: {parsed.hostname}"

        except Exception as e:
            return False, f"Invalid URL format: {str(e)}"

    def _matches_domain(self, parsed_url, allowed_domain: AllowedDomain) -> bool:
        """Check if a parsed URL matches an allowed domain."""
        logger.debug("Domain matching check:")
        logger.debug(f"   URL: {parsed_url.hostname}:{parsed_url.port} ({parsed_url.scheme})")
        logger.debug(f"   Allowed: {allowed_domain.domain}:{allowed_domain.port} ({allowed_domain.schemes})")

        # Check scheme
        if parsed_url.scheme.lower() not in allowed_domain.schemes:
            logger.debug(f"   Scheme mismatch: {parsed_url.scheme} not in {allowed_domain.schemes}")
            return False

        # Check domain
        if parsed_url.hostname.lower() != allowed_domain.domain.lower():
            logger.debug(f"   Domain mismatch: {parsed_url.hostname.lower()} != {allowed_domain.domain.lower()}")
            return False

        # Check port if specified
        if allowed_domain.port is not None:
            url_port = parsed_url.port
            if parsed_url.scheme.lower() == "https" and url_port is None:
                url_port = 443
            elif parsed_url.scheme.lower() == "http" and url_port is None:
                url_port = 80

            if url_port != allowed_domain.port:
                logger.debug(f"   Port mismatch: {url_port} != {allowed_domain.port}")
                return False
            else:
                logger.debug(f"   Port match: {url_port}")
        else:
            logger.debug("   Port check skipped (allowed domain has no specific port)")

        logger.debug("   Full domain match successful!")
        return True

    def sanitize_url_parameters(self, url: str, allowed_params: Optional[List[str]] = None) -> str:
        """
        Sanitize URL parameters by removing potentially dangerous ones.

        Args:
            url: The URL to sanitize
            allowed_params: List of allowed parameter names (optional)

        Returns:
            Sanitized URL
        """
        try:
            parsed = urlparse(url)

            if not parsed.query:
                return url

            query_params = parse_qs(parsed.query, keep_blank_values=False)

            if allowed_params:
                # Keep only allowed parameters
                sanitized_params = {k: v for k, v in query_params.items() if k in allowed_params}
            else:
                # Remove potentially dangerous parameters
                dangerous_params = ["url", "redirect", "next", "return", "returnUrl", "callback", "continue", "dest", "destination", "goto", "target", "forward"]
                sanitized_params = {k: v for k, v in query_params.items() if k.lower() not in [p.lower() for p in dangerous_params]}

            # Rebuild query string
            sanitized_query = urlencode(sanitized_params, doseq=True)

            # Rebuild URL
            sanitized_parsed = parsed._replace(query=sanitized_query)
            return urlunparse(sanitized_parsed)

        except Exception as e:
            logger.error(f"Error sanitizing URL parameters: {e}")
            return url

    def validate_request_data(self, data: Dict[str, Any], allowed_fields: Optional[List[str]] = None) -> tuple[bool, str, Dict[str, Any]]:
        """
        Validate and sanitize request data.

        Args:
            data: Request data dictionary
            allowed_fields: List of allowed field names (optional)

        Returns:
            Tuple of (is_valid, error_message, sanitized_data)
        """
        try:
            if not isinstance(data, dict):
                return False, "Request data must be a dictionary", {}

            sanitized_data = {}

            for key, value in data.items():
                # Check allowed fields
                if allowed_fields and key not in allowed_fields:
                    continue

                # Sanitize string values
                if isinstance(value, str):
                    # Remove potential script injection patterns
                    if self._contains_malicious_patterns(value):
                        logger.warning(f"Potentially malicious content detected in field '{key}': {value}")
                        continue

                    sanitized_data[key] = self._sanitize_string(value)
                elif isinstance(value, (int, float, bool)):
                    sanitized_data[key] = value
                elif isinstance(value, (list, dict)):
                    # Recursively validate nested structures
                    if isinstance(value, list):
                        sanitized_list = []
                        for item in value:
                            if isinstance(item, str):
                                if not self._contains_malicious_patterns(item):
                                    sanitized_list.append(self._sanitize_string(item))
                            else:
                                sanitized_list.append(item)
                        sanitized_data[key] = sanitized_list
                    else:
                        # For dict, recursively validate
                        is_valid, error_msg, sanitized_nested = self.validate_request_data(value, allowed_fields)
                        if is_valid:
                            sanitized_data[key] = sanitized_nested
                else:
                    sanitized_data[key] = value

            return True, "", sanitized_data

        except Exception as e:
            return False, f"Error validating request data: {str(e)}", {}

    def _contains_malicious_patterns(self, text: str) -> bool:
        """Check if text contains potentially malicious patterns."""
        malicious_patterns = [
            r"<script[\s\S]*?>[\s\S]*?</script>",  # Script tags
            r"javascript:",  # JavaScript protocol
            r"data:.*base64",  # Data URLs with base64
            r"vbscript:",  # VBScript protocol
            r"on\w+\s*=",  # Event handlers
            r"eval\s*\(",  # eval() calls
            r"expression\s*\(",  # CSS expressions
        ]

        text_lower = text.lower()
        for pattern in malicious_patterns:
            if re.search(pattern, text_lower, re.IGNORECASE):
                return True

        return False

    def _sanitize_string(self, text: str) -> str:
        """Sanitize a string by removing/encoding dangerous characters."""
        if not isinstance(text, str):
            return text

        # Remove null bytes
        text = text.replace("\x00", "")

        # Limit length to prevent DoS
        max_length = 10000
        if len(text) > max_length:
            text = text[:max_length]
            logger.warning(f"String truncated to {max_length} characters")

        return text


# Global validator instance
_security_validator = None


def get_security_validator() -> SecurityValidator:
    """Get the global security validator instance."""
    global _security_validator
    if _security_validator is None:
        _security_validator = SecurityValidator()
    return _security_validator


def validate_url_for_request(url: str) -> str:
    """
    Validate a URL before making an HTTP request.

    Args:
        url: The URL to validate

    Returns:
        The validated URL

    Raises:
        ValueError: If the URL is not allowed
    """
    logger.info(f"Starting URL validation for: {url}")
    validator = get_security_validator()
    is_valid, error_message = validator.validate_url(url)

    if not is_valid:
        logger.error(f"URL validation REJECTED: {url} - Reason: {error_message}")
        raise ValueError(f"URL validation failed: {error_message}")

    # Sanitize URL parameters
    sanitized_url = validator.sanitize_url_parameters(url)

    if sanitized_url != url:
        logger.info(f"URL parameters sanitized: {url} -> {sanitized_url}")
    else:
        logger.info(f"URL validation APPROVED: {url}")

    return sanitized_url


def validate_request_payload(payload: Any, allowed_fields: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Validate and sanitize request payload.

    Args:
        payload: The payload to validate (can be a dictionary, Pydantic model, or JSON-serializable object)
        allowed_fields: List of allowed field names (optional)

    Returns:
        Sanitized payload

    Raises:
        ValueError: If validation fails
    """
    if payload is None:
        logger.debug("Empty payload received, returning empty dict")
        return {}

    # Convert payload to dictionary if needed
    try:
        if isinstance(payload, list):
            # Handle list of items by converting each item to dict if needed
            payload_list = []
            for item in payload:
                if hasattr(item, "model_dump"):
                    payload_list.append(item.model_dump())
                elif hasattr(item, "dict"):
                    payload_list.append(item.dict())
                elif isinstance(item, dict):
                    payload_list.append(item)
                else:
                    logger.warning(f"Skipping invalid list item type: {type(item)}")
            return payload_list  # Return the list directly for list inputs
        elif hasattr(payload, "model_dump"):
            # New Pydantic v2.x style
            payload_dict = payload.model_dump()
        elif hasattr(payload, "dict"):
            # Old Pydantic v1.x style
            payload_dict = payload.dict()
        elif isinstance(payload, dict):
            payload_dict = payload
        elif isinstance(payload, (str, bytes)):
            # Handle JSON string
            try:
                payload_dict = json.loads(payload)
                if not isinstance(payload_dict, dict):
                    raise ValueError("JSON payload must decode to a dictionary")
            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON payload: {e}")
                raise ValueError(f"Invalid JSON payload: {e}")
        else:
            # Try converting to dict if object has __dict__ attribute
            payload_dict = getattr(payload, "__dict__", None)
            if payload_dict is None:
                logger.error(f"Unsupported payload type: {type(payload)}")
                raise ValueError(f"Unsupported payload type: {type(payload)}")
    except Exception as e:
        logger.error(f"Error converting payload to dictionary: {e}")
        raise ValueError(f"Error converting payload to dictionary: {str(e)}")

    if not isinstance(payload_dict, dict):
        logger.error(f"Invalid payload type after conversion: {type(payload_dict)}")
        raise ValueError("Payload must be convertible to a dictionary")

    logger.info(f"Validating request payload with {len(payload_dict)} fields")
    if allowed_fields:
        logger.debug(f"   Allowed fields: {allowed_fields}")

    # If we got here, we're dealing with a dictionary type payload
    validator = get_security_validator()
    is_valid, error_message, sanitized_payload = validator.validate_request_data(payload_dict, allowed_fields)

    if not is_valid:
        logger.error(f"Payload validation FAILED: {error_message}")
        raise ValueError(f"Payload validation failed: {error_message}")

    if isinstance(sanitized_payload, dict):
        logger.info(f"Payload validation SUCCESS: {len(sanitized_payload)}/{len(payload_dict)} fields approved")
    else:
        logger.info("Payload validation SUCCESS")
    return sanitized_payload


def validate_identifier_value(value: Any, field_name: str, allow_empty: bool = False) -> str:
    """Validate identifier strings using the global security validator."""

    validator = get_security_validator()
    return validator.validate_identifier(value, field_name, allow_empty=allow_empty)


def validate_response_data(response_data: Any, key: str, default_value: Any = None) -> Any:
    """
    Safely validate and extract data from HTTP response objects to prevent SSRF vulnerabilities.

    Args:
        response_data: The response data object (should be a dictionary)
        key: The key to extract from the response
        default_value: Default value to return if key is not found or validation fails

    Returns:
        The extracted value or default_value if validation fails

    Example:
        # Safe extraction from HTTP response
        data = validate_response_data(response_json, "data", [])
        token = validate_response_data(response_data, "microsoft_token", "")
    """
    try:
        logger.debug(f"Validating response data for key: '{key}'")

        # Validate that response_data is a dictionary
        if not isinstance(response_data, dict):
            logger.warning(f"Response data is not a dictionary, type: {type(response_data)}")
            return default_value

        # Validate that the key exists in the response
        if key not in response_data:
            logger.warning(f"Key '{key}' not found in response data. Available keys: {list(response_data.keys())}")
            return default_value

        # Return the value
        extracted_value = response_data.get(key, default_value)
        logger.debug(f"Successfully extracted '{key}' from response data")
        return extracted_value

    except Exception as e:
        logger.error(f"Error validating response data for key '{key}': {e}")
        return default_value
