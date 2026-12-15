# 更新日志

## v0.2.0 — 2026-12-15

**本地 Web 检索台（`memloom serve`）+ 可选 `--enrich` 增强 + Codex Desktop 实测加固**

依然坚持纯 Python 3.9+ 标准库零第三方运行时依赖，不加 `--enrich` 时 `memloom build` 输出与 `v0.1` 逐字节一致：

- **新增 `memloom serve` 本地 Web 检索台**（`memloom/server.py`、`memloom/webui.py`）：
  - 基于标准库 `ThreadingHTTPServer`（默认仅绑定 `127.0.0.1:8765`），无需 Obsidian 即可在浏览器查看概览看板、30 天活跃柱状图、Top 工具分布、项目/主题/会话筛选、全文检索高亮、Markdown 正文与 `[[双链]]` 反向引用跳转；内置深/浅双主题。
  - 支持 `--build`（启动前增量构建）、`--open`（自动打开浏览器）及 `POST /api/reload` 热刷新索引；严格校验文档路径防止目录穿越。
- **新增可选 `--enrich` LLM 增强层**（`memloom/enrich.py`，默认关闭）：
  - 使用标准库 `urllib.request` 对接 OpenAI 兼容 `/chat/completions` 接口（支持 `OPENAI_API_KEY` / `MEMLOOM_LLM_API_KEY` 与 `--llm-base` / `--llm-model`），为主题生成直观中文别名（写入 YAML `aliases` 与管道双链 `[[target|别名]]`，不改变文件名以防断链）和 `## AI 跨会话摘要`。
  - 按主题证据摘要哈希增量缓存在 `<out>/.memloom/enrich.json`，未变动不重复请求；缺 Key 或接口异常时优雅降级回纯规则输出。
- **Codex Desktop 实测与噪声治理**：
  - `CodexAdapter` 补充 `session_meta.payload.base_instructions.provenance.model` 模型提取，过滤 `<EXTERNAL SESSION IMPORTED>` 等导入占位文本；`group._GENERIC_DIRS` 增补 `browser_sandbox` / `screenshots` / `uploads` / `references` / `.system_generated` 过滤。

新增 10 个测试（共 89 个）。

## v0.1.4 — 2026-11-26

**新增 Google Antigravity 适配器**

你和 Antigravity 的对话以前进不了记忆库：它的档案格式没人认。现在 memloom build 会自动读 ~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl，每个对话一页，和另外三种来源一起聚类。

- 只读 	ranscript.jsonl；同目录的 	ranscript_full.jsonl 是未截断的副本，读了会让每个对话出现两次，所以只按路径识别、不做内容嗅探。
- 用户的话取 <USER_REQUEST> 里的部分，框架附加的元数据和 SYSTEM_MESSAGE 提醒不进正文。
- 工具结果没有 call id，按顺序和未回应的调用配对；失败判定复用现有的报错规则。
- 档案没有标题和工作目录：标题取第一条像样的提问，工作目录显示「未知」。
- 真实数据验证：本机 9 个 Antigravity 对话，其中包括生成这条更新的那一个，11 条提问和工具用量都正确进了库。

新增 4 个测试（共 79 个）。

## v0.1.3 — 2026-11-26

**主题页里的假货少了一批**

用本机 176 个真实会话重建时，主题页里混着一批"不是主题"的页面。这一版只做降噪，不改输出格式：

- `ECONNREFUSED`、`ECONNRESET` 这类错误码识别不出来：规则只认裸的 `ECONN`。现在能认。
- 用户自己拒绝、取消工具调用（`the user cancelled` / `rejected`）被当成报错，凑出了「踩坑」页。现在不算。PowerShell 的 `CategoryInfo` / `FullyQualifiedErrorId` 包装行同理。
- `Traceback`、`Exit code N`、`pg.on("console", lambda …)` 这类没有症状的指纹，页面里只会堆满"出过错的会话"，标题什么也说明不了。现在不建页。
- `tasks/b08k6i984` 这类随机任务 ID，以及 `AppData`、`chrome-profile`、`Program Files` 等系统目录，不再生成「代码」页。

新增 4 个回归测试（共 75 个）。
## v0.1.2 — 2026-11-18

**页面标题停在括号中间**

`clip()` 按字符数硬切，于是 `你是资料提炼员。把一份 DSH(DeepSeek Harness)…` 的标题停在 `DSH(De` —— 括号没闭合，读起来像 bug 而不是截断。更麻烦的是存档里有一批标题**上游就已经被切坏了**（18 个字，同样停在括号里），照抄进来就是 8 个页面同款。
现在截断优先落在空格和标点，落不下就砍掉悬空的括号；写进库之前再统一 `settle()` 一次，不管标题从哪来都补成完整的样子。

**主题名被一句英文报错占满整行**

`踩坑-API Error： N Not enough point. Need N, reduce…` —— 51 个字，在文件列表里就是一条模糊的灰线。指纹截到 34 字之后又冒出新问题：不同的错误截完撞名，而当时的去重逻辑**直接丢掉第二个**，一跑就少了 5 个主题页。
现在撞名的合并成一页（会话取并集），既不丢页，也不必退回长名。最长主题名 51 → 37 字；主题从 62 页变 58 页，少的是 4 对同义错误的合页，不是丢内容。

**正文里的 `[[双链]]` 被当成真链接**

有人在会话里讨论 wikilink 写法，生成出来就是一条指向不存在页面的断链。现在正文里的 `[[` 会被转义：显示照旧，但不再变成链接。

**`clip()` 的改动一度把路径统计改坏了**

把 `clip()` 接到边界感知截断上之后，主题数 62 → 61、项目 9 → 8 —— 因为 `clip()` 也用来截工具摘要，而摘要是路径/命令提取的输入，切点一动，证据就少了。现在 `clip()` 保持原样，只有标题走 `tighten()`。
这个回归是用干净检出跑 A/B 对比出来的（`git worktree` 并排 build 同一批档案），不是读代码读出来的。

## v0.1.1 — 2026-11-18

**装错包的人会卡在第一步，而且永远猜不到原因**

PyPI 上早有一个同名的 `memloom`（别人的项目，v0.9.0）。`pip install memloom` 会装到它，命令行为完全不同 —— 这不是使用者能修的问题。README 现在把警告提到「快速开始」正上方，并给出唯一正确的写法 `pip install "memloom @ git+https://github.com/KrLito7/memloom"`；issue 表单第一栏也要求先确认装的到底是哪一个。

**第二次构建刷 133 行文件名，看起来像缓存没生效**

逐文件回显原本无条件打印，于是「复用 130 / 新解析 1」这种完全正常的第二次构建，屏幕长度和第一次一模一样。缓存明明生效了，用户却在怀疑它坏了。
现在默认只回显**本次真正解析**的文件：什么都没变就一行文件都没有，改了 3 个文件就正好 3 行。要全量加 `--verbose`（命中缓存的标 `·`），要彻底安静用 `-q`。

**README 里的测试数停在 47**

实际 59。顺带把「实测」那块刷成 2026-11-18 的真实数据（133 个档案 / 131 会话 / 205 页 / 冷 10.9s、热 2.65s），并加了一节「常见问题」：0 页、zstd 解不开、名字难听、第二次没变快 —— 这几个是装完最先撞上的。

**新增 issue 表单**

`.github/ISSUE_TEMPLATE/bug_report.yml` 先让选问题类型，强制贴 `doctor` 输出和完整命令；`config.yml` 关掉空白 issue，把「装之前先看这里」「常见问题」「加新来源」直接链到文档。

**CI 从上线起就是红的**

十次运行、十次失败，而且每一类都和环境有关，不是代码问题：`ubuntu-latest`（24.04）已经没有 setup-python 能装的 3.9；`python -m memloom scan` 在没有任何采集路径的机器上按设计返回 1，而全新 runner 正是这种机器，于是 editable 安装检查必然失败。现在 3.9 只在 `ubuntu-22.04` 上跑，`scan` 指向自带 fixtures，`doctor` 单独成步——环境问题和代码问题不再混在一起。
修的不是功能，是「这本库翻不动」的三个地方——用户第一次打开 vault 就会撞上。

**会话文件名全成 `-x`**

`slug()` 只放行 `[A-Za-z0-9]`，于是任何一个中文标题都被压成空串、退化成 `x`：实测 36 个会话页里 31 个叫 `2026-11-06-47117561-x.md`。文件名是 Obsidian 里唯一的识别线索（双链、搜索、文件列表全看它），这一条等于把库废掉。
现在保留 CJK（`[^\w]+` + `re.UNICODE`），文件名变成 `2026-11-07-575586b8-排查会话卡住不动问题.md`。

**定时任务的记录全部同名**

DSH 会把「你是这个账号的抖音助手。⏰」这样的常驻指令写成 `session/title`，28 个定时会话因此共用一句话当标题。同时 `_fallback_title` 也取第一条 prompt，撞上同一句话。
现在 `session/title` 与首条 prompt 若命中常驻指令模板（`⏰` / `现在时间` / `这一轮的工作目录` / `你是这个账号`），就当作无标题；仍是模板时退回「定时任务会话 · 本次实际用到的工具」。三条适配器共用 `adapters/base.py::fallback_title`。
同日同名的记录现在按**运行先后**补序号（`定时任务会话 · douyin_comments · 01` / `· 02`），由 `vault.number_duplicate_titles()` 在分桶前统一改标题——不同日期的同名不受影响，因为日期已经在文件名最前面。会话文件名的 slug 上限同时从 24 放宽到 32，否则 `· 01` 会被截成 `· 0` 而重新撞名。

**裸 `Error` 成了一个 26 会话的主题页**

`fingerprint()` 会剥掉行首 `Error:`，剩下可能只有 `Error` 这个词，而它出现在 26 个会话里，于是成为 `踩坑/` 里最大的一页，唯一证据是 `Error: {`。
现在错误指纹要先过 `is_informative_error()`：太短、或落在 `error / failed / traceback / exit code 1` 这类无主语词表里，就不建页。

**其他**

- 工具主题名剥掉 MCP 服务器前缀：`mcp__douyin__douyin_status` → `douyin_status`。
- 测试 47 → 56：新增 CJK slug、无主语错误、定时任务标题、工具名剥离的用例；`test_slug_is_ascii` 改为 `test_slug_keeps_cjk`。

## v0.1.0 — 2026-11-14

第一个能用的版本：把本机的 AI 编程会话档案，一条命令织成一本能翻的 Obsidian 记忆库。

**适配器（三种来源）**

- DSH `~/.dsh/sessions/**/*.zstd` —— 已验证：89 个真实档案 / 69 MB。多 frame 拼接的 zstd，按 `pyzstd` → Python 3.14+ `compression.zstd` → `node` → `zstd` 命令行四条路依次尝试。
- Claude Code `~/.claude/projects/<project>/*.jsonl` —— 已验证：27 个真实文件 / 220 MB，最大一个 120 MB。
- Codex `~/.codex/sessions/**/*.jsonl` —— beta：按已知格式实现，本机没有档案，**未经真实数据验证**。

**抽取（不调用任何 LLM）**

- 会话标题、时间跨度、模型、轮次、成本（有就取）、工具调用统计（次数 / 成败）。
- 证据：碰过的文件路径、执行过的命令、错误行。URL 先剔除再找路径，被包含的子路径去重，避免父目录霸榜。
- `reasoning` / `thinking` 一律不进正文 —— 那是模型的自言自语，不是会话内容。

**组织**

- 项目：`cwd` 归一化分桶 → 共享文件并查集合并 → 超过 12 个会话的桶按共享文件再切分，并用主要目录命名。
- 主题三类，全部是可验证的结构而不是关键词：同一错误指纹出现在 ≥ 2 个会话（`踩坑`）、同一二级路径出现在 ≥ 3 个会话（`代码`）、同一非通用命令出现在 ≥ 3 个会话（`工具`）。
- `代码` 主题还要过一道名字审查：头段是通用目录名、解释器名（`python3` 去掉版本数字后仍太泛）、打包产物（`.asar` / `.whl` / `.jar`）就不建页；`a／a` 这种重复段折叠成一段。所以这一栏讲的是「哪个项目的哪块地方」，不是一堆路径碎片。
- 错误指纹会把 UUID、时间戳、十六进制、长 id、数字归一化，让同一个 bug 在多个会话里归到一处；标题还会剥掉 `Error:` 这类包装词和行首 `<path>:` 占位符，让症状自己开头。

**渲染**

- 六个目录：`00-总索引` / `10-项目` / `20-会话` / `30-主题` / `90-原文归档` / `99-使用说明`。
- 每页带 `<!-- generated by memloom -->` 标记；清理只删带标记的页，你手写的笔记永远安全。
- 内容没变就不碰文件，重复构建零写入。

**增量**

- `<out>/.memloom/state.json` 记每条档案的 `size` + `mtime_ns` + 适配器名，`<out>/.memloom/cache/` 存解析结果。没变的档案直接读缓存。
- 本机实测（117 个档案 / 289 MB）：冷跑 14.1 s → 再跑 3.3 s → 第三跑 0.6 s，后两次 `written = 0`。
- `--full` 忽略缓存强制重解析；`--dry-run` 只读缓存不写。

**命令**

- `memloom doctor` —— 体检档案目录、zstd 后端、写盘权限。
- `memloom scan` —— 只扫描，列出每条来源的档案数、总量、后端。
- `memloom build --out DIR` —— 生成整本库；支持 `--root` / `--adapter` / `--since` / `--min-turns` / `--dry-run` / `--full` / `--json`。

**零依赖**：运行时只用 Python 标准库，Python 3.9+。`[zstd]`（pyzstd）和 `[dev]`（pytest）都是可选 extra。
