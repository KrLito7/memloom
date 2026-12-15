"""Local web server and VaultIndex tests (zero third-party deps)."""
import json
import os
import shutil
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from memloom.server import create_server
from memloom.vault import build

from ._helpers import FIX, mktemp

HAVE_FIXTURES = os.path.isdir(FIX) and any(n.endswith(".jsonl") for n in os.listdir(FIX))


@unittest.skipUnless(HAVE_FIXTURES, "fixtures missing")
class ServerTest(unittest.TestCase):
    def setUp(self):
        self.out = mktemp()
        build(self.out, roots=[("", FIX)], quiet=True)
        self.httpd, self.index = create_server(self.out, host="127.0.0.1", port=0)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        shutil.rmtree(self.out, ignore_errors=True)

    def _get(self, path: str):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read().decode("utf-8")

    def test_root_serves_html(self):
        status, ctype, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        self.assertIn("memloom", body)

    def test_summary_projects_sessions_and_search(self):
        _, _, s_raw = self._get("/api/summary")
        summary = json.loads(s_raw)
        self.assertGreaterEqual(summary["sessions"], 2)
        self.assertGreaterEqual(summary["projects"], 1)

        _, _, sess_raw = self._get("/api/sessions")
        sessions = json.loads(sess_raw)
        self.assertEqual(sessions["total"], summary["sessions"])
        first_rel = sessions["items"][0]["rel"]

        _, _, doc_raw = self._get("/api/doc?path=" + urllib.parse.quote(first_rel))
        doc = json.loads(doc_raw)
        self.assertEqual(doc["rel"], first_rel)
        self.assertTrue(doc["body"])

        _, _, hit_raw = self._get("/api/search?q=" + urllib.parse.quote("测试"))
        hits = json.loads(hit_raw)
        self.assertGreaterEqual(len(hits["items"]), 1)

    def test_doc_rejects_path_traversal(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/api/doc?path=../../pyproject.toml")
        self.assertEqual(ctx.exception.code, 404)

    def test_resolve_wikilink(self):
        _, _, raw = self._get("/api/resolve?target=" + urllib.parse.quote("00-总索引"))
        data = json.loads(raw)
        self.assertEqual(data["rel"], "00-总索引.md")

    def test_reload_endpoint(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/reload", method="POST", data=b"")
        with urllib.request.urlopen(req, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
        self.assertTrue(data["ok"])
        self.assertGreaterEqual(data["sessions"], 2)

    def test_cli_parser_supports_serve_and_enrich(self):
        from memloom.cli import build_parser

        p = build_parser()
        a1 = p.parse_args(["build", "--out", "./v", "--enrich", "--llm-model", "m"])
        self.assertTrue(a1.enrich)
        self.assertEqual(a1.llm_model, "m")
        a2 = p.parse_args(["serve", "--out", "./v", "--port", "9001", "--build"])
        self.assertEqual(a2.cmd, "serve")
        self.assertEqual(a2.port, 9001)
        self.assertTrue(a2.build)


if __name__ == "__main__":
    unittest.main()
