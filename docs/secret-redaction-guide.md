# 运行时密钥脱敏技术指南（Secret Redaction）

## 1. 问题与威胁模型

`tools/preflight.py` 只检查**源码仓库**是否混入本地路径，无法阻止用户在 AI 编程会话里曾经粘贴过的密钥被写入生成的记忆库。实测体检中，以下三条路径都会把明文凭据落盘或外发：

1. **增量缓存**：`.memloom/cache/*.json` 直接序列化解析后的原始 `Session`；
2. **Markdown 页面**：`20-会话/*.md` 与 `30-主题/*.md` 直接输出 `prompt`、`reply`、`tool.summary`、`tool.error`；
3. **可选摘要增强**：开启 `--enrich` 时，`topic.evidence` 与 `session.title` 会发送给外部 OpenAI 兼容接口。

## 2. 架构设计：为什么在 `load_all()` 最上游做确定性脱敏

- **纯标准库确定性正则**（零第三方依赖、离线快、结果可复现），不依赖 LLM。
- **插入点**：在 `memloom/vault.py:load_all()` 解析出 `Session` 后、**`cache.store()` 之前**调用 `redact_session(session)`。
  - 一次处理同时保护缓存、Markdown、`memloom serve` 本地检索台与 `--enrich` 外发上下文。
- **旧缓存失效**：将 `memloom/state.py:STATE_VERSION` 从 `1` 升至 `2`，老版本（未脱敏）缓存会在下次构建时自动失效重解析。
- **幂等性要求**：替换占位符固定为 `[REDACTED:<KIND>]`，二次执行脱敏输出必须与一次完全一致，避免破坏二次构建 `0 written` 的幂等门禁。

## 3. 脱敏规则与防误杀边界

| 规则类别 | 覆盖形态 | 防误杀约束 |
| :--- | :--- | :--- |
| API Key / Token | `sk-`（含 `sk-proj-` / `sk-ant-`）、`ghp_` / `gho_` / `ghu_` / `ghs_` / `github_pat_`、`AIza...`、`AKIA...` | 要求足够长度且包含真实字符混合；跳过 `xxxx` / `your-api-key` / `example` / `placeholder` / `demo` 等明显占位符 |
| Bearer / JWT | `Authorization: Bearer <token>`、`eyJ...` 三段式 JWT | 保留 `Bearer ` 头部便于排查日志，只掩码 token 本体 |
| 私钥块 | `-----BEGIN ... PRIVATE KEY----- ... -----END ... PRIVATE KEY-----` | 支持跨行匹配并整块替换 |
| URL 凭据 | `scheme://user:password@host` | 保留协议与主机，只掩码 `user:password` |
| 赋值型秘密 | `api_key=...` / `password: ...` / `secret=...` / `token=...` | 仅当变量名匹配敏感词且右侧值像真实凭据（非空、非函数调用/环境变量引用 `$VAR` / `os.environ` / `token_count` / `password_hash`）时替换 |

## 4. 四维评测与验收标准

由 `tests/test_redact.py` 使用**纯合成假样本**（运行期动态拼接，避免触发静态扫描）验证：

1. **Recall（真密钥检出）**：所有目标凭据形态均被替换且原文不可见；
2. **Precision（防误杀回归）**：占位符、Git SHA-1、UUID、文件路径、`token_count`、`password_hash`、`def redact_secret` 保持原样；
3. **Structure & Idempotency（结构与幂等）**：覆盖 `title`、`prompt`、`reply`、`tool.summary`、`tool.error`、`meta` 字符串值；支持同行多密钥与跨行私钥；二次脱敏结果完全一致；
4. **End-to-End（端到端防泄漏）**：`memloom build` 写入临时目录后，`.memloom/cache/*.json`、所有 `.md` 页面均无明文残留，且第二次 `build` 保持 `0 written / 0 parsed / N reused`。

## 5. 已知边界（非目标）

- 正则无法覆盖无固定前缀且不带敏感键名的自定义随机口令；
- 若历史只读原始会话存档中曾误留真实密钥，脱敏只能保护新生成的记忆库，**仍需人工在对应平台轮换/吊销旧密钥**。
