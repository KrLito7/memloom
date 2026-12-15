"""Local read-only HTTP explorer and search server for a generated memloom vault.

Uses only Python's standard library (``http.server.ThreadingHTTPServer``) and reads
generated markdown files plus optional ``.memloom/enrich.json`` directly from ``out_dir``.
Binds strictly to ``127.0.0.1`` by default.
"""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.parse
import webbrowser
from collections import Counter
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple

from . import __version__
from .render import DIR_PROJECT, DIR_SESSION, DIR_TOPIC, INDEX_NAME
from .webui import WEB_UI_HTML

_WIKILINK_RE = re.compile(r"(?<!\\)\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
_TOOL_ROW_RE = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*(\d+)\s*\|$")


def _parse_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    meta: Dict[str, Any] = {}
    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return {}, text
    cur_list_key = None
    for line in lines[1:end_idx]:
        stripped = line.strip()
        if stripped.startswith("- ") and cur_list_key:
            meta.setdefault(cur_list_key, []).append(stripped[2:].strip())
            continue
        cur_list_key = None
        if ":" in line:
            k, v = line.split(":", 1)
            key = k.strip()
            val = v.strip()
            if val == "":
                meta[key] = []
                cur_list_key = key
            elif val.startswith("[") and val.endswith("]"):
                try:
                    meta[key] = json.loads(val)
                except ValueError:
                    meta[key] = val
            else:
                meta[key] = val
    return meta, text


def _extract_h1(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def _extract_int(val: Any, default: int = 0) -> int:
    try:
        return int(str(val).strip())
    except (ValueError, TypeError):
        return default


def _extract_snippet(body: str, query: str, window: int = 120) -> str:
    low = body.lower()
    idx = low.find(query.lower())
    if idx < 0:
        return " ".join(body.split())[:window]
    start = max(0, idx - 40)
    end = min(len(body), idx + len(query) + 80)
    snip = " ".join(body[start:end].split())
    if start > 0:
        snip = "…" + snip
    if end < len(body):
        snip += "…"
    return snip


class VaultIndex:
    """In-memory index built from generated markdown pages under ``vault_dir``."""

    def __init__(self, vault_dir: str) -> None:
        self.vault_dir = os.path.abspath(vault_dir)
        self._lock = threading.RLock()
        self.docs: Dict[str, Dict[str, Any]] = {}
        self.by_stem: Dict[str, str] = {}
        self.backlinks: Dict[str, List[Dict[str, str]]] = {}
        self.sessions: List[Dict[str, Any]] = []
        self.projects: List[Dict[str, Any]] = []
        self.topics: List[Dict[str, Any]] = []
        self.tools_counter: Counter = Counter()
        self.models_counter: Counter = Counter()
        self.date_counter: Counter = Counter()
        self.enriched_count = 0
        self.reload()

    def reload(self) -> None:
        with self._lock:
            docs: Dict[str, Dict[str, Any]] = {}
            by_stem: Dict[str, str] = {}
            sessions: List[Dict[str, Any]] = []
            projects: List[Dict[str, Any]] = []
            topics: List[Dict[str, Any]] = []
            tools_counter: Counter = Counter()
            models_counter: Counter = Counter()
            date_counter: Counter = Counter()
            enriched_count = 0

            enrich_map = self._load_enrich()

            if os.path.isdir(self.vault_dir):
                for dirpath, dirnames, filenames in os.walk(self.vault_dir):
                    dirnames[:] = [d for d in dirnames if not d.startswith(".")]
                    for fn in sorted(filenames):
                        if not fn.endswith(".md"):
                            continue
                        full = os.path.join(dirpath, fn)
                        rel = os.path.relpath(full, self.vault_dir).replace("\\", "/")
                        try:
                            with open(full, "r", encoding="utf-8", errors="replace") as fh:
                                text = fh.read()
                        except OSError:
                            continue
                        meta, body = _parse_frontmatter(text)
                        stem = os.path.splitext(fn)[0]
                        title = _extract_h1(body, stem)
                        kind = str(meta.get("类型") or self._infer_kind(rel))
                        doc = {
                            "rel": rel,
                            "stem": stem,
                            "kind": kind,
                            "title": title,
                            "meta": meta,
                            "body": body,
                        }
                        docs[rel] = doc
                        by_stem.setdefault(stem, rel)
                        by_stem.setdefault(stem.lower(), rel)

                        if rel.startswith(f"{DIR_SESSION}/"):
                            s_info = self._parse_session_doc(doc, meta, body, tools_counter)
                            sessions.append(s_info)
                            if s_info["date"] and s_info["date"] != "未知":
                                date_counter[s_info["date"]] += 1
                            if s_info["model"] and s_info["model"] != "未知":
                                models_counter[s_info["model"]] += 1
                        elif rel.startswith(f"{DIR_PROJECT}/"):
                            projects.append(self._parse_project_doc(doc, meta, body))
                        elif rel.startswith(f"{DIR_TOPIC}/"):
                            t_info = self._parse_topic_doc(doc, meta, body, enrich_map)
                            if t_info["summary"] or t_info["display_title"] != t_info["title"]:
                                enriched_count += 1
                            topics.append(t_info)

            # Build backlink graph from wikilinks
            backlinks: Dict[str, List[Dict[str, str]]] = {}
            for rel, doc in docs.items():
                seen_tgt = set()
                for m in _WIKILINK_RE.finditer(doc["body"]):
                    target = m.group(1).strip()
                    resolved = by_stem.get(target) or by_stem.get(target.lower())
                    if not resolved or resolved == rel or resolved in seen_tgt:
                        continue
                    seen_tgt.add(resolved)
                    backlinks.setdefault(resolved, []).append({"rel": rel, "title": doc["title"]})

            sessions.sort(key=lambda x: (x["date"], x["rel"]), reverse=True)
            projects.sort(key=lambda x: (-x["sessions"], x["name"]))
            topics.sort(key=lambda x: (-x["count"], x["title"]))

            self.docs = docs
            self.by_stem = by_stem
            self.backlinks = backlinks
            self.sessions = sessions
            self.projects = projects
            self.topics = topics
            self.tools_counter = tools_counter
            self.models_counter = models_counter
            self.date_counter = date_counter
            self.enriched_count = enriched_count

    def _load_enrich(self) -> Dict[str, Dict[str, str]]:
        path = os.path.join(self.vault_dir, ".memloom", "enrich.json")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            topics = data.get("topics")
            return topics if isinstance(topics, dict) else {}
        except (OSError, ValueError, AttributeError):
            return {}

    def _infer_kind(self, rel: str) -> str:
        if rel.startswith(f"{DIR_SESSION}/"):
            return "会话记录"
        if rel.startswith(f"{DIR_PROJECT}/"):
            return "项目"
        if rel.startswith(f"{DIR_TOPIC}/"):
            return "主题"
        return "页面"

    def _parse_session_doc(self, doc: dict, meta: dict, body: str, tools_counter: Counter) -> Dict[str, Any]:
        proj = ""
        topics: List[str] = []
        in_tools = False
        for line in body.splitlines():
            if line.startswith("**项目**："):
                m = _WIKILINK_RE.search(line)
                if m:
                    proj = m.group(1).strip()
            elif line.startswith("**相关主题**："):
                topics = [m.group(2) or m.group(1) for m in _WIKILINK_RE.finditer(line)]
            elif line.strip() == "## 工具用量":
                in_tools = True
                continue
            elif in_tools and line.startswith("## "):
                in_tools = False
            elif in_tools:
                tm = _TOOL_ROW_RE.match(line.strip())
                if tm:
                    tools_counter[tm.group(1)] += int(tm.group(2))
        date = str(meta.get("日期") or "未知")
        return {
            "rel": doc["rel"],
            "id": str(meta.get("会话ID") or doc["stem"]),
            "title": doc["title"],
            "date": date,
            "turns": _extract_int(meta.get("轮次")),
            "tools": _extract_int(meta.get("工具调用")),
            "model": str(meta.get("模型") or "未知"),
            "cwd": str(meta.get("工作目录") or ""),
            "project": proj,
            "topics": topics,
        }

    def _parse_project_doc(self, doc: dict, meta: dict, body: str) -> Dict[str, Any]:
        tools = 0
        last_active = ""
        for line in body.splitlines():
            m = re.search(r"跨度\s+[\d\-]+\s+→\s+([\d\-]+)，累计\s+(\d+)\s+次工具调用", line)
            if m:
                last_active = m.group(1)
                tools = int(m.group(2))
                break
        return {
            "rel": doc["rel"],
            "name": doc["title"],
            "sessions": _extract_int(meta.get("会话数")),
            "cwd": str(meta.get("工作目录") or ""),
            "last_active": last_active,
            "tools": tools,
        }

    def _parse_topic_doc(self, doc: dict, meta: dict, body: str, enrich_map: Dict[str, Dict[str, str]]) -> Dict[str, Any]:
        cat = str(meta.get("分类") or doc["stem"].split("-", 1)[0])
        rule_title = doc["title"]
        summary = ""
        lines = body.splitlines()
        for idx, line in enumerate(lines):
            if line.startswith("> 规则指纹：`") and line.endswith("`"):
                rule_title = line[len("> 规则指纹：`"):-1]
            elif line.strip() == "## AI 跨会话摘要":
                parts = []
                for j in range(idx + 1, len(lines)):
                    s = lines[j].strip()
                    if s.startswith("## "):
                        break
                    if s and not s.startswith("> "):
                        parts.append(s)
                summary = " ".join(parts)
                break
        if not summary:
            rec = enrich_map.get(f"{cat}:{rule_title}")
            if isinstance(rec, dict):
                summary = str(rec.get("summary") or "")
        return {
            "rel": doc["rel"],
            "title": rule_title,
            "display_title": doc["title"],
            "category": cat,
            "count": _extract_int(meta.get("会话数")),
            "summary": summary,
        }

    def summary(self) -> Dict[str, Any]:
        with self._lock:
            cat_counts = Counter(t["category"] for t in self.topics)
            dates = sorted((d, c) for d, c in self.date_counter.items() if re.match(r"^\d{4}-\d{2}-\d{2}$", d))
            by_date = [{"date": d, "count": c} for d, c in dates[-30:]]
            pitfalls = [t for t in self.topics if t["category"] == "踩坑"][:8]
            return {
                "version": __version__,
                "vault_dir": self.vault_dir,
                "sessions": len(self.sessions),
                "projects": len(self.projects),
                "topics": len(self.topics),
                "enriched_count": self.enriched_count,
                "tools_total": sum(s["tools"] for s in self.sessions) or sum(self.tools_counter.values()),
                "models_count": len(self.models_counter),
                "topic_categories": dict(cat_counts),
                "top_tools": [{"name": k, "count": v} for k, v in self.tools_counter.most_common(10)],
                "model_names": [k for k, _v in self.models_counter.most_common()],
                "project_names": [p["name"] for p in self.projects],
                "by_date": by_date,
                "top_pitfalls": pitfalls,
                "recent_sessions": self.sessions[:8],
            }

    def list_sessions(
        self,
        project: str = "",
        model: str = "",
        q: str = "",
        limit: int = 100,
        offset: int = 0,
    ) -> Dict[str, Any]:
        with self._lock:
            items = self.sessions
            if project:
                items = [s for s in items if s["project"] == project]
            if model:
                items = [s for s in items if s["model"] == model]
            if q:
                ql = q.lower()
                items = [
                    s for s in items
                    if ql in s["title"].lower()
                    or ql in (self.docs.get(s["rel"], {}).get("body", "").lower())
                ]
            total = len(items)
            sliced = items[max(0, offset):max(0, offset) + max(1, min(limit, 500))]
            return {"total": total, "items": sliced}

    def search(self, query: str, limit: int = 60) -> List[Dict[str, Any]]:
        q = (query or "").strip()
        if not q:
            return []
        ql = q.lower()
        with self._lock:
            hits = []
            for rel, doc in self.docs.items():
                title_hit = ql in doc["title"].lower()
                body_hit = ql in doc["body"].lower()
                if not title_hit and not body_hit:
                    continue
                score = (2 if title_hit else 0) + (1 if rel.startswith(f"{DIR_TOPIC}/") else 0)
                date = str(doc["meta"].get("日期") or "")
                hits.append({
                    "rel": rel,
                    "title": doc["title"],
                    "kind": doc["kind"],
                    "date": date,
                    "snippet": _extract_snippet(doc["body"], q),
                    "_score": (score, date),
                })
            hits.sort(key=lambda x: x["_score"], reverse=True)
            for h in hits:
                h.pop("_score", None)
            return hits[:limit]

    def get_doc(self, rel: str) -> Optional[Dict[str, Any]]:
        clean = (rel or "").replace("\\", "/").lstrip("/")
        if not clean or ".." in clean.split("/") or "\x00" in clean:
            return None
        target = os.path.realpath(os.path.join(self.vault_dir, clean))
        root = os.path.realpath(self.vault_dir)
        if not (target == root or target.startswith(root + os.sep)):
            return None
        with self._lock:
            doc = self.docs.get(clean)
            if not doc:
                return None
            return {
                "rel": doc["rel"],
                "title": doc["title"],
                "kind": doc["kind"],
                "meta": doc["meta"],
                "body": doc["body"],
                "backlinks": self.backlinks.get(clean, [])[:40],
            }

    def resolve_link(self, target: str) -> Optional[str]:
        t = (target or "").strip()
        if not t:
            return None
        with self._lock:
            return self.by_stem.get(t) or self.by_stem.get(t.lower())


def _make_handler(index: VaultIndex):
    class MemloomHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: int, payload: Any) -> None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send(status, "application/json; charset=utf-8", data)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path in ("/", "/index.html"):
                self._send(HTTPStatus.OK, "text/html; charset=utf-8", WEB_UI_HTML.encode("utf-8"))
                return
            if path == "/api/summary":
                self._send_json(HTTPStatus.OK, index.summary())
                return
            if path == "/api/projects":
                with index._lock:
                    self._send_json(HTTPStatus.OK, {"items": index.projects})
                return
            if path == "/api/topics":
                cat = (qs.get("category") or [""])[0].strip()
                with index._lock:
                    items = [t for t in index.topics if not cat or t["category"] == cat]
                self._send_json(HTTPStatus.OK, {"items": items})
                return
            if path == "/api/sessions":
                res = index.list_sessions(
                    project=(qs.get("project") or [""])[0],
                    model=(qs.get("model") or [""])[0],
                    q=(qs.get("q") or [""])[0],
                    limit=_extract_int((qs.get("limit") or ["100"])[0], 100),
                    offset=_extract_int((qs.get("offset") or ["0"])[0], 0),
                )
                self._send_json(HTTPStatus.OK, res)
                return
            if path == "/api/search":
                q = (qs.get("q") or [""])[0]
                self._send_json(HTTPStatus.OK, {"items": index.search(q)})
                return
            if path == "/api/doc":
                rel = (qs.get("path") or [""])[0]
                doc = index.get_doc(rel)
                if doc is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "document not found"})
                else:
                    self._send_json(HTTPStatus.OK, doc)
                return
            if path == "/api/resolve":
                target = (qs.get("target") or [""])[0]
                rel = index.resolve_link(target)
                if not rel:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "target not found"})
                else:
                    self._send_json(HTTPStatus.OK, {"rel": rel})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            if parsed.path == "/api/reload":
                index.reload()
                self._send_json(HTTPStatus.OK, {"ok": True, "sessions": len(index.sessions)})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    return MemloomHandler


def create_server(
    vault_dir: str,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> Tuple[ThreadingHTTPServer, VaultIndex]:
    index = VaultIndex(vault_dir)
    httpd = ThreadingHTTPServer((host, port), _make_handler(index))
    return httpd, index


def serve(
    vault_dir: str,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = False,
) -> int:
    httpd, index = create_server(vault_dir, host=host, port=port)
    actual_host, actual_port = httpd.server_address[:2]
    url = f"http://{actual_host}:{actual_port}/"
    print(f"memloom {__version__} Web 检索台已启动：{url}", flush=True)
    print(f"记忆库目录：{index.vault_dir}（{len(index.sessions)} 会话 / {len(index.projects)} 项目 / {len(index.topics)} 主题）", flush=True)
    if not index.docs:
        print(f"提示：当前目录尚未发现 {INDEX_NAME}.md，可先执行 `memloom build --out \"{index.vault_dir}\"` 或在启动时加 `--build`。", flush=True)
    print("按 Ctrl+C 停止服务。", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止。", flush=True)
    finally:
        httpd.server_close()
    return 0
