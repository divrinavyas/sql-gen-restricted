import pytest

from app.utils.security_validator import validate_identifier_value


@pytest.mark.parametrize(
    "identifier",
    [
        "finance",
        "FINANCE_2025",
        "schema-01",
    ],
)
def test_validate_identifier_value_accepts_allowlisted_characters(identifier):
    assert validate_identifier_value(identifier, "test_field") == identifier


@pytest.mark.parametrize(
    "identifier",
    [
        "finance/../../etc/passwd",
        "finance$",
        "invalid value",
        "",
        None,
    ],
)
def test_validate_identifier_value_rejects_disallowed_characters(identifier):
    with pytest.raises(ValueError):
        validate_identifier_value(identifier, "test_field")
