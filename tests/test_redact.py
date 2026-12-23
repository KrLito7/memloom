"""4D secret redaction evaluation suite (synthetic values only).

Dimensions:
1. Recall: real-looking secret formats are redacted.
2. Precision: placeholders, SHA-1, UUIDs, paths and ordinary identifiers stay intact.
3. Structure & idempotency: all Session fields, multi-secret lines, repeat calls.
4. End-to-end: built vault cache and markdown pages contain zero plaintext leaks,
   and incremental rebuild stays a no-op.
"""

from __future__ import annotations

import json
import os
import unittest

from memloom.model import Session, ToolUse, Turn
from memloom.state import STATE_VERSION, Cache
from memloom.vault import build

from ._helpers import mktemp


def _synthetic_secrets():
    """Construct fake credential-shaped strings at runtime."""
    return {
        "sk_openai": "sk-" + "AbCdEf1234567890" + "GhIjKlMnOpQrStUvWxYz",
        "sk_proj": "sk-proj-" + "ZxCvBn0987654321" + "AsDfGhJkLmQwErTy",
        "sk_ant": "sk-ant-api03-" + "Ab12Cd34Ef56Gh78Ij90" + "KlMnOpQr",
        "ghp": "ghp_" + "AbCdEf1234567890" + "MnOpQrStUvWxYz123456",
        "gh_pat": "github_pat_" + "11ABCDEFG0" + "_" + "aBcDeFgHiJkLmNoPqRsTuVwXyZ012345",
        "google": "AIza" + "SyAbCdEfGhIjKlMnOpQrStUvWxYz0123456",
        "aws": "AKIA" + "0123456789ABCDEF",
        "jwt": "eyJhbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiIxMjM0NTY3ODkwIn0" + "." + "AbCdEfGhIjKlMnOpQrStUvWx12",
        "bearer": "tok" + "XyZ9876543210aBcDeFgHiJkLmN",
        "url_pw": "super" + "Secret" + "Pass987",
        "assign_pw": "MyP@ss" + "w0rd!" + "2026Abc",
        "assign_key": "live_" + "9f8e7d6c5b4a3210fedcba",
        "pem": (
            "-----BEGIN " + "PRIVATE KEY-----\n"
            "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQ\n"
            "-----END " + "PRIVATE KEY-----"
        ),
    }


class _RedactEvaluationTest(unittest.TestCase):
    def setUp(self):
        self.sec = _synthetic_secrets()

    def test_dim1_recall_all_secret_formats(self):
        from memloom.redact import redact_text

        samples = [
            (self.sec["sk_openai"], f"key={self.sec['sk_openai']}"),
            (self.sec["sk_proj"], f"OPENAI_API_KEY={self.sec['sk_proj']}"),
            (self.sec["sk_ant"], f"export K={self.sec['sk_ant']}"),
            (self.sec["ghp"], f"token {self.sec['ghp']} ok"),
            (self.sec["gh_pat"], f"pat={self.sec['gh_pat']}"),
            (self.sec["google"], f"k={self.sec['google']}"),
            (self.sec["aws"], f"aws={self.sec['aws']}"),
            (self.sec["jwt"], f"jwt={self.sec['jwt']}"),
            (self.sec["bearer"], f"Authorization: Bearer {self.sec['bearer']}"),
            (self.sec["url_pw"], f"https://alice:{self.sec['url_pw']}@example.com/repo.git"),
            (self.sec["assign_pw"], f'password: "{self.sec["assign_pw"]}"'),
            (self.sec["assign_key"], f"API_KEY={self.sec['assign_key']}"),
            (self.sec["bearer"], f"http://127.0.0.1:3100/?token={self.sec['bearer']}"),
            ("MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQ", self.sec["pem"]),
        ]
        for secret, line in samples:
            with self.subTest(prefix=secret[:8]):
                out = redact_text(line)
                self.assertNotIn(secret, out)
                self.assertIn("[REDACTED:", out)

    def test_dim2_precision_preserves_non_secrets(self):
        from memloom.redact import redact_text

        benign = [
            "commit ee269cd1234567890abcdef1234567890abcdef1",
            "id 550e8400-e29b-41d4-a716-446655440000",
            "D:/projects/app/src/main.py",
            "sk-xxxxxxxxxxxxxxxxxxxxxxxx",
            "OPENAI_API_KEY=your-api-key-here",
            "api_key = os.environ.get('OPENAI_API_KEY')",
            "token_count = 12345",
            "password_hash = sha256(pw)",
            "def redact_secret(value):",
            "password: ${DB_PASSWORD}",
            "token=example_demo_placeholder_1234",
            "Authorization: Bearer <your-token>",
            "mustChangePassword: true` 提示改密",
            "mustChangePassword: true（首次登录）",
            "https://example.com/v1/chat/completions",
        ]
        for line in benign:
            with self.subTest(line=line):
                self.assertEqual(redact_text(line), line)

    def test_dim3_session_fields_multi_secret_and_idempotency(self):
        from memloom.redact import redact_session, redact_text

        multi = f"a={self.sec['sk_openai']} b={self.sec['ghp']}"
        once = redact_text(multi)
        self.assertNotIn(self.sec["sk_openai"], once)
        self.assertNotIn(self.sec["ghp"], once)
        self.assertEqual(redact_text(once), once)

        s = Session(
            id="s-redact-1",
            source="/tmp/s.jsonl",
            adapter="dsh",
            title=f"配置 {self.sec['sk_openai']}",
            turns=[
                Turn(
                    index=0,
                    prompt=f"帮我测 {self.sec['sk_proj']}",
                    reply=f"返回 {self.sec['pem']}",
                    tools=[
                        ToolUse(
                            name="bash",
                            summary=f"curl -H 'Authorization: Bearer {self.sec['bearer']}'",
                            ok=False,
                            error=f"failed with {self.sec['ghp']}",
                        )
                    ],
                )
            ],
            meta={"note": f"https://u:{self.sec['url_pw']}@example.com/a"},
        )
        redact_session(s)
        blob = json.dumps(
            {
                "title": s.title,
                "prompt": s.turns[0].prompt,
                "reply": s.turns[0].reply,
                "summary": s.turns[0].tools[0].summary,
                "error": s.turns[0].tools[0].error,
                "meta": s.meta,
            },
            ensure_ascii=False,
        )
        for k in ("sk_openai", "sk_proj", "pem", "bearer", "ghp", "url_pw"):
            needle = self.sec[k].splitlines()[1] if k == "pem" else self.sec[k]
            self.assertNotIn(needle, blob)
        # second pass is identical
        redact_session(s)
        self.assertIn("[REDACTED:", s.title)
        self.assertEqual(s.title.count("[REDACTED:"), 1)

    def test_dim4_e2e_build_cache_and_pages_are_clean(self):
        root = mktemp()
        src_dir = os.path.join(root, "archives")
        out_dir = os.path.join(root, "vault")
        os.makedirs(src_dir)
        secret_a = self.sec["sk_openai"]
        secret_b = self.sec["ghp"]
        # Create a minimal valid Claude Code JSONL archive carrying fake secrets
        jsonl = os.path.join(src_dir, "leak-case.jsonl")
        rows = [
            {
                "type": "user",
                "parentUuid": None,
                "isSidechain": False,
                "permissionMode": "auto",
                "origin": {"kind": "human"},
                "sessionId": "leak-e2e-1",
                "cwd": "/work/demo",
                "timestamp": "2026-12-20T10:00:00Z",
                "message": {"role": "user", "content": [{"type": "text", "text": f"test key {secret_a}"}]},
            },
            {
                "type": "assistant",
                "parentUuid": "p-1",
                "isSidechain": False,
                "sessionId": "leak-e2e-1",
                "timestamp": "2026-12-20T10:00:05Z",
                "message": {
                    "role": "assistant",
                    "content": [{"type": "text", "text": f"got token {secret_b}"}],
                },
            },
        ]
        with open(jsonl, "w", encoding="utf-8", newline="\n") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

        self.assertGreaterEqual(STATE_VERSION, 2)
        first = build(out_dir, roots=[("claude-code", src_dir)], quiet=True)
        self.assertTrue(first["ok"], msg=repr(first))
        self.assertEqual(first["sessions"], 1)

        # Scan every generated file (both markdown and cache JSON)
        for dp, _dn, fns in os.walk(out_dir):
            for fn in fns:
                fp = os.path.join(dp, fn)
                with open(fp, "r", encoding="utf-8") as fh:
                    content = fh.read()
                self.assertNotIn(secret_a, content, msg=f"leaked sk in {fp}")
                self.assertNotIn(secret_b, content, msg=f"leaked ghp in {fp}")

        # Second build must stay idempotent
        second = build(out_dir, roots=[("claude-code", src_dir)], quiet=True)
        self.assertEqual(second["written"], 0)
        self.assertEqual(second["parsed"], 0)
        self.assertEqual(second["reused"], 1)


if __name__ == "__main__":
    unittest.main()
