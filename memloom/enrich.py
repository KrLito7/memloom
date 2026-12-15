"""Optional LLM enrichment for topic titles and cross-session summaries.

Disabled by default. When ``--enrich`` is passed to ``memloom build``, this module
calls an OpenAI-compatible ``/chat/completions`` endpoint using only Python's standard
library, and caches results under ``<out>/.memloom/enrich.json`` keyed by topic
evidence digest so unchanged topics incur zero extra network calls.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from .util import clip_text, ensure_dir, settle, sha1

ENRICH_VERSION = 1
ENRICH_FILE = "enrich.json"
DEFAULT_API_BASE = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"


@dataclass
class LLMConfig:
    api_base: str
    api_key: str
    model: str
    timeout: float = 20.0


@dataclass
class TopicEnrichment:
    label: str
    summary: str
    model: str = ""
    digest: str = ""


def resolve_llm_config(
    api_base: Optional[str] = None,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
) -> LLMConfig:
    key = (api_key or os.environ.get("MEMLOOM_LLM_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
    base = (
        api_base
        or os.environ.get("MEMLOOM_LLM_BASE_URL")
        or os.environ.get("OPENAI_BASE_URL")
        or DEFAULT_API_BASE
    ).strip()
    mdl = (model or os.environ.get("MEMLOOM_LLM_MODEL") or os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL).strip()
    return LLMConfig(api_base=base.rstrip("/"), api_key=key, model=mdl)


def topic_key(topic) -> Tuple[str, str]:
    return (topic.category, topic.title)


def _storage_key(topic) -> str:
    return f"{topic.category}:{topic.title}"


def topic_digest(topic, sessions: Dict[str, Any]) -> str:
    """Stable hash of the topic's rule-extracted identity and evidence."""
    titles = sorted(
        (getattr(sessions[sid], "title", "") or "")
        for sid in topic.sessions
        if sid in sessions
    )[:6]
    payload = {
        "cat": topic.category,
        "raw": getattr(topic, "raw", "") or topic.title,
        "ev": [clip_text(e, 240) for e in (topic.evidence or [])[:3]],
        "titles": titles,
    }
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return sha1(blob.encode("utf-8"))


def _clean_label(raw: str) -> str:
    s = " ".join((raw or "").split())
    s = s.replace("[[", "").replace("]]", "").replace("|", "/").replace("#", "")
    s = s.strip(" \"'`-—:：")
    return settle(s, 36) if s else ""


def _clean_summary(raw: str) -> str:
    s = " ".join((raw or "").split())
    s = s.replace("[[", "\\[[")
    return clip_text(s, 220) if s else ""


def _parse_json_reply(content: str) -> Optional[Dict[str, str]]:
    text = (content or "").strip()
    if not text:
        return None
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    else:
        brace = re.search(r"\{.*\}", text, re.S)
        if brace:
            text = brace.group(0)
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    label = _clean_label(str(data.get("label") or ""))
    summary = _clean_summary(str(data.get("summary") or ""))
    if not label and not summary:
        return None
    return {"label": label, "summary": summary}


def call_openai_chat(
    cfg: LLMConfig,
    messages: List[Dict[str, str]],
    urlopen: Callable[..., Any] = urllib.request.urlopen,
) -> str:
    url = f"{cfg.api_base}/chat/completions"
    body = json.dumps(
        {
            "model": cfg.model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 220,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg.api_key}",
        },
    )
    with urlopen(req, timeout=cfg.timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    data = json.loads(raw)
    choices = data.get("choices") or []
    if not choices:
        raise ValueError("LLM response contained no choices")
    msg = choices[0].get("message") or {}
    return str(msg.get("content") or "")


def _build_messages(topic, sessions: Dict[str, Any]) -> List[Dict[str, str]]:
    titles = [
        (getattr(sessions[sid], "title", "") or "").strip()
        for sid in topic.sessions
        if sid in sessions and (getattr(sessions[sid], "title", "") or "").strip()
    ][:5]
    evidence = [clip_text(" ".join(e.split()), 240) for e in (topic.evidence or [])[:3] if e]
    user_payload = {
        "category": topic.category,
        "rule_title": getattr(topic, "raw", "") or topic.title,
        "session_count": len(topic.sessions),
        "sample_sessions": titles,
        "evidence": evidence,
    }
    return [
        {
            "role": "system",
            "content": (
                "你是技术记忆整理助手。根据给出的跨会话聚类信号，输出严格 JSON 对象："
                '{"label":"8到20字的直观中文标题（保留核心错误码或模块名，去掉路径噪声）",'
                '"summary":"不超过120字的一两句话总结，说明出现场景与核心规律，不要编造未提供的事实"}。'
                "只返回 JSON，不要附加任何解释。"
            ),
        },
        {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
    ]


class EnrichStore:
    """Cache for enriched topic metadata stored alongside ``state.json``."""

    def __init__(self, out_dir: str) -> None:
        self.path = os.path.join(out_dir, ".memloom", ENRICH_FILE)
        self.records: Dict[str, Dict[str, str]] = {}
        self.read_only = False
        self._dirty = False

    def load(self) -> "EnrichStore":
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return self
        if isinstance(data, dict) and data.get("version") == ENRICH_VERSION:
            topics = data.get("topics")
            if isinstance(topics, dict):
                self.records = {
                    k: v for k, v in topics.items()
                    if isinstance(k, str) and isinstance(v, dict)
                }
        return self

    def get(self, storage_key: str, digest: str) -> Optional[TopicEnrichment]:
        rec = self.records.get(storage_key)
        if not rec or rec.get("digest") != digest:
            return None
        label = _clean_label(str(rec.get("label") or ""))
        summary = _clean_summary(str(rec.get("summary") or ""))
        if not label and not summary:
            return None
        return TopicEnrichment(
            label=label,
            summary=summary,
            model=str(rec.get("model") or ""),
            digest=digest,
        )

    def put(self, storage_key: str, item: TopicEnrichment) -> None:
        self.records[storage_key] = {
            "digest": item.digest,
            "label": item.label,
            "summary": item.summary,
            "model": item.model,
        }
        self._dirty = True

    def save(self) -> None:
        if self.read_only or not self._dirty:
            return
        ensure_dir(os.path.dirname(self.path))
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"version": ENRICH_VERSION, "topics": self.records}, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)
        self._dirty = False


def enrich_topics(
    topics: Iterable[Any],
    sessions: Dict[str, Any],
    out_dir: str,
    api_base: Optional[str] = None,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    dry_run: bool = False,
    quiet: bool = False,
    urlopen: Callable[..., Any] = urllib.request.urlopen,
) -> Tuple[Dict[Tuple[str, str], TopicEnrichment], Dict[str, int]]:
    """Enrich topics via LLM or return cached enrichments.

    Returns ``(enrichment_map, stats)`` where ``enrichment_map`` maps
    ``(topic.category, topic.title)`` to :class:`TopicEnrichment`.
    """
    store = EnrichStore(out_dir).load()
    store.read_only = dry_run

    cfg = resolve_llm_config(api_base=api_base, model=model, api_key=api_key)
    out: Dict[Tuple[str, str], TopicEnrichment] = {}
    stats = {"cached": 0, "generated": 0, "failed": 0, "skipped_no_key": 0}
    warned_no_key = False

    for t in topics:
        skey = _storage_key(t)
        dig = topic_digest(t, sessions)
        cached = store.get(skey, dig)
        if cached is not None:
            out[topic_key(t)] = cached
            stats["cached"] += 1
            continue
        if not cfg.api_key:
            stats["skipped_no_key"] += 1
            if not warned_no_key and not quiet:
                print(
                    "提示：未检测到 OPENAI_API_KEY / MEMLOOM_LLM_API_KEY，跳过远程 --enrich 请求（仅使用已有缓存）。",
                    flush=True,
                )
                warned_no_key = True
            continue
        try:
            content = call_openai_chat(cfg, _build_messages(t, sessions), urlopen=urlopen)
            parsed = _parse_json_reply(content)
            if not parsed:
                stats["failed"] += 1
                continue
            item = TopicEnrichment(
                label=parsed["label"] or t.title,
                summary=parsed["summary"],
                model=cfg.model,
                digest=dig,
            )
            store.put(skey, item)
            out[topic_key(t)] = item
            stats["generated"] += 1
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            stats["failed"] += 1
            continue

    store.save()
    return out, stats
