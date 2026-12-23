"""Deterministic, stdlib-only secret redaction for parsed sessions.

Runs upstream in ``vault.load_all()`` before caching, Markdown rendering,
local web serving, or optional ``--enrich`` requests.
"""

from __future__ import annotations

import re
from typing import Any

__all__ = ["redact_text", "redact_session"]

_PLACEHOLDER_WORDS = (
    "your-api-key",
    "your_api_key",
    "your-token",
    "your_token",
    "placeholder",
    "example",
    "changeme",
    "dummy",
    "sample",
)

_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.S,
)
_URL_CRED_RE = re.compile(
    r"(\b[a-zA-Z][a-zA-Z0-9+.\-]*://)([^/\s:@?#]+):([^/\s@?#]+)@"
)
_BEARER_RE = re.compile(r"(\bBearer\s+)([A-Za-z0-9._\-+/=]{16,})", re.I)

_PREFIX_RULES = (
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "[REDACTED:GITHUB_PAT]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "[REDACTED:GITHUB_TOKEN]"),
    (re.compile(r"\bsk-(?:ant|proj)-[A-Za-z0-9_\-]{16,}\b"), "[REDACTED:API_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"), "[REDACTED:API_KEY]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{28,}\b"), "[REDACTED:GOOGLE_KEY]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED:AWS_KEY]"),
    (
        re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\b"),
        "[REDACTED:JWT]",
    ),
)

_ASSIGN_RE = re.compile(
    r"(\b[A-Za-z0-9_]*(?:api[_-]?key|secret|password|passwd|access[_-]?token|auth[_-]?token|token)\s*[:=]\s*)"
    r"([\"']?)([A-Za-z0-9._\-+/=@!$%^&*#~|?:]{8,})\2",
    re.I,
)

_NON_SECRET_KEY_RE = re.compile(
    r"(?:must[-_]?change[-_]?password|require[-_]?password|enable[-_]?password|has[-_]?password|is[-_]?secret)$",
    re.I,
)

_CODE_VALUE_RE = re.compile(
    r"^(?:\$\{?.+\}?|<.+>|\[REDACTED:[A-Z_]+\]|os\.environ\b|getenv\(|sha256\(|process\.env\b|env\.|none$|null$|true$|false$)",
    re.I,
)


def _is_placeholder(val: str) -> bool:
    if not val:
        return True
    low = val.lower()
    if low.startswith("[redacted:") or _CODE_VALUE_RE.match(val):
        return True
    if any(w in low for w in _PLACEHOLDER_WORDS):
        return True
    if "demo" in low and ("example" in low or "placeholder" in low):
        return True
    # Repeated single-char masks like sk-xxxxxxxxxxxxxxxx or 0000000000000000
    body = val
    for prefix in ("github_pat_", "sk-proj-", "sk-ant-", "sk-", "ghp_", "gho_", "ghu_", "ghs_", "ghr_", "AIza", "AKIA"):
        if val.startswith(prefix):
            body = val[len(prefix):]
            break
    core = re.sub(r"[-_]", "", body)
    if len(core) >= 8 and len(set(core.lower())) <= 2:
        return True
    # Plain integers (e.g., max_tokens = 12345678) are not secrets
    if core.isdigit():
        return True
    return False


def _replace_prefix(tag: str):
    def _sub(match: re.Match) -> str:
        val = match.group(0)
        return val if _is_placeholder(val) else tag
    return _sub


def _replace_bearer(match: re.Match) -> str:
    head, val = match.group(1), match.group(2)
    return match.group(0) if _is_placeholder(val) else f"{head}[REDACTED:BEARER]"


def _replace_url_cred(match: re.Match) -> str:
    scheme, user, pw = match.group(1), match.group(2), match.group(3)
    if _is_placeholder(pw):
        return match.group(0)
    return f"{scheme}{user}:[REDACTED:URL_CRED]@"


def _replace_assign(match: re.Match) -> str:
    head, quote, val = match.group(1), match.group(2), match.group(3)
    key_name = re.split(r"[\s:=]", head, maxsplit=1)[0]
    if _NON_SECRET_KEY_RE.search(key_name):
        return match.group(0)
    # Skip function calls or dotted attribute accesses (e.g. os.environ.get(...))
    if "(" in val or ")" in val or _is_placeholder(val):
        return match.group(0)
    if val.startswith("http://") or val.startswith("https://"):
        return match.group(0)
    return f"{head}{quote}[REDACTED:SECRET]{quote}"


def redact_text(text: str) -> str:
    """Return ``text`` with likely credentials replaced by stable markers."""
    if not text:
        return text
    out = _PRIVATE_KEY_RE.sub("[REDACTED:PRIVATE_KEY]", text)
    out = _URL_CRED_RE.sub(_replace_url_cred, out)
    out = _BEARER_RE.sub(_replace_bearer, out)
    for pat, tag in _PREFIX_RULES:
        out = pat.sub(_replace_prefix(tag), out)
    out = _ASSIGN_RE.sub(_replace_assign, out)
    return out


def _redact_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return redact_text(obj)
    if isinstance(obj, list):
        return [_redact_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _redact_obj(v) for k, v in obj.items()}
    return obj


def redact_session(session) -> None:
    """Redact credentials in-place across all text fields of a ``Session``."""
    if session is None:
        return
    if session.title:
        session.title = redact_text(session.title)
    for turn in session.turns or ():
        if turn.prompt:
            turn.prompt = redact_text(turn.prompt)
        if turn.reply:
            turn.reply = redact_text(turn.reply)
        for tu in turn.tools or ():
            if tu.summary:
                tu.summary = redact_text(tu.summary)
            if tu.error:
                tu.error = redact_text(tu.error)
    if session.meta:
        session.meta = _redact_obj(session.meta)
