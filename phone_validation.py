"""Abstract Phone Validation client (server/CLI only: reads the API key from the environment)."""
try:
    import argparse
    import json
    import os
    import re
    from typing import Optional, TypedDict

    import requests
except ModuleNotFoundError:
    print("Please download dependencies from requirement.txt")

API_URL = "https://phonevalidation.abstractapi.com/v1/"
API_KEY_ENV = "ABSTRACT_PHONE_VALIDATION_API_KEY"
TIMEOUT_SECONDS = 10
_PHONE_RE = re.compile(r"^\+?[1-9]\d{6,14}$")  # E.164: up to 15 digits


class PhoneValidationError(Exception):
    """Upstream failure (5xx, timeout, network, unexpected response)."""


class InvalidPhoneError(PhoneValidationError):
    pass


class AuthenticationError(PhoneValidationError):
    pass


class RateLimitError(PhoneValidationError):
    """429 (too many requests) or 422 (quota reached)."""


class PhoneValidationResult(TypedDict):
    # None means the API did not return the value; it is never guessed.
    phone_number: Optional[str]
    international_format: Optional[str]
    local_format: Optional[str]
    is_valid: Optional[bool]
    line_type: Optional[str]
    carrier: Optional[str]
    country_code: Optional[str]
    location: Optional[str]


def normalize_phone(phone):
    """Strip common separators and check E.164 shape; raise InvalidPhoneError otherwise."""
    if not isinstance(phone, str):
        raise InvalidPhoneError("phone must be a string")
    cleaned = re.sub(r"[\s\-().]", "", phone)
    if not _PHONE_RE.match(cleaned):
        raise InvalidPhoneError("phone must be 7-15 digits, optionally starting with +")
    return cleaned


def lookup(phone, session=requests):
    phone = normalize_phone(phone)
    api_key = os.environ.get(API_KEY_ENV)
    if not api_key:
        raise AuthenticationError("{} is not set".format(API_KEY_ENV))
    try:
        # This API only accepts the key as a query param; errors below never echo the URL.
        response = session.get(API_URL, params={"api_key": api_key, "phone": phone},
                               timeout=TIMEOUT_SECONDS)
    except requests.Timeout:
        raise PhoneValidationError("request timed out after {}s".format(TIMEOUT_SECONDS))
    except requests.RequestException as ex:
        raise PhoneValidationError("network error: {}".format(type(ex).__name__))

    status = response.status_code
    if status == 400:
        raise InvalidPhoneError("upstream rejected the phone number")
    if status == 401:
        raise AuthenticationError("API key missing or invalid")
    if status in (422, 429):
        raise RateLimitError("rate limit or quota reached (HTTP {})".format(status))
    if status != 200:
        raise PhoneValidationError("upstream error (HTTP {})".format(status))
    try:
        data = response.json()
    except ValueError:
        raise PhoneValidationError("upstream returned non-JSON response")
    if not isinstance(data, dict):
        raise PhoneValidationError("upstream returned unexpected response")

    def block(name):
        value = data.get(name)
        return value if isinstance(value, dict) else {}

    return PhoneValidationResult(
        phone_number=data.get("phone"),
        international_format=block("format").get("international"),
        local_format=block("format").get("local"),
        is_valid=data.get("valid"),
        line_type=data.get("type"),
        carrier=data.get("carrier"),
        country_code=block("country").get("code"),
        location=data.get("location"),
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument("phone", help="phone number, e.g. +14152007986")
    args = parser.parse_args()
    try:
        print(json.dumps(lookup(args.phone), indent=2))
    except PhoneValidationError as ex:
        parser.exit(1, "{}: {}\n".format(type(ex).__name__, ex))
