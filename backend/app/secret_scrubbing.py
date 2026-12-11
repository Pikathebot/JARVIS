"""Remove credential-shaped text before it crosses prompt and storage boundaries."""

import re
from typing import Any

REDACTED = "[redacted]"

_AUTH = re.compile(r"(?i)(\b(?:proxy-)?authorization[\"']?\s*[:=]\s*[\"']?(?:bearer|basic)\s+)[^\s\"',;]+")
_SECRET_LABEL = (
    r"(?:api[-_ ]?key|access[-_ ]?token|refresh[-_ ]?token|client[-_ ]?secret|password|passwd|secret|token)"
)
_QUOTED_SECRET = re.compile(
    rf"(?i)(\b{_SECRET_LABEL}[\"']?\s*[:=]\s*)([\"'])(?:\\.|(?!\2)[^\\\r\n])*\2"
)
_LABELED = re.compile(
    rf"(?i)(\b{_SECRET_LABEL}[\"']?\s*[:=]\s*[\"']?)"
    r"([^\s\"',;&<>\[\](){}`]+)([.(\[]?)"
)
_URL_AUTH = re.compile(r"(\b[a-zA-Z][a-zA-Z0-9+.-]*://)[^\s/@:]+:[^\s/@]+@")
_PROVIDER_KEY = re.compile(
    r"\b(?:sk-(?:proj-|ant-)?[A-Za-z0-9_-]{16,}|(?:gh[pousr]_|github_pat_|hf_|xox[baprs]-)"
    r"[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{35}|(?:AKIA|ASIA)[A-Z0-9]{16})(?![\w-])"
)
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
_PASSCODE = re.compile(
    r"(?i)(\b(?:otp|passcode|verification code|security code|one[- ]time code)"
    r"\s*(?:is\s+|[:=]\s*)?)[0-9]{6}\b"
)
_CARD = re.compile(r"(?<![\w0-9-])(?:[0-9][ -]?){12,18}[0-9](?![\w0-9-])")
_SECRET_FIELD = re.compile(
    r"(?i)(?:authorization|proxy[-_]authorization|api[-_]?key|access[-_]?token|"
    r"refresh[-_]?token|client[-_]?secret|password|passwd|secret|token|otp|passcode)"
)


def _scrub_card(match: re.Match[str]) -> str:
    value = match[0]
    digits = [int(char) for char in value if char.isdigit()]
    doubled = [digit * 2 for digit in digits[-2::-2]]
    if len(set(digits)) > 1 and (sum(digits[::-2]) + sum(d - 9 if d > 9 else d for d in doubled)) % 10 == 0:
        return REDACTED
    return value


def _scrub_labeled(match: re.Match[str]) -> str:
    """Only a value that looks like a secret: code (`token = settings.api_token`, `secret: return`) and plain
    numbers (`max token: 4096`) stay, or a file read back would be written out with the placeholder in it."""
    label, value, after = match.groups()
    code_like = after or "." in value
    secret_like = len(value) >= 20 or (
        len(value) >= 6 and any(c.isalpha() for c in value) and any(c.isdigit() for c in value)
    )
    return match[0] if code_like or not secret_like else label + REDACTED + after


def scrub_text(text: str) -> str:
    text = _AUTH.sub(r"\g<1>" + REDACTED, text)
    text = _QUOTED_SECRET.sub(r"\g<1>\g<2>" + REDACTED + r"\g<2>", text)
    text = _LABELED.sub(_scrub_labeled, text)
    text = _URL_AUTH.sub(r"\g<1>" + REDACTED + "@", text)
    text = _PROVIDER_KEY.sub(REDACTED, text)
    text = _JWT.sub(REDACTED, text)
    text = _PASSCODE.sub(r"\g<1>" + REDACTED, text)
    return _CARD.sub(_scrub_card, text)


def scrub_data(value: Any) -> Any:
    if isinstance(value, str):
        # An image data URL contains encoded pixels, not prompt text.
        return value if value.startswith("data:image/") else scrub_text(value)
    if isinstance(value, dict):
        return {
            key: REDACTED if isinstance(key, str) and _SECRET_FIELD.fullmatch(key) else scrub_data(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [scrub_data(item) for item in value]
    return value
