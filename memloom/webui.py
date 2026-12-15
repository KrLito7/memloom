"""Embedded single-page web UI for ``memloom serve``.

Zero external CDN dependencies: works completely offline, supports dark/light themes,
full-text search, project/topic filtering, activity charts, and wikilink navigation.
"""

from __future__ import annotations

WEB_UI_HTML = r"""<!doctype html>
<html lang="zh-CN" data-theme="dark">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>memloom · 本地记忆库检索台</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Cdefs%3E%3ClinearGradient id='g' x1='0' y1='0' x2='1' y2='1'%3E%3Cstop offset='0' stop-color='%234ea8ff'/%3E%3Cstop offset='1' stop-color='%2324d3a5'/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect width='64' height='64' rx='16' fill='%230b1220'/%3E%3Ccircle cx='22' cy='24' r='6' fill='%234ea8ff'/%3E%3Ccircle cx='22' cy='42' r='6' fill='%237c5cff'/%3E%3Ccircle cx='44' cy='33' r='7' fill='url(%23g)'/%3E%3Cpath d='M22 24 C32 24,34 33,44 33 M22 42 C32 42,34 33,44 33' stroke='%237fd4ff' stroke-width='3' fill='none'/%3E%3C/svg%3E" />
<style>
  :root {
    --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    --font-mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }
  html[data-theme="dark"] {
    color-scheme: dark;
    --bg: #080b10;
    --panel: #0f1622;
    --panel-2: #141d2d;
    --stroke: rgba(255, 255, 255, 0.09);
    --stroke-strong: rgba(255, 255, 255, 0.17);
    --text: #e9eff7;
    --text-2: #b6c3d3;
    --muted: #8595a9;
    --accent: #4ea8ff;
    --accent-2: #7c5cff;
    --accent-3: #24d3a5;
    --warn: #ffb84d;
    --danger: #ff6b6b;
    --chip: rgba(255, 255, 255, 0.06);
    --code-bg: #0a0f18;
  }
  html[data-theme="light"] {
    color-scheme: light;
    --bg: #f4f7fb;
    --panel: #ffffff;
    --panel-2: #f8fafd;
    --stroke: rgba(16, 25, 40, 0.10);
    --stroke-strong: rgba(16, 25, 40, 0.18);
    --text: #0f1722;
    --text-2: #33414f;
    --muted: #64748b;
    --accent: #1f6feb;
    --accent-2: #6d4dff;
    --accent-3: #0f9d78;
    --warn: #d97706;
    --danger: #dc2626;
    --chip: rgba(16, 25, 40, 0.055);
    --code-bg: #eef2f8;
  }

  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: var(--font-sans);
    background: var(--bg);
    color: var(--text);
    line-height: 1.65;
    min-height: 100vh;
  }
  a { color: var(--accent); text-decoration: none; }
  a:hover { text-decoration: underline; }
  button { font: inherit; color: inherit; cursor: pointer; }
  code, pre { font-family: var(--font-mono); }

  .topbar {
    position: sticky;
    top: 0;
    z-index: 20;
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 12px 20px;
    background: color-mix(in srgb, var(--panel) 88%, transparent);
    backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--stroke);
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
    font-weight: 700;
    font-size: 16px;
    letter-spacing: -0.01em;
    white-space: nowrap;
  }
  .brand-dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: linear-gradient(135deg, var(--accent), var(--accent-3));
    box-shadow: 0 0 12px color-mix(in srgb, var(--accent) 55%, transparent);
  }
  .brand small {
    font-weight: 500;
    font-size: 12px;
    color: var(--muted);
    font-family: var(--font-mono);
  }

  .search-wrap {
    flex: 1;
    max-width: 560px;
    position: relative;
  }
  .search-wrap input {
    width: 100%;
    padding: 8px 60px 8px 14px;
    border-radius: 10px;
    border: 1px solid var(--stroke);
    background: var(--panel-2);
    color: var(--text);
    font-size: 14px;
    outline: none;
  }
  .search-wrap input:focus {
    border-color: var(--accent);
    box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent) 22%, transparent);
  }
  .search-kbd {
    position: absolute;
    right: 10px;
    top: 50%;
    transform: translateY(-50%);
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--muted);
    background: var(--chip);
    border: 1px solid var(--stroke);
    border-radius: 6px;
    padding: 1px 6px;
    pointer-events: none;
  }

  .top-actions {
    margin-left: auto;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .btn {
    padding: 7px 12px;
    border-radius: 9px;
    border: 1px solid var(--stroke);
    background: var(--panel-2);
    font-size: 13px;
    transition: border-color .15s, background .15s;
  }
  .btn:hover { border-color: var(--stroke-strong); }
  .btn.active {
    background: color-mix(in srgb, var(--accent) 16%, transparent);
    border-color: color-mix(in srgb, var(--accent) 45%, transparent);
    color: var(--accent);
  }

  .shell {
    display: grid;
    grid-template-columns: 232px minmax(0, 1fr);
    max-width: 1380px;
    margin: 0 auto;
    gap: 20px;
    padding: 20px;
  }
  @media (max-width: 860px) {
    .shell { grid-template-columns: 1fr; padding: 14px; }
    .sidebar { position: static !important; }
  }

  .sidebar {
    position: sticky;
    top: 76px;
    align-self: start;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  .nav-card {
    background: var(--panel);
    border: 1px solid var(--stroke);
    border-radius: 14px;
    padding: 10px;
  }
  .nav-title {
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--muted);
    padding: 4px 10px 6px;
    font-weight: 600;
  }
  .nav-item {
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 8px 10px;
    border-radius: 9px;
    border: 0;
    background: transparent;
    text-align: left;
    font-size: 14px;
    color: var(--text-2);
  }
  .nav-item:hover { background: var(--chip); color: var(--text); }
  .nav-item.active {
    background: color-mix(in srgb, var(--accent) 15%, transparent);
    color: var(--accent);
    font-weight: 600;
  }
  .badge {
    font-family: var(--font-mono);
    font-size: 11.5px;
    padding: 1px 7px;
    border-radius: 999px;
    background: var(--chip);
    color: var(--muted);
  }

  .main { min-width: 0; display: flex; flex-direction: column; gap: 18px; }
  .stats-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px;
  }
  @media (max-width: 720px) {
    .stats-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
  .stat-card {
    background: var(--panel);
    border: 1px solid var(--stroke);
    border-radius: 14px;
    padding: 16px 18px;
  }
  .stat-v {
    font-size: 28px;
    font-weight: 750;
    letter-spacing: -0.02em;
    color: var(--accent);
    line-height: 1.15;
  }
  .stat-l { font-size: 13px; color: var(--text-2); margin-top: 4px; font-weight: 600; }
  .stat-s { font-size: 12px; color: var(--muted); margin-top: 2px; }

  .two-col {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }
  @media (max-width: 960px) {
    .two-col { grid-template-columns: 1fr; }
  }

  .card {
    background: var(--panel);
    border: 1px solid var(--stroke);
    border-radius: 14px;
    padding: 18px;
  }
  .card-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 14px;
  }
  .card-head h2, .card-head h3 {
    margin: 0;
    font-size: 15.5px;
    font-weight: 680;
  }
  .muted { color: var(--muted); font-size: 13px; }

  .bar-row {
    display: grid;
    grid-template-columns: 140px 1fr 48px;
    align-items: center;
    gap: 10px;
    margin-bottom: 9px;
    font-size: 13px;
  }
  .bar-name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-family: var(--font-mono);
    font-size: 12.5px;
    color: var(--text-2);
  }
  .bar-track {
    display: block;
    height: 7px;
    border-radius: 999px;
    background: var(--chip);
    overflow: hidden;
  }
  .bar-fill {
    display: block;
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, var(--accent), var(--accent-2));
  }
  .bar-val {
    text-align: right;
    font-family: var(--font-mono);
    font-size: 12px;
    color: var(--muted);
  }

  .activity-bars {
    display: flex;
    align-items: flex-end;
    gap: 5px;
    height: 92px;
    padding-top: 8px;
  }
  .act-col {
    flex: 1;
    min-width: 6px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: flex-end;
    height: 100%;
  }
  .act-bar {
    width: 100%;
    border-radius: 4px 4px 2px 2px;
    background: linear-gradient(180deg, var(--accent-3), var(--accent));
    min-height: 3px;
    opacity: 0.88;
    transition: opacity .12s;
  }
  .act-col:hover .act-bar { opacity: 1; }

  .list-stack { display: flex; flex-direction: column; gap: 10px; }
  .row-item {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
    padding: 12px 14px;
    border-radius: 11px;
    background: var(--panel-2);
    border: 1px solid var(--stroke);
    cursor: pointer;
    transition: border-color .15s, transform .1s;
  }
  .row-item:hover {
    border-color: color-mix(in srgb, var(--accent) 45%, transparent);
    transform: translateY(-1px);
  }
  .row-main { min-width: 0; flex: 1; }
  .row-title {
    font-weight: 650;
    font-size: 14.5px;
    color: var(--text);
    word-break: break-word;
  }
  .row-sub {
    font-size: 12.5px;
    color: var(--muted);
    margin-top: 3px;
    word-break: break-word;
  }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
  .chip {
    display: inline-flex;
    align-items: center;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11.5px;
    background: var(--chip);
    border: 1px solid var(--stroke);
    color: var(--text-2);
    font-family: var(--font-mono);
  }
  .chip.cat-pitfall { color: var(--warn); border-color: color-mix(in srgb, var(--warn) 35%, transparent); }
  .chip.cat-code { color: var(--accent); border-color: color-mix(in srgb, var(--accent) 35%, transparent); }
  .chip.cat-tool { color: var(--accent-3); border-color: color-mix(in srgb, var(--accent-3) 35%, transparent); }

  .filter-bar {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    margin-bottom: 14px;
  }
  .filter-bar select {
    padding: 6px 10px;
    border-radius: 8px;
    border: 1px solid var(--stroke);
    background: var(--panel-2);
    color: var(--text);
    font-size: 13px;
  }

  .doc-article {
    background: var(--panel);
    border: 1px solid var(--stroke);
    border-radius: 14px;
    padding: 22px 24px;
    overflow-wrap: anywhere;
  }
  .doc-article h1 { margin: 0 0 10px; font-size: 22px; line-height: 1.3; }
  .doc-article h2 { margin: 22px 0 10px; font-size: 17px; border-bottom: 1px solid var(--stroke); padding-bottom: 6px; }
  .doc-article h3 { margin: 16px 0 6px; font-size: 15px; color: var(--accent); }
  .doc-article p { margin: 8px 0; color: var(--text-2); }
  .doc-article blockquote {
    margin: 10px 0;
    padding: 8px 14px;
    border-left: 3px solid var(--accent);
    background: var(--panel-2);
    border-radius: 0 8px 8px 0;
    color: var(--text-2);
  }
  .doc-article pre {
    background: var(--code-bg);
    border: 1px solid var(--stroke);
    border-radius: 10px;
    padding: 12px 14px;
    overflow-x: auto;
    font-size: 12.5px;
    line-height: 1.5;
  }
  .doc-article code {
    background: var(--chip);
    padding: 1px 5px;
    border-radius: 5px;
    font-size: 0.9em;
  }
  .doc-article pre code { background: transparent; padding: 0; }
  .doc-article table {
    width: 100%;
    border-collapse: collapse;
    margin: 12px 0;
    font-size: 13px;
  }
  .doc-article th, .doc-article td {
    border: 1px solid var(--stroke);
    padding: 7px 10px;
    text-align: left;
  }
  .doc-article th { background: var(--panel-2); font-weight: 650; }
  .wikilink {
    display: inline-block;
    padding: 1px 7px;
    border-radius: 6px;
    background: color-mix(in srgb, var(--accent) 14%, transparent);
    color: var(--accent);
    border: 1px solid color-mix(in srgb, var(--accent) 30%, transparent);
    font-size: 0.92em;
    cursor: pointer;
  }
  .wikilink:hover { background: color-mix(in srgb, var(--accent) 24%, transparent); text-decoration: none; }
  .empty { padding: 30px; text-align: center; color: var(--muted); }
  mark { background: color-mix(in srgb, var(--warn) 35%, transparent); color: inherit; border-radius: 3px; padding: 0 2px; }
</style>
</head>
<body>
<header class="topbar">
  <div class="brand">
    <span class="brand-dot"></span>
    <span>memloom</span>
    <small id="version-badge">v0.2</small>
  </div>
  <div class="search-wrap">
    <input id="search-input" type="search" placeholder="搜索会话、踩坑指纹、文件路径或命令…" aria-label="全文搜索" />
    <span class="search-kbd">/</span>
  </div>
  <div class="top-actions">
    <button class="btn" id="reload-btn" type="button" title="重新扫描输出目录">刷新索引</button>
    <button class="btn" id="theme-btn" type="button">浅色</button>
  </div>
</header>

<div class="shell">
  <aside class="sidebar">
    <div class="nav-card">
      <div class="nav-title">导航</div>
      <button class="nav-item active" data-view="dashboard"><span>总览 Dashboard</span><span class="badge" id="nav-total">—</span></button>
      <button class="nav-item" data-view="projects"><span>项目 Projects</span><span class="badge" id="nav-projects">—</span></button>
      <button class="nav-item" data-view="topics"><span>主题 Topics</span><span class="badge" id="nav-topics">—</span></button>
      <button class="nav-item" data-view="sessions"><span>会话 Sessions</span><span class="badge" id="nav-sessions">—</span></button>
    </div>
    <div class="nav-card">
      <div class="nav-title">主题分类</div>
      <button class="nav-item" data-cat="踩坑"><span>踩坑 Pitfalls</span><span class="badge" id="cat-pitfall">0</span></button>
      <button class="nav-item" data-cat="代码"><span>代码 Code</span><span class="badge" id="cat-code">0</span></button>
      <button class="nav-item" data-cat="工具"><span>工具 Tools</span><span class="badge" id="cat-tool">0</span></button>
    </div>
    <div class="nav-card">
      <div class="nav-title">记忆库目录</div>
      <div class="muted" id="vault-dir" style="padding: 2px 10px; font-family: var(--font-mono); font-size: 11.5px; word-break: break-all;">—</div>
    </div>
  </aside>

  <main class="main" id="app-main">
    <div class="empty">正在加载本地记忆库索引…</div>
  </main>
</div>

<script>
(function () {
  'use strict';
  const main = document.getElementById('app-main');
  const searchInput = document.getElementById('search-input');
  const themeBtn = document.getElementById('theme-btn');
  const reloadBtn = document.getElementById('reload-btn');

  let state = {
    view: 'dashboard',
    summary: null,
    projects: [],
    topics: [],
    topicCat: '',
    sessionFilter: { project: '', model: '', q: '' },
    docPath: null,
    lastView: 'dashboard',
  };

  function applyTheme(t) {
    document.documentElement.setAttribute('data-theme', t);
    themeBtn.textContent = t === 'dark' ? '浅色' : '深色';
    try { localStorage.setItem('memloom-ui-theme', t); } catch (e) {}
  }
  const savedTheme = (() => { try { return localStorage.getItem('memloom-ui-theme'); } catch (e) { return null; } })();
  applyTheme(savedTheme || (window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'));
  themeBtn.addEventListener('click', () => {
    const cur = document.documentElement.getAttribute('data-theme');
    applyTheme(cur === 'dark' ? 'light' : 'dark');
  });

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  async function api(url, opts) {
    const res = await fetch(url, opts);
    if (!res.ok) throw new Error('HTTP ' + res.status);
    return res.json();
  }

  function catChipClass(cat) {
    if (cat === '踩坑') return 'cat-pitfall';
    if (cat === '代码') return 'cat-code';
    if (cat === '工具') return 'cat-tool';
    return '';
  }

  function highlight(text, q) {
    const safe = esc(text);
    if (!q) return safe;
    const eq = esc(q).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    try {
      return safe.replace(new RegExp('(' + eq + ')', 'ig'), '<mark>$1</mark>');
    } catch (e) {
      return safe;
    }
  }

  function inlineFormat(raw) {
    let s = esc(raw);
    const codeTokens = [];
    s = s.replace(/`([^`]+)`/g, (_m, c) => {
      const idx = codeTokens.push('<code>' + c + '</code>') - 1;
      return '\x00CODE' + idx + '\x00';
    });
    s = s.replace(/\\\[\[/g, '[[');
    s = s.replace(/\[\[([^\]|]+)(?:\|([^\]]+))?\]\]/g, (_m, target, label) => {
      const show = label || target;
      return '<a class="wikilink" data-wikilink="' + esc(target) + '">' + show + '</a>';
    });
    s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/\x00CODE(\d+)\x00/g, (_m, i) => codeTokens[Number(i)] || '');
    return s;
  }

  function renderMarkdown(md) {
    const lines = String(md || '').replace(/\r\n/g, '\n').split('\n');
    let i = 0;
    if (lines[0] === '---') {
      i = 1;
      while (i < lines.length && lines[i] !== '---') i++;
      if (i < lines.length) i++;
    }
    const out = [];
    let inCode = false;
    let codeBuf = [];
    let inList = false;
    let tableBuf = [];

    function flushList() {
      if (inList) { out.push('</ul>'); inList = false; }
    }
    function flushTable() {
      if (!tableBuf.length) return;
      const rows = tableBuf.filter(r => !/^\|[\s\-:|]+\|$/.test(r.trim()));
      out.push('<table>');
      rows.forEach((r, idx) => {
        const cells = r.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim());
        const tag = idx === 0 ? 'th' : 'td';
        out.push('<tr>' + cells.map(c => '<' + tag + '>' + inlineFormat(c) + '</' + tag + '>').join('') + '</tr>');
      });
      out.push('</table>');
      tableBuf = [];
    }

    for (; i < lines.length; i++) {
      const line = lines[i];
      if (line.startsWith('```')) {
        flushList();
        flushTable();
        if (!inCode) {
          inCode = true;
          codeBuf = [];
        } else {
          inCode = false;
          out.push('<pre><code>' + esc(codeBuf.join('\n')) + '</code></pre>');
        }
        continue;
      }
      if (inCode) {
        codeBuf.push(line);
        continue;
      }
      if (line.trim().startsWith('|') && line.trim().endsWith('|')) {
        flushList();
        tableBuf.push(line);
        continue;
      }
      flushTable();
      if (!line.trim()) {
        flushList();
        continue;
      }
      if (line.startsWith('<!--')) continue;
      if (/^#{1,3}\s+/.test(line)) {
        flushList();
        const m = line.match(/^(#{1,3})\s+(.*)$/);
        const lvl = m[1].length;
        out.push('<h' + lvl + '>' + inlineFormat(m[2]) + '</h' + lvl + '>');
        continue;
      }
      if (line.startsWith('> ')) {
        flushList();
        out.push('<blockquote>' + inlineFormat(line.slice(2)) + '</blockquote>');
        continue;
      }
      if (/^[-*]\s+/.test(line) || /^\d+\.\s+/.test(line)) {
        if (!inList) { out.push('<ul>'); inList = true; }
        const text = line.replace(/^([-*]|\d+\.)\s+/, '');
        out.push('<li>' + inlineFormat(text) + '</li>');
        continue;
      }
      flushList();
      out.push('<p>' + inlineFormat(line) + '</p>');
    }
    flushList();
    flushTable();
    if (inCode) out.push('<pre><code>' + esc(codeBuf.join('\n')) + '</code></pre>');
    return out.join('\n');
  }

  function setNavActive() {
    document.querySelectorAll('.nav-item[data-view]').forEach(el => {
      el.classList.toggle('active', el.dataset.view === state.view);
    });
    document.querySelectorAll('.nav-item[data-cat]').forEach(el => {
      el.classList.toggle('active', state.view === 'topics' && state.topicCat === el.dataset.cat);
    });
  }

  async function loadSummary() {
    const s = await api('/api/summary');
    state.summary = s;
    document.getElementById('version-badge').textContent = 'v' + (s.version || '0.2');
    document.getElementById('nav-total').textContent = s.sessions;
    document.getElementById('nav-projects').textContent = s.projects;
    document.getElementById('nav-topics').textContent = s.topics;
    document.getElementById('nav-sessions').textContent = s.sessions;
    document.getElementById('cat-pitfall').textContent = (s.topic_categories && s.topic_categories['踩坑']) || 0;
    document.getElementById('cat-code').textContent = (s.topic_categories && s.topic_categories['代码']) || 0;
    document.getElementById('cat-tool').textContent = (s.topic_categories && s.topic_categories['工具']) || 0;
    document.getElementById('vault-dir').textContent = s.vault_dir || '—';
  }

  async function openDoc(relPath) {
    state.lastView = state.view !== 'doc' ? state.view : state.lastView;
    state.view = 'doc';
    state.docPath = relPath;
    setNavActive();
    main.innerHTML = '<div class="empty">正在读取页面…</div>';
    try {
      const doc = await api('/api/doc?path=' + encodeURIComponent(relPath));
      const backlinks = (doc.backlinks || []).map(b =>
        '<a class="wikilink" data-doc="' + esc(b.rel) + '">' + esc(b.title) + '</a>'
      ).join(' ');
      main.innerHTML =
        '<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;">' +
          '<button class="btn" id="back-btn" type="button">← 返回列表</button>' +
          '<span class="muted" style="font-family:var(--font-mono);font-size:12px;">' + esc(doc.rel) + '</span>' +
        '</div>' +
        '<article class="doc-article">' + renderMarkdown(doc.body) + '</article>' +
        (backlinks ? '<div class="card"><div class="card-head"><h3>反向引用</h3></div><div class="chips">' + backlinks + '</div></div>' : '');
      document.getElementById('back-btn').addEventListener('click', () => {
        navigate(state.lastView || 'dashboard');
      });
    } catch (e) {
      main.innerHTML = '<div class="card"><p>无法打开页面：' + esc(e.message) + '</p></div>';
    }
  }

  async function resolveAndOpen(target) {
    try {
      const r = await api('/api/resolve?target=' + encodeURIComponent(target));
      if (r && r.rel) {
        await openDoc(r.rel);
        return;
      }
    } catch (e) {}
    searchInput.value = target;
    runSearch(target);
  }

  function renderDashboard() {
    const s = state.summary;
    if (!s) return;
    const maxTool = Math.max(1, ...(s.top_tools || []).map(x => x.count));
    const maxDay = Math.max(1, ...(s.by_date || []).map(x => x.count));
    const toolBars = (s.top_tools || []).slice(0, 8).map(t =>
      '<div class="bar-row">' +
        '<span class="bar-name" title="' + esc(t.name) + '">' + esc(t.name) + '</span>' +
        '<span class="bar-track"><span class="bar-fill" style="width:' + Math.round((t.count / maxTool) * 100) + '%"></span></span>' +
        '<span class="bar-val">' + t.count + '</span>' +
      '</div>'
    ).join('') || '<div class="muted">暂无工具统计</div>';

    const actBars = (s.by_date || []).map(d =>
      '<div class="act-col" title="' + esc(d.date) + ' · ' + d.count + ' 个会话">' +
        '<div class="act-bar" style="height:' + Math.max(6, Math.round((d.count / maxDay) * 84)) + 'px"></div>' +
      '</div>'
    ).join('') || '<div class="muted">暂无日期分布</div>';

    const pitfalls = (s.top_pitfalls || []).map(t =>
      '<div class="row-item" data-doc="' + esc(t.rel) + '">' +
        '<div class="row-main">' +
          '<div class="row-title">' + esc(t.display_title || t.title) + '</div>' +
          (t.summary ? '<div class="row-sub">' + esc(t.summary) + '</div>' : '') +
        '</div>' +
        '<span class="badge">' + t.count + ' 会话</span>' +
      '</div>'
    ).join('') || '<div class="muted">暂无跨会话踩坑主题</div>';

    const recents = (s.recent_sessions || []).map(r =>
      '<div class="row-item" data-doc="' + esc(r.rel) + '">' +
        '<div class="row-main">' +
          '<div class="row-title">' + esc(r.title) + '</div>' +
          '<div class="row-sub">' + esc(r.date || '未知') + (r.project ? ' · ' + esc(r.project) : '') + (r.model ? ' · ' + esc(r.model) : '') + '</div>' +
        '</div>' +
        '<span class="badge">' + r.turns + ' 轮</span>' +
      '</div>'
    ).join('') || '<div class="muted">暂无会话记录</div>';

    main.innerHTML =
      '<div class="stats-grid">' +
        '<div class="stat-card"><div class="stat-v">' + s.sessions + '</div><div class="stat-l">会话存档</div><div class="stat-s">可全文检索</div></div>' +
        '<div class="stat-card"><div class="stat-v">' + s.projects + '</div><div class="stat-l">聚类项目</div><div class="stat-s">cwd + 共享文件</div></div>' +
        '<div class="stat-card"><div class="stat-v">' + s.topics + '</div><div class="stat-l">沉淀主题</div><div class="stat-s">' + (s.enriched_count || 0) + ' 个已增强</div></div>' +
        '<div class="stat-card"><div class="stat-v">' + s.tools_total + '</div><div class="stat-l">累计工具调用</div><div class="stat-s">' + (s.models_count || 0) + ' 种模型</div></div>' +
      '</div>' +
      '<div class="two-col">' +
        '<div class="card"><div class="card-head"><h3>近期活跃分布（最近 ' + (s.by_date || []).length + ' 天）</h3></div><div class="activity-bars">' + actBars + '</div></div>' +
        '<div class="card"><div class="card-head"><h3>高频工具 Top 8</h3></div>' + toolBars + '</div>' +
      '</div>' +
      '<div class="two-col">' +
        '<div class="card"><div class="card-head"><h3>高频踩坑主题</h3><button class="btn" data-jump="topics-pitfall">全部</button></div><div class="list-stack">' + pitfalls + '</div></div>' +
        '<div class="card"><div class="card-head"><h3>最近会话</h3><button class="btn" data-jump="sessions">全部</button></div><div class="list-stack">' + recents + '</div></div>' +
      '</div>';
  }

  async function renderProjects() {
    main.innerHTML = '<div class="empty">正在加载项目…</div>';
    const data = await api('/api/projects');
    state.projects = data.items || [];
    const html = state.projects.map(p =>
      '<div class="row-item" data-doc="' + esc(p.rel) + '">' +
        '<div class="row-main">' +
          '<div class="row-title">' + esc(p.name) + '</div>' +
          '<div class="row-sub">最近活跃：' + esc(p.last_active || '—') + ' · 累计工具：' + p.tools + (p.cwd ? ' · <code>' + esc(p.cwd) + '</code>' : '') + '</div>' +
        '</div>' +
        '<span class="badge">' + p.sessions + ' 会话</span>' +
      '</div>'
    ).join('') || '<div class="empty">没有项目页</div>';
    main.innerHTML = '<div class="card"><div class="card-head"><h2>项目列表（' + state.projects.length + '）</h2></div><div class="list-stack">' + html + '</div></div>';
  }

  async function renderTopics() {
    main.innerHTML = '<div class="empty">正在加载主题…</div>';
    const q = state.topicCat ? '?category=' + encodeURIComponent(state.topicCat) : '';
    const data = await api('/api/topics' + q);
    state.topics = data.items || [];
    const cats = ['', '踩坑', '代码', '工具'];
    const tabs = cats.map(c =>
      '<button class="btn ' + (state.topicCat === c ? 'active' : '') + '" data-topic-cat="' + esc(c) + '">' + (c || '全部') + '</button>'
    ).join('');
    const html = state.topics.map(t =>
      '<div class="row-item" data-doc="' + esc(t.rel) + '">' +
        '<div class="row-main">' +
          '<div class="row-title">' + esc(t.display_title || t.title) + '</div>' +
          (t.summary ? '<div class="row-sub">' + esc(t.summary) + '</div>' : '') +
          '<div class="chips"><span class="chip ' + catChipClass(t.category) + '">' + esc(t.category) + '</span>' +
          (t.display_title && t.display_title !== t.title ? '<span class="chip">指纹: ' + esc(t.title) + '</span>' : '') +
          '</div>' +
        '</div>' +
        '<span class="badge">' + t.count + ' 会话</span>' +
      '</div>'
    ).join('') || '<div class="empty">该分类下没有主题</div>';
    main.innerHTML = '<div class="card"><div class="card-head"><h2>主题分类（' + state.topics.length + '）</h2></div><div class="filter-bar">' + tabs + '</div><div class="list-stack">' + html + '</div></div>';
  }

  async function renderSessions() {
    main.innerHTML = '<div class="empty">正在加载会话…</div>';
    const f = state.sessionFilter;
    const params = new URLSearchParams();
    if (f.project) params.set('project', f.project);
    if (f.model) params.set('model', f.model);
    if (f.q) params.set('q', f.q);
    params.set('limit', '120');
    const data = await api('/api/sessions?' + params.toString());
    const items = data.items || [];
    const projs = (state.summary && state.summary.project_names) || [];
    const models = (state.summary && state.summary.model_names) || [];
    const projOpts = '<option value="">全部项目</option>' + projs.map(p => '<option value="' + esc(p) + '"' + (f.project === p ? ' selected' : '') + '>' + esc(p) + '</option>').join('');
    const modelOpts = '<option value="">全部模型</option>' + models.map(m => '<option value="' + esc(m) + '"' + (f.model === m ? ' selected' : '') + '>' + esc(m) + '</option>').join('');

    const html = items.map(s =>
      '<div class="row-item" data-doc="' + esc(s.rel) + '">' +
        '<div class="row-main">' +
          '<div class="row-title">' + esc(s.title) + '</div>' +
          '<div class="row-sub">' + esc(s.date || '未知') + (s.project ? ' · ' + esc(s.project) : '') + (s.model ? ' · ' + esc(s.model) : '') + ' · ' + s.tools + ' 次工具调用</div>' +
        '</div>' +
        '<span class="badge">' + s.turns + ' 轮</span>' +
      '</div>'
    ).join('') || '<div class="empty">没有匹配的会话</div>';

    main.innerHTML =
      '<div class="card">' +
        '<div class="card-head"><h2>会话列表（显示 ' + items.length + ' / 共 ' + data.total + '）</h2></div>' +
        '<div class="filter-bar">' +
          '<select id="flt-project">' + projOpts + '</select>' +
          '<select id="flt-model">' + modelOpts + '</select>' +
        '</div>' +
        '<div class="list-stack">' + html + '</div>' +
      '</div>';

    document.getElementById('flt-project').addEventListener('change', e => {
      state.sessionFilter.project = e.target.value;
      renderSessions();
    });
    document.getElementById('flt-model').addEventListener('change', e => {
      state.sessionFilter.model = e.target.value;
      renderSessions();
    });
  }

  async function runSearch(q) {
    q = (q || '').trim();
    if (!q) {
      navigate('dashboard');
      return;
    }
    state.view = 'search';
    setNavActive();
    main.innerHTML = '<div class="empty">正在搜索…</div>';
    const data = await api('/api/search?q=' + encodeURIComponent(q));
    const items = data.items || [];
    const html = items.map(it =>
      '<div class="row-item" data-doc="' + esc(it.rel) + '">' +
        '<div class="row-main">' +
          '<div class="row-title">' + highlight(it.title, q) + '</div>' +
          '<div class="row-sub">' + highlight(it.snippet || '', q) + '</div>' +
          '<div class="chips"><span class="chip">' + esc(it.kind) + '</span>' +
            (it.date ? '<span class="chip">' + esc(it.date) + '</span>' : '') +
          '</div>' +
        '</div>' +
      '</div>'
    ).join('') || '<div class="empty">未找到与「' + esc(q) + '」相关的内容</div>';
    main.innerHTML = '<div class="card"><div class="card-head"><h2>搜索「' + esc(q) + '」（' + items.length + ' 条命中）</h2></div><div class="list-stack">' + html + '</div></div>';
  }

  async function navigate(view) {
    state.view = view;
    setNavActive();
    if (view === 'dashboard') renderDashboard();
    else if (view === 'projects') await renderProjects();
    else if (view === 'topics') await renderTopics();
    else if (view === 'sessions') await renderSessions();
  }

  document.querySelectorAll('.nav-item[data-view]').forEach(el => {
    el.addEventListener('click', () => {
      if (el.dataset.view === 'topics') state.topicCat = '';
      navigate(el.dataset.view);
    });
  });
  document.querySelectorAll('.nav-item[data-cat]').forEach(el => {
    el.addEventListener('click', () => {
      state.topicCat = el.dataset.cat;
      navigate('topics');
    });
  });

  main.addEventListener('click', ev => {
    const wl = ev.target.closest('[data-wikilink]');
    if (wl) {
      ev.preventDefault();
      resolveAndOpen(wl.dataset.wikilink);
      return;
    }
    const row = ev.target.closest('[data-doc]');
    if (row) {
      openDoc(row.dataset.doc);
      return;
    }
    const jump = ev.target.closest('[data-jump]');
    if (jump) {
      if (jump.dataset.jump === 'topics-pitfall') {
        state.topicCat = '踩坑';
        navigate('topics');
      } else if (jump.dataset.jump === 'sessions') {
        navigate('sessions');
      }
      return;
    }
    const tcat = ev.target.closest('[data-topic-cat]');
    if (tcat) {
      state.topicCat = tcat.dataset.topicCat;
      renderTopics();
    }
  });

  let searchTimer = null;
  searchInput.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      const q = searchInput.value.trim();
      if (q) runSearch(q);
      else if (state.view === 'search') navigate('dashboard');
    }, 220);
  });
  searchInput.addEventListener('keydown', e => {
    if (e.key === 'Enter') {
      clearTimeout(searchTimer);
      runSearch(searchInput.value);
    }
  });

  document.addEventListener('keydown', e => {
    if (e.key === '/' && document.activeElement !== searchInput) {
      e.preventDefault();
      searchInput.focus();
    }
  });

  reloadBtn.addEventListener('click', async () => {
    reloadBtn.textContent = '刷新中…';
    try {
      await api('/api/reload', { method: 'POST' });
      await loadSummary();
      await navigate(state.view === 'doc' ? 'dashboard' : state.view);
    } finally {
      reloadBtn.textContent = '刷新索引';
    }
  });

  (async function init() {
    await loadSummary();
    renderDashboard();
  })().catch(err => {
    main.innerHTML = '<div class="card"><p>初始化失败：' + esc(err.message) + '</p></div>';
  });
})();
</script>
</body>
</html>
"""
