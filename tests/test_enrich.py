"""Optional --enrich layer: mocked HTTP transport, caching, and graceful degradation."""
import io
import json
import os
import shutil
import unittest

from memloom.enrich import enrich_topics
from memloom.group import Topic
from memloom.model import Session, Turn
from memloom.vault import build

from ._helpers import mktemp


class _FakeResp:
    def __init__(self, payload: dict):
        self._buf = io.BytesIO(json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def read(self):
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class EnrichTest(unittest.TestCase):
    def setUp(self):
        self.out = mktemp()

    def tearDown(self):
        shutil.rmtree(self.out, ignore_errors=True)

    def _sample(self):
        s1 = Session(id="s1", source="/tmp/s1.jsonl", adapter="dsh", title="排查连接被拒")
        s1.turns = [Turn(index=1, prompt="报错 ECONNREFUSED 怎么解")]
        s2 = Session(id="s2", source="/tmp/s2.jsonl", adapter="dsh", title="本地端口连不上")
        s2.turns = [Turn(index=1, prompt="connect ECONNREFUSED 127.0.0.1")]
        t = Topic(
            title="connect ECONNREFUSED",
            category="踩坑",
            sessions=["s1", "s2"],
            evidence=["Error: connect ECONNREFUSED 127.0.0.1:8080"],
            count=2,
            raw="connect ECONNREFUSED <ip>",
        )
        return [t], {"s1": s1, "s2": s2}

    def test_enrich_calls_once_then_uses_cache(self):
        topics, sessions = self._sample()
        calls = []

        def fake_urlopen(req, timeout=20.0):
            calls.append(req.full_url)
            return _FakeResp({
                "choices": [{
                    "message": {
                        "content": '{"label": "本地端口连接被拒", "summary": "多个会话在访问本地端口时遇到 ECONNREFUSED，通常因目标服务未启动。"}'
                    }
                }]
            })

        res1, st1 = enrich_topics(
            topics, sessions, self.out, api_base="https://example.test/v1",
            api_key="test-key", model="test-model", quiet=True, urlopen=fake_urlopen,
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(st1["generated"], 1)
        item = res1[("踩坑", "connect ECONNREFUSED")]
        self.assertEqual(item.label, "本地端口连接被拒")
        self.assertIn("目标服务未启动", item.summary)

        # Second run with identical evidence hits enrich.json cache -> 0 HTTP requests
        res2, st2 = enrich_topics(
            topics, sessions, self.out, api_base="https://example.test/v1",
            api_key="test-key", model="test-model", quiet=True, urlopen=fake_urlopen,
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(st2["cached"], 1)
        self.assertEqual(res2[("踩坑", "connect ECONNREFUSED")].label, "本地端口连接被拒")

    def test_missing_api_key_degrades_gracefully(self):
        topics, sessions = self._sample()
        old_a = os.environ.pop("OPENAI_API_KEY", None)
        old_b = os.environ.pop("MEMLOOM_LLM_API_KEY", None)
        try:
            res, st = enrich_topics(topics, sessions, self.out, quiet=True)
            self.assertEqual(res, {})
            self.assertEqual(st["skipped_no_key"], 1)
        finally:
            if old_a is not None:
                os.environ["OPENAI_API_KEY"] = old_a
            if old_b is not None:
                os.environ["MEMLOOM_LLM_API_KEY"] = old_b

    def test_build_with_enrich_writes_summary_and_aliases(self):
        src = mktemp()
        try:
            for i in (1, 2):
                p = os.path.join(src, f"s{i}.jsonl")
                rows = [
                    {"type": "session", "version": 4, "seq": 0, "id": f"dsh-{i}", "createdAt": 1793446721580 + i * 1000, "cwd": "D:/work/app"},
                    {"type": "user/message", "seq": 1, "time": 1793446722000, "data": {"role": "user", "content": [{"type": "text", "text": "测试服务连接"}]}},
                    {"type": "assistant/message", "seq": 2, "time": 1793446723000, "data": {"message": {"role": "assistant", "content": [{"type": "text", "text": f"Error: connect ECONNREFUSED 127.0.0.1:900{i}"}]}}},
                ]
                with open(p, "w", encoding="utf-8") as fh:
                    for r in rows:
                        fh.write(json.dumps(r, separators=(",", ":")) + "\n")

            def fake_urlopen(req, timeout=20.0):
                return _FakeResp({
                    "choices": [{
                        "message": {"content": '{"label":"本地端口拒绝连接","summary":"服务尚未监听目标端口导致连接失败。"}'}
                    }]
                })

            res = build(
                self.out, roots=[("dsh", src)], quiet=True, enrich=True,
                llm_base="https://example.test/v1", llm_model="mock-llm",
                llm_api_key="k", enrich_urlopen=fake_urlopen,
            )
            self.assertGreaterEqual(res["enriched"], 1)
            topic_dir = os.path.join(self.out, "30-主题")
            topic_files = [f for f in os.listdir(topic_dir) if f.endswith(".md")]
            self.assertTrue(topic_files)
            with open(os.path.join(topic_dir, topic_files[0]), "r", encoding="utf-8") as fh:
                md = fh.read()
            self.assertIn("aliases:", md)
            self.assertIn("## AI 跨会话摘要", md)
            self.assertIn("服务尚未监听目标端口", md)
        finally:
            shutil.rmtree(src, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
