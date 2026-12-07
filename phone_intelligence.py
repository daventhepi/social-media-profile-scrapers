"""Abstract Phone Intelligence client (server/CLI only: reads the API key from the environment)."""
try:
    import argparse
    import json
    import os
    import re
    from typing import Optional, TypedDict

    import requests
except ModuleNotFoundError:
    print("Please download dependencies from requirement.txt")

API_URL = "https://phoneintelligence.abstractapi.com/v1/"
API_KEY_ENV = "ABSTRACT_PHONE_INTELLIGENCE_API_KEY"
TIMEOUT_SECONDS = 10
_PHONE_RE = re.compile(r"^\+?[1-9]\d{6,14}$")  # E.164: up to 15 digits


class PhoneIntelligenceError(Exception):
    """Upstream failure (5xx, timeout, network, unexpected response)."""


class InvalidPhoneError(PhoneIntelligenceError):
    pass


class AuthenticationError(PhoneIntelligenceError):
    pass


class RateLimitError(PhoneIntelligenceError):
    """429 (too many requests) or 422 (quota reached)."""


class PhoneIntelligenceResult(TypedDict):
    # None means the API did not return the value; it is never guessed.
    phone_number: Optional[str]
    international_format: Optional[str]
    is_valid: Optional[bool]
    line_type: Optional[str]
    carrier: Optional[str]
    country_code: Optional[str]
    is_voip: Optional[bool]
    risk_level: Optional[str]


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
        # Bearer header keeps the key out of URLs and request logs.
        response = session.get(API_URL, params={"phone": phone},
                               headers={"Authorization": "Bearer {}".format(api_key)},
                               timeout=TIMEOUT_SECONDS)
    except requests.Timeout:
        raise PhoneIntelligenceError("request timed out after {}s".format(TIMEOUT_SECONDS))
    except requests.RequestException as ex:
        raise PhoneIntelligenceError("network error: {}".format(type(ex).__name__))

    status = response.status_code
    if status == 400:
        raise InvalidPhoneError("upstream rejected the phone number")
    if status == 401:
        raise AuthenticationError("API key missing or invalid")
    if status in (422, 429):
        raise RateLimitError("rate limit or quota reached (HTTP {})".format(status))
    if status != 200:
        raise PhoneIntelligenceError("upstream error (HTTP {})".format(status))
    try:
        data = response.json()
    except ValueError:
        raise PhoneIntelligenceError("upstream returned non-JSON response")
    if not isinstance(data, dict):
        raise PhoneIntelligenceError("upstream returned unexpected response")

    def block(name):
        value = data.get(name)
        return value if isinstance(value, dict) else {}

    return PhoneIntelligenceResult(
        phone_number=data.get("phone_number"),
        international_format=block("phone_format").get("international"),
        is_valid=block("phone_validation").get("is_valid"),
        line_type=block("phone_carrier").get("line_type"),
        carrier=block("phone_carrier").get("name"),
        country_code=block("phone_location").get("country_code"),
        is_voip=block("phone_validation").get("is_voip"),
        risk_level=block("phone_risk").get("risk_level"),
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument("phone", help="phone number, e.g. +14152007986")
    args = parser.parse_args()
    try:
        print(json.dumps(lookup(args.phone), indent=2))
    except PhoneIntelligenceError as ex:
        parser.exit(1, "{}: {}\n".format(type(ex).__name__, ex))
