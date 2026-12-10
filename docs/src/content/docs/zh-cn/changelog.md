---
title: 变更记录
---

以下记录各个公开版本的变更。

## 0.90.1

- 终端详情视图（`Ctrl+O` / `/transcript`）现在会加载完整的模型调用详情与思考过程（不再显示被裁剪的空占位行），且多步工具调用回合在工具执行后也能保留非流式返回的思考内容。

## 0.90.0

- 将审批安全扫描中的解释器检测限定在 heredoc 正文与常规说明参数之外，把 PowerShell/POSIX heredoc 剥离合并为单次扫描，补充 PowerShell `iex`/`invoke-expression` 检测，并加固内联解释器代码中的凭证路径拆分扫描。
- 停止对话时自动清空排队中的后台唤醒任务，禁止已中断回合继续触发后续复盘或重新唤醒，隐藏零输出后台中断在前台对话中的幽灵提示，并在桌面端与终端对话中本地化中断原因显示。
- 将后台学习复盘与记忆整理独立至不可见的内部维护通道（`__maintenance__`），在 L4 层强制隔离允许调用的宿主工具边界，并在桌面端与终端 TUI 中统一展示后台状态与取消控制。
- 在「自定义」中用事件和事实仿真行为树，查看命中路径及是否会唤醒模型，不执行动作，也不记录使用次数。
- 支持在对话内直接播放视频（原生视频产物、自包含 HTML 交互卡片与本地 Markdown 媒体，带 HTTP Range 分片拖动），并修复桌面端中相对路径、文档内相对链接、带行号链接与跨项目本地文件点击打开时的路径解析。
- 当该身份尚无任何对话时，`the-harness --continue` 现在会给出清晰的用法错误提示，而不再以内部的 `max() arg is an empty sequence` 回溯报错。
- 在后台与同步上下文压缩时保留主模型的 KV-Cache 前缀（`system_extra`、已激活 `tools` 及历史推理剥离），并将包装聊天模型的 `Thought._complete()` 参数透传（`cancellation` 与 `tools`）与 `TaskRun._complete()` 对齐。
- 修复宿主对话进入终态且未生成 summary 文件时 `/api/stream` SSE 流无法结束的问题，并让 `api_limits` 同样作用于 `api_aliases` 别名路由（如 `/api/ghost/attach`）。
- 修复 `permissions.py` 与 `isolation.py` 中的内核审计钩子绕过漏洞：基于解析后路径检测凭证访问、校验 `os.symlink` 目标路径、为 `os.exec*`/`os.spawn*`/`os.posix_spawn` 还原完整 `argv`、在 `install_private_guard` 中规范化 Windows `\\?\` 扩展路径，并在 `install_network_guard` 中拦截未授权 UDP 与 DNS 解析调用。
- 加固 L4 审批分类逻辑：防止外部工具通过嵌套参数或自由文本伪造 `harness-host` 桥接工具，阻止带管道/换行/命令替换/危险标志的 Shell 命令被误判为只读或绕过凭证检测，并在规范动词中保留 `irreversible` 效应类型。
- 对 MCP OAuth 本地回调页进行 HTML 转义并添加严格 CSP，校验所有发现的 OAuth 元数据与端点仅允许 `http://`/`https://` 协议，使用恒定时间比对 `state`，并在客户端注册失败时关闭监听套接字防止泄漏。
- 对无需分块 `cache_control` 标记的 OpenAI 兼容接口将纯文本消息块数组展平为普通字符串、移除与其他内容并存的空文本块，并将提供商 HTTP 错误详情截断上限从 500 提升至 2000 字符，避免校验报错丢失关键分支信息。
- 当周期性反应处在尚未成立的条件之下时，不再让反应循环满速空转；它会退避等待，并在条件成立时立即触发。
- 在 `read_sse()` 中忽略不含数据的 SSE 事件（如 `event: ping\n\n`）并在 `_read_sse()` 中跳过空负载以避免 `JSONDecodeError` 中断流式输出，同时保留流式返回的 `annotations`（`url_citation`）。
- 拒绝以 `-` 开头的 SSH 主机名和用户名，并在 OpenSSH 命令参数中于目标主机前添加 `--` 选项终止符。
- 在 `TaskRun._out_program` 中强制执行 `action_guard("python", ...)`，防止 XML `<python>` 代码块绕过生长行为树的 `action_stop` 拦截规则，并将原生 `verify` 的 `ThoughtCancelled` 回退原因由无效的 `"event"` 修正为合法的 `"verify"`。
- 移除终端 TUI 中 `"merge"` 与 `"steer"` 的仅单会话限制，使 Agent 对话中的 worktree `/merge` 与实时 `/steer` 可正常触发，并将 `/calendar` 重复选项与后端 `(None, "daily", "weekly")` 对齐（将“不重复”规范化为 `None`）。

## 0.89.0

- ACP 会话优先通过协议原生 `systemPrompt` 追加（标准 `sessionCapabilities.systemPrompt` 与 Antigravity `_meta.antigravity.systemPrompt.append`）或隔离会话目录内统一的 `AGENTS.md`（Gemini CLI 通过 `.gemini/settings.json` 指向同一份 `AGENTS.md`，绝不写入用户项目目录）交付静态身份与行为准则；原生 API 会话将每轮动态上下文按时间顺序以对话中 `system` 消息交付（对仅支持首条 `system` 的模型自动折叠），并移除外部附件式与磁盘文件名提示的异化包装。
- 对齐 `instructions.py` 与 `settings.py` 的默认 `max_bytes`（65,536 字节），在启动 Codex ACP 时桥接 `instructions.max_bytes` 到 `project_doc_max_bytes`（不降级更高的用户配置），并声明 ACP `session.notices` 能力以将适配器告警收进结构化 trace 记录，不再混入助手回复气泡。
- 将 Harness 管理的临时 ACP 预工具钩子配置文件从工作区与目录变更快照中排除，使隔离目录 `AGENTS.md` 同步具备按字节幂等性，避免静默 `active_idle` 唤醒被误判为工作区改动并反复循环；同时在 `approval.is_host_bridge_tool` 中兼容 Antigravity `default_api:` 前缀。
- 将热记忆装配开放为行为树上下文提供器（通过 `context_assembly` 下的软种子节点 `hot_memory_context` 提供 `hot_memory`，遵循禁用、删除与条件修改及 L4 共享房间隔离，且不会复活已删除节点）；在 `Learning.notes()`、ACP 静默做梦记忆载荷与 `TaskRun` 宿主工具输出中以显式溢出/截断提示替代静默截断，同时将裁剪掉的 `ExperienceStream` 条目归档至 `experience-archive.jsonl`（私人对话中可通过 `life__inspect_evidence` 查回）；并在程序技能运行完成后发出内部 `skill.completed` 事件，支持零模型调用的响应式行为树串联且不产生多余默认唤醒。
- 将 Tier 1 动作经树护栏（`_assemble_action_reflex`）统一覆盖 `Life.act()`（含 `commons.*`）、直连 API 与 ACP MCP 双面的全部 `life__*` 宿主工具以及直连 API 原生 `python` 执行（`TaskRun.action_guard`），并派发宿主核验的内部 `action.refused` 事件；将缺失或已归档的记忆指针、技能注入错误或截断以及轮次上下文块错误显式呈现（共享房间内执行 L4 脱敏）而非静默吞掉；同时防止 `policy_compiler.distill()` 复活已被显式删除的行为树节点。
- 常驻 agent 空闲时开销更低。节奏和预算检查每个 tick 会多次读取当天的花费，现在只有花费文件变化时才重新解析；学习模块空闲时检查是否需要整理记忆，读取记忆版本号时不再打开每一条记忆。
- 常驻 Agent 启动时按身份隔离异常，自动隔离损坏的运行时状态文件与残留 git 锁并重试，在服务未启动时直接展示真实失败原因，并支持在侧边栏一键原位恢复与无 Life 依赖的 Agent 自动诊断修复（`POST /api/host/recover`、`POST /api/agent/recover`）。
- Agent 现已支持通过统一工具（`life__chat`）自主开启和管理可见的新窗口与嵌套子窗口，支持自动 Git Worktree 隔离、上下文分叉、同批完成汇总唤醒与 L4 安全护栏；桌面端侧边栏、对话内联卡片、顶部父级面包屑，以及 TUI（`/sessions`、`/fork`）和 CLI（`chats new --parent --fork`、`chats ls`）保持一致的树形嵌套体验。
- 你选的 Claude Code、Codex 和其他 agent 现在在所有地方都自己干活，包括 `the-harness run`，浏览器、桌面、SSH 项目和空间作为工具交给它们；不再把它们当模型调用。带学习库或预算的任务需要带 API key 的模型或本机模型；以前把 agent 当模型开始的会话不能继续，请新开一个。在你接入并允许它行动的项目文件夹和 SSH 工作区里，你让它做的推送和删除不再等批准。
- 常驻对话在 API 模型与 ACP 代理两条路径下全面对齐：清理冲突的旧核心学习/记忆/反射提示并去重每分钟上下文、同步并实时生效 `/mode` 权限与共享空间隔离、将已配置的外部 MCP Connectors 接入 ACP。
- 按权责对等原则彻底理顺两套正交权限轴：主人发起的对话完全由执行模式（`plan` / `ask` / `auto` / `full`）决定，其中「完整权限」真正免审批直接执行、「自动模式」在工作区内可逆操作免问而越界发送/删除与凭证访问弹一次性审批；后台自主轮次严格遵守 `Auth_t(e) = Cap(e) ∩ Norm_t(e)`，个人空间内自主增删不再找主人审批，场所协作规范支持按效应细粒度收放且自主轮次只能收紧、不能自解主人约束，同时修复 shell 文本载荷（如 PR 正文、commit 信息）提到凭证路径时的误判。
- 对话现已默认开启自动上下文压缩（已知模型窗口时按 80% 比例触发，否则默认 150,000 tokens；设 `compact_at_tokens = 0` 可关闭），缓存冷后同时清理原生工具调用历史输出，并在遇到 HTTP 400 超长上下文报错时自动分块应急压缩并重试。失败轮次不再向历史雪球式追加未发送消息，自主唤醒连续报错改为指数退避，`/compact` 保持工具调用配对并支持超长历史分块摘要，超窗报错准确提示 `context_too_long`。
- 真正自动运行的 Agent 现已支持带指数退避的内生空闲巡检、多生命周期持久化意图、首次接触所有权对齐与按工作区作用域生效的协作规范、纯特质 `SOUL.md` 优先治理、跨 API/ACP 后端的有机行为树编译与重启后零模型调用接管，以及 Windows 内核子进程标准输入隔离修复。
- 将自主思考与主动发言解耦：统一会话时间戳，新增 `send`、`react`、`set_presence` 原语，并在桌面端与 TUI 同步展示消息表态与在线状态。
- 新增第二阶段持续思考引擎：第一人称 Prefill-Thought 起手（`sender="internal"`）、因果驱动的 `turn.settled -> thought_momentum` 续思、统一 `kind="thread"` 开放线索与 L4 隔离的跨空间 `spaces_overview` 概览。
- 新增真正自动运行的 Agent 第三阶段（本地多智能体公共空间 Commons）与第四阶段（通用世界订阅 Feeds + 私人被动作品橱窗 Showcase）： - 基于标准 Agent Space Protocol（ASP v0）实现零配置本地多智能体 `CommonsSpace`（`packages/agent/harness_agent/commons.py`），由 `life.Service` 自动托管，支持多房间持久化、`send`/`react`/`create_room`/`read`/`set_presence`、防回声、主人参与及共享房间严格 L4 隐私隔离。 - 在私人 `spaces_overview` 唤醒中呈现客观的本地 Commons 房间与同伴在线状态（共享对话中严格零字节隔离）。 - 新增无领域先验的 `FeedWatch` 与 `FeedSpace`（`packages/agent/harness_agent/feeds.py`），支持 RSS 2.0、Atom 1.0、JSON Feed 及任意网页内容哈希差分，通过 L3 零模型成本轮询仅在出现真实新条目时触发 `feed.new_item`。 - 新增私人空间被动作品橱窗 `Showcase`（`packages/agent/harness_agent/showcase.py`），在 L4 权限边界约束下陈列 Markdown、HTML、SVG/图片、文本或工作区作品而不刷屏主对话流。 - 打通跨前端单一事实源：Host HTTP API（`/api/agent/commons`、`/api/agent/showcase`、`/api/agent/feeds`）、桌面端（`commons.js` 空间视图，支持浅色/深色主题）、终端 TUI（`/commons`、`/showcase`、`/feeds`）与 CLI（`the-harness commons|showcase|feeds`）。 - 将 `turn.settled` 持续思考动量严格限定于 `main`（单脑个人空间收敛），并将 `sleep.deferred_ready` 唤醒原因统一为第一人称（`"what piled up while I was asleep"`）。
- browser 包又能和当前的 computer 包装在一起了，提示的升级命令也写的是这个版本。
- 常驻和 ACP 项目对话现在可以直接调用隔离后台浏览器并查看实时画面（`browser__open` / `browser__look` / `browser__read` / `browser__elements` / `browser__act` / `browser__close`），也可以通过 `life__open_preview` 主动在桌面 App 侧边栏打开网页或本地开发服预览。
- 所有内置与自动编译的行为树节点统一由单一双语目录提供展示名称，并在「自定义」、「学习与记忆」与终端 TUI 中共用，消除中英文混杂与后缀不统一的问题。
- 日历周视图现采用类似 Google Calendar 的阶梯层叠布局解决窄列重叠遮挡，并按左侧分类（计划任务、自主运行、学习）分色折叠密集事件；行为树触发与静默空转唤醒不再写入日历，同时「暂停 / 休眠」层在桌面端、TUI 与 CLI 中实时展示进行中与历史暂停/休眠时段。
- 日历现在会在桌面应用和终端 `/calendar` 中实时显示正在运行中的轮次，直到该轮次结束。
- 为 CDL 纯指令声明式行为（`step_kind="declarative_behavior"`）分离事实性闭环记账与降级/零模型晋升闸门：在 `Learner` 与 `Learning` 中每次正向闭环或耗尽运行均以 `allow_demote=False` 如实记录 `uses`、`last_used`、`achieved`/`unachieved`/`checked` 与 `achieve_rate`，在 `Learning.skills()` 列表项中透出 `last_used`，并支持通过 `find_skills_achieving(..., executable_only=False)` 按目标检索声明式行为，同时保持默认零模型自动填充（`executable_only=True`）与 `is_executable_skill_row()` 行为树晋升闸门不变。
- 新增 CDL 协议第一阶段 MVP 核心：支持 `SKILL.md` 声明式元数据（`achieves`、`params`、`assert_pre`、`effects`、`check`、`commit_policy`）、带 L4 只读强制约束的宿主真实状态只读 `program`/`observe` 校验、独立的 `unachieved` 结案状态与 `skill.unachieved` 行为树唤醒、`host_check` 目标达成评分、带 `check_disputed` 隔离的达成率晋升/降级机制，以及更丰富的 `decision-trace.jsonl` 记录。
- 新增 CDL 协议第二阶段支持：无隐藏定时器的事件驱动 `kind: receipt` 校验闭环（`pending-checks.json` 持久化、待定分母隔离、事件触发即刻结案写入 `goal_completion`、事件/状态/做梦路径下的惰性超时过期与自动降级、`dispute_check` 兼容以及经 L4 脱敏的 `life__state` 可见性），同时支持混合 `steps`（`sequential` / `unordered` / `promotable` `<L, M, R>`）与可恢复局部 `achieve` 空洞（零模型目标匹配技能派发、`skill.achieve_hole` 行为树唤醒、有界 `max_attempts` 及宿主核验的只读续跑）。
- 新增 CDL 协议第四阶段支持：纯标准库双向 `.cdl` 编解码器（`packages/agent/harness_agent/cdl_codec.py`），覆盖 WAFR 2024 CDL-Core 语法（`typedef`、`feature`、`controller`、`generator`、`behavior`/`action`、`goal:`、支持 `let`/`bind ... where`/`assert`/`do`/`achieve`/`commit`/`sequential`/`unordered`/`foreach`/`promotable` `<L, M, R>` 的 `body:` 以及 `eff:`）；提供带行列号诊断的 Appendix D.1 静态校验器（拒绝 `while` 循环及直接/间接自递归行为环）、技能与标准生长行为树无损往返导入导出器与局部 `achieve` 空洞编译、可选有界闭世界符号预验证器（Crow-IW / Proposition 1），以及 `harness cdl validate | import | export` 命令行工具。
- 工具调用前的中间过渡话现在会按时间线定型在工具活动组上方并清空流式回复缓冲，工具结束后进入下一轮思考或等待时能正常显示思考/工作中的活跃状态，不再卡在旧句子的闪烁光标上。
- 聊天时间线默认隐藏无实质产出的后台观察记录，分页按真实对话条数切分（可在 `general.background_activity` 中切换回折叠显示）。智能体忙碌期间发送的新消息直接以未读气泡形式按时间顺序显示在当前回复下方，支持立即处理、编辑与撤回。
- **连续静默后台唤醒与步骤合并为单条可展开摘要**：桌面端（`chat.js`）与 TUI（`src/harness/tui/agent.py`）现将后台静默唤醒内的成功工具步骤与 `woken`/`done`/`event`/`reaction` 合并为一条紧凑摘要（如 `后台观察 · 6 次唤醒 · 9 步 · 14 秒`），避免交替刷屏；正在运行中的轮次、用户对话、产生回复/审批/报错或步骤失败的轮次不折叠，点击仍可展开查看完整步骤明细与 Timeline 跳转。 - **非消息后台活动不触发未读与“有新消息”提醒**：收敛后端 `Chats._counts_as_unread()` 仅对真正来信 `event` 与需处理提醒记未读、记录 `last_unread_seq` 防止尾随后台记录阻挡 `opened(through=...)` 清除已读、后台 learning 静默错误标记 `quiet=True`，并禁止静默后台唤醒把上滚时的 `.pg-latest` 浮标误点亮为「有新消息」。
- 公共空间房间现在在所有模型底座下统一收口工具权限边界，按序号精准贴反应，在静音（`off`）策略下直接截断唤醒，把跨窗口发进房间的消息被动同步进房间上下文，发消息前自动校验是否有新消息到达以防撞车与过时回复，将本机自养公共空间与外部陌生群聊的记忆权限分层，对点名他人的旁观消息零成本静默并在后续被点名时自动补齐上下文，同时修复新窗口结束后自动复盘漏跑的问题。
- 公共空间房间对话现在会直接合并共享房间的历史消息，新加入或曾离线的 agent 也能完整看到之前的发言。
- 为多人空间（Commons）补齐房间重命名与删除、单条消息删除、桌面右键菜单与悬停快捷操作、消息正文划选复制引用及多行输入框（同步覆盖桌面端、Host 接口与终端 `/commons` 命令）。
- 为本地公共空间新增沙盒共享文件目录（`<data>/commons/files/`）与可配置权限策略（`do` 自由 / `ask` 需审批 / `off` 禁言，接入统一审批管线），并将「空间（公共空间 / 作品橱窗 / 世界订阅）」桌面端 UI 统一到主对话与自定义页的圆角浮起舞台与设计令牌。
- 打包收口 PR #417、#418 与 #419 评审遗留小项：对齐 `_chat_of` 对 `kind="space"` 的共享空间判定，修复 Native API 与 ACP 在 `Capabilities:` 中 `end_turn_silent` 的一致性，收敛维护驱逐辅助逻辑与游标键常量并明确锁序及账本级原子性说明，统一 `harness_app.shell` 的 Windows 无黑框辅助函数，以及为 TUI `!cmd` 子进程显式断开标准输入（`DEVNULL`）。
- 主人发起的对话在访问凭证文件或目录（例如 `~/.ssh/config` 或 `.env`）时，改为弹出一次性审批卡请主人批准（完整权限模式下同样需要确认），不再未经询问直接拒绝；后台自主轮次与非主人对话仍保持拒绝。
- 识别 Cursor ACP `harness-host` MCP 桥接格式（`<server>: <tool>`、`providerIdentifier`/`toolName` 及重名权限标题）同时拦截伪造的外部 MCP 服务；延迟并抑制 Cursor 针对宿主桥接调用产生的匿名 `MCP: tool` 占位步骤，使静默轮次正常落稳而不触发唤醒风暴或重复 UI 步骤；在 `inspect_evidence` 中支持裸 `#handoff-` / `#act-` 行动 ID，并避免将未投递的 `room.handoff` 唤醒记为已完成正文。
- 新增 Cursor JSONL 聊天记录导入（支持 `the-harness sessions import cursor PATH.jsonl`、终端 `/import cursor PATH.jsonl` 以及桌面端 **设置 → 数据 → 聊天记录**），并在 CLI、终端、宿主 API 与桌面端共享统一的导入格式注册表。
- **开机自启与启动自动恢复默认开启**： - `agent.autostart`（「开机后继续工作」）在设置项、Windows 安装向导、Tauri 桌面壳（一次性首次默认标记，始终尊重用户手动关闭的选择）、GUI 与 TUI 首次引导中均改为默认开启。 - 新增全局设置项 `agent.auto_resume`（「启动时自动恢复未完成工作」，默认开启），在设置 › 通用、TUI `/settings` 与 CLI `the-harness config` 同步呈现。应用重启、更新重启或异常断电重启后，`Life` 自动从已保存的断点续跑上次被中断的工作（带连续 2 次防崩溃循环上限，且不会自动恢复用户手动停止、暂停或已排队新指令的对话）。
- 按 `reasoning_effort` 动态缩放默认 `max_output_tokens`（默认/none/minimal/low 为 `16384`、medium 为 `32768`、high/xhigh/max 为 `65536`），避免高推理档位模型及 thinking budget 在 8192 处被截断或钳制，同时严格保留显式配置的正数 `max_output_tokens`；并在原生工具调用模式下为 `finish_reason="length"` 截断提示使用准确的原生工具续推措辞。
- 在安全层、智能体审批、桌面端 GUI 与终端 TUI 中新增「本场所始终允许」审批选项：对某场所的越界效应（`send`、`publish`、`pay`、`delete`、`irreversible`）批准后，会持久化一条主人签名的场所规范（`Norm_t(e)`），同步放行该场所下各子窗口/worktree 中并发等待的同类审批，并在重启后持续生效于后续自动运行与 `auto` 模式主人轮次；同时对 `credentials`、`login`、`plan`/`ask` 模式及其他场所严格默认关闭拦截。
- 同一身份在个人主对话、项目工作区与本地 Commons 之间共享统一且脱敏、带来源标注的连续经历流；进入外部共享群聊时仅投影脱敏后的高层活动摘要，并在上下文压缩后继续保留发言者与场景归属。
- 加固 CDL 校验严谨性：将 `check_disputed` 计入 `achieve_rate` 分母并在标记 `check_needs_repair` 时阻止晋升（同时保持争议运行不触发降级）；要求内联 `observe` 争议证据显式声明 `expect` 且 `experience:` 争议记录归属同一技能；对所有 `program` 类型 `check.py` 执行强制 L4 只读护栏，并通过执行前基线检查区分 `already_satisfied` 与真实状态迁移达成；同时在 `cdl_goal_matches` 中对具体字面目标参数执行大小写敏感匹配。
- 修复无墙钟上限（`max_wall_seconds` 未设置或为 `0`）的交互/常驻对话在触发预计算上下文压缩时，因 `Thought.deadline` 为 `None` 导致 `TypeError: unsupported operand type(s) for -: 'NoneType' and 'float'` 并在后续唤醒中持续循环报错的问题；同时在 `TaskRun.cancel()` / `close()` 时立即取消进行中的预计算压缩请求，避免停止轮次时卡住等待后台摘要。
- 修复了主对话向下只读探测目录时常见只读命令（`powershell` `Get-ChildItem`、`cmd /c dir`、只读 `python -c`、`echo`/`ls` 管道等）被 L4 写边界误拦的问题并精简报错文案；同时在桌面端与 TUI 中将内部自演化记录（`learned`、`tree_evolve`、`remember`、`intend`、`norm` 等）默认收进可展开折叠行，不再裸露大段 JSON 在回复上方。
- 「本会话始终允许」授权现已持久化保存以防宿主重启后失效，批准时会一并放行同一会话中已并发排队的同类请求，并统一识别带全局参数的 `git` 命令（如 `git -c ... push`）。
- 多人共享房间现会在 Claude Code ACP、Codex ACP、其他外部 ACP 适配器与原生 API 运行时中剥离用户全局与外部账号 MCP 服务，并在 L4 权限闸门硬拦截非宿主机 MCP 调用。
- 强制共享房间在所有唤醒来源（`commons.message`、`room.handoff` 与主人消息）下保持完全一致的工具集合，并在挂载、提示词、执行与 ACP 权限/征询边界全面封堵 `life__history` 与所有非白名单宿主工具。
- 并行工具调用批次中的错误不再被 `end_turn_silent` 静默吞掉，跨作用域写入同名记忆不再误报版本冲突，临时性的宿主工具报错会正确标记为失败而非安全拒绝，后台对话时间线保留完整的操作标签并防止间隔数小时的唤醒被合并为超长活动。
- 通过 `learn_skill`（内联 `code` 或 `script_path`）与 `approve` 准入的可执行技能现在会在落库前通过内核 `stage_entries` 加载门禁；TaskRun 启动加载会按条目隔离异常学习技能而非静默禁用全部已学技能；静默复盘与做梦整理会在触发或接近 2,000 字符上限时主动压缩或拆分记忆并重试。
- 修复 Windows 内核临时目录权限重试风暴（上万次 `mkdtemp`/`mkstemp` 循环刷爆 `events.jsonl`），将 `Trace(..., append=True)` 改为 O(1) 尾部恢复以替代全文件 JSON 解析，并为智能体每秒空闲 tick 读取（`ExperienceStream`、`MaintenanceEngine` 与 `Identity.workspace_snapshot`）加入文件 stat 缓存。
- 修复 Windows 与 Codex ACP 下的两处共享房间实战阻塞： - 在 `isolation.hidden_roots()` 中保护仅限 POSIX 的 `os.getuid()`、在 `install_file_guard()` 中规范化 Windows 路径、避免在非 Linux 主机调用 Linux `unshare`（`sandbox_available()`），并为共享房间/非主人 `TaskRun` 会话采用 `isolation = "auto"`，使 Windows 原生智能体带内核级隔离护栏正常启动。 - 识别点分隔的 Codex ACP 宿主桥接工具名（`mcp.harness-host.<tool>`）及 `rawInput.server == "harness-host"`，将 `session/update`（`tool_call`）中的 `toolCallId` 关联至 `session/request_permission` 与 `elicitation/create`，并对 Codex ACP MCP 工具审批统一应用 L4 宿主桥接权限矩阵。
- 修复安静回合后后台空转高频连环唤醒的问题，在静默完成时保留真实内部思考摘要，并清理「后台观察」中重复的反应/唤醒行与未本地化英文标签。
- 修复自主续思在非 prefill 模型（如 DeepSeek）上被误当成用户输入的问题：保留第一人称自驱起手，不支持尾置 `assistant` prefill 的模型改为使用 `[HH:MM | self]` 与 `<inner_thought>...</inner_thought>` 明确区分「自己」与 `[HH:MM | owner]`；开启 `supports_prefill` 的模型则仅在末尾 `assistant` 角色中注入，不再重复写入 `user` 消息。
- 修复通过 PyPI、uv tool 或桌面应用安装的 The Harness 无法加载扩展包宿主模块的问题：此前 session host 虽已识别扩展包但未将其目录加入导入路径，导致 `the-harness doctor` 报告 agent、computer、external-agents 与 workspace 等包「did not import」且对应功能缺失，仅源码目录可正常运行。
- 一步接入邮件：Gmail 在浏览器里用 Google 账号登录；其他邮箱（QQ 邮箱、163、iCloud 等）用授权码添加。agent 可以搜索邮箱、阅读邮件、列出文件夹和写草稿；不会发送任何邮件，阅读也不会把邮件标为已读。授权服务器不允许客户端自行注册时（比如 Google），MCP 服务器现在可以用为 The Harness 注册的 OAuth 客户端登录（Google：`HARNESS_GOOGLE_CLIENT_ID`、`HARNESS_GOOGLE_CLIENT_SECRET`）。
- MCP 服务现在可以从目录一键添加（自定义 › MCP 与连接器、`/mcp`、`the-harness mcp browse | install`）：需要登录的会打开你的浏览器，你同意后就连上（OAuth）；需要密钥的只问这一项；搜索时还会查官方 MCP Registry。已连接的服务显示状态和工具，每个工具都有开关，可以直接修改；也可以用命令、URL，或 Claude Desktop、Cursor、VS Code 的 JSON 手动添加。
- 审批请求全链路改用不透明机器 ID（`apr_<hex>`），不再在桌面通知、GUI 审批卡片、审批条、收件箱和 TUI 中暴露 `A1`–`A99` 短码，短码仅保留给纯文本外部频道使用；同时本地化内置审批原因、在凭证/登录类审批上隐藏“本会话允许”按钮并去掉当前会话标题重复。Commons 消息改用 16 位不透明十六进制 ID，并新增结构化 `reply_to` / `reply_preview` 回复引用协议及 GUI/TUI 原生回复交互。
- 大幅加速桌面端与后端切换 Agent 身份的响应速度：在 `harness.settings.SCHEMA` 中按包缓存键复用 `settings.toml` 发现结果（仅在 `packages_changed()` 或环境变化时失效，消除 `Agent.list()` 中数千次重复 `stat()` 调用），将 `Identity.workspace_usage_bytes()` 改为 30 秒 TTL + 过期后后台异步刷新（stale-while-revalidate），并在前端 `useIdentity()` 中消除串行瀑布流与重复的 `/api/agent/identities` 请求，使主对话视图与侧边栏列表并行立即切换、`slow()` 放到后台异步刷新。
- 修复原生 API（`TaskRun`）个人行动账本在写入侧与注入侧的对等问题，补齐跨轮与重启后的显式 `handoff_id` 核销及房间发言 `completed_handoffs` 回执，并在 `intention.due` 与 `commons.send` 双路径上将触发来源统一拆分为 `trigger_initiator` 与 `trigger_channel_trust`。
- 在 TaskRun/API 与 ACP 双后端统一收紧共享房间隔离（移除本地命令/脚本与工作区工具面），所有提示词工具说明严格按当前实际挂载工具动态生成，在每轮 `Capabilities:` 头部明确前置窗口身份（共享房间 `mouth-only` vs 私人 1:1 / 项目窗口 `full-hands`）与实际可用工具边界，并开放受 L4 约束、带来源标记的房间到个人空间交接口（仅允许 `life__intend(op="add")` 入队为 `main` 的 `incubating` `thread`，标注 `untrusted_source` 与 `authority="peer"`，不自动唤醒、不提权）。
- 多方共享房间现已严格锁定 Codex ACP、Antigravity ACP 及其他外部 ACP 适配器的内置命令与文件编辑权限，强制启用只读或询问会话模式，并在权限边界拦截本地工具与标题伪装绕过。
- 新增可执行技能脚本结晶化（`script_path`/`test_path` 与 `bt_mount_suggestion`）、按场所生效的行为提示、带自动降级回退的多步 `Sequence`/`Selector` 行为树技能执行、安全对话内图片产出物（通过 `/api/app/artifact?raw=1` 渲染 `.png`/`.jpg`/`.webp`/`.svg`，强制严格 CSP、`nosniff` 与 L4 读取范围隔离），以及外部 MCP 连接器 `on_demand` 按需懒加载。
- 点击停止或按下 Esc 时，桌面端与终端会立即进入「正在停止…」状态（超过 3 秒未结束时自动升级为可点击的「强制停止」），并立即中断运行中的 kernel、ACP 回合与启动等待，不再干等 grace 超时或因外部 CLI 卡死而挂起。
- 发送消息后、智能体接手之前停止对话，模型不会再回答这条消息：这一轮以停止结束，消息仍保留在对话中。被关闭或用完模型调用次数的一轮，不再返回上一轮的回答。
- 为技能上报增加独立的 Behavior Tree 高优先级分发节点（并在忙碌/休眠时保底不丢），将智能体自身编辑产生的 `folder.changed` 事件接入行为树并要求显式声明接自改（`own: true` / `match.own` / `match.provenance`）以免误触原有外部变动枝干，新增 `life__forget_skill` 工具以干净删除废弃技能，在本地 Commons 房间交接提供 `source_message_id` 时附加主机核验的 `verified_owner_message`，并加固个人行动账本（零工具自述不入账、递条仅由处理轮次标记已发、写入机器可判来源与硬约束真实前因、高频习惯分桶不挤掉主人对话）。
- 恢复一个还没保存任何内容就失败了的对话（比如模型没能启动）时，现在会显示它的记录，也就是你的消息和失败原因，而不是一片空白。
- 终端对话里，你开着某个对话时 agent 在里面说的内容不再计为未读：刚读完的对话在列表里不会再显示"4 new"；在你看到的内容之后才到的消息仍然算未读。
- 将本地权限仲裁统一为第一性原理的空间划分与权威模型（`SpaceTable`：`workspace`、`folder`、`unconnected` 及非目录空间）、单一纯函数策略 `evaluate_policy(...)` 与单调格聚合 `combine_verdicts`（`refuse > approve > allow`），彻底移除 `_targets_personal_workspace`、`_is_unconnected_path`、`_check_scope_write` 等所有个人空间特例判断。Shell 目标解析现严格区分命令可执行文件、只读 URL 与写/删目标路径：调用系统可执行文件（如浏览器）不会再误污染目标空间，同时自主模式下对未连接目录（如 `%TEMP%`）的写/删操作会直接客观拒绝而不再挂起审批卡片。此外修复了 `approval.py` 对 `read_file`/`delete_file` 工具的效果分类、修复了 TUI `chat.py` 对不透明 `apr_` 审批 ID 的弹窗匹配，并补齐覆盖全部 36,288 个策略状态的形式化完备性验证测试。
- 已在此设备停用的身份现在可以直接在「设置 › 概览与人设」、Ghost Bot 切换菜单或命令行 `the-harness agent unretire ID` 中一键重新启用，会自动移除 `retired.json`、清除停用时的暂停状态并在后台重新拉起运行。
- 将文件树、改动面板和终端 `/diff` 中的 Git 文件状态徽章统一对齐 VS Code 规范（`U` 未跟踪、`M` 已修改、`A` 已新增、`D` 已删除、`R` 已重命名、`C` 已复制、`T` 类型变更、`I` 已忽略、`!` 冲突），并补齐语义配色与悬浮提示。
- Windows 上的后台子进程现在统一通过共享辅助函数传入 `CREATE_NO_WINDOW`，桌面端运行期间不再频繁弹出黑框命令行窗口。

## 0.88.0

- 由后端统一计算并下发 ACP 身份（`acp:*`）的 `budget_available` 能力标识，并在桌面端 GUI、终端 TUI 与 CLI 保持一致：在 Ghost Bot 切换器、状态栏、日历侧栏、新建/引导弹窗及删除确认等非必要位置隐藏费用与额度信息，在「设置 › 用量」「设置 › 额度与自主」以及 `/usage`、`harness usage` 等专属视图中显示「不可用」，避免误导性的 `$0.00` 与无效美元额度输入。
- 将「当前上下文窗口实际占用（`context_tokens`，取自 ACP `usage_update.used`）」与「多步轮次累计计费 token（`input_tokens`）」在 ACP 运行器、Agent 状态、桌面端 GUI、概览与 TUI 中彻底分离。 - 在 `AcpConversationRun` 与 `AcpModel` 中完整接收、持久化并实时推送 ACP `usage_update.used` / `size`（覆盖 `session/load` 回放、轮内更新及压缩重置），并标记多步 `model_reply`，避免整轮累计消耗被误当成窗口占用（如 1393 万 / 105 万、1327.7%）。 - 外部 ACP 对话的上下文弹窗仅展示真实的已用空间与可用空间及可展开的 Harness 注入项（不再套用原生循环的硬编码系统提示词/工具估算），同时对磁盘上已写入超窗旧值的历史会话自动自愈降级。
- ACP 协议全面打通参数化模型协商（`_meta.parameterizedModelPicker`）与通用模型配置项（`configOptions`），聊天底部统一模型菜单支持按模型能力动态选择思考强度、上下文窗口（如 256K / 500K）、Fast 开关等全部参数，并自动兼容迁移旧版 Cursor 括号模型配置。
- 将本地与空间对话中的 ACP 模型后端（`acp:antigravity`、`acp:claude-acp`、`acp:codex-acp`）切换为原生薄客户端会话模式：保留原厂内置工具与系统提示词，并通过动态本地 stdio MCP 桥接暴露宿主工具。
- 将 ACP 会话句柄改为与每个对话的 `conversation.json` 一对一绑定（移除全局固定数量淘汰池），并在常驻对话休眠或关闭时仅通过标准 `session/close` 释放当前对话自身会话、不再误杀共享的 ACP 进程，保证任意多后台任务或重启后仍能通过 `session/resume` 精准恢复原会话。
- 清理薄客户端 ACP 后端下残留的 `AcpModel` 旁路调用：首次连接校验改走零 Token 消耗的 ACP 协议握手、`/compact` 优先透传原厂原生命令并在当前 ACP 会话内完成、自动同步 ACP `session_info_update` 标题，且在未单独配置 HTTP/本地 `learning.review_model` 时不再后台拉起 `AcpModel` 批处理。
- ACP 模型后端在模型误触发原生工具调用时，会立即取消并在新会话中附带明确纠错提示重试，不再直接失败或无反馈盲重试；同时在会话模式选择中优先使用只读的 `ask` 模式而非 `default`。
- agent 身份现在一直在工作。session host 让每个身份的生活一直运行（有身份活着时不再退出）：每个身份一棵反射树 随时判断，只有值得想的事（被点名、动作失败、它留下的意图或日历上的事到时间）才叫醒模型，它在每日预算和权限里 决定要不要做事。每个接上的地方（QQ 群、项目文件夹、浏览器）都是主对话旁边的一个对话；所有前端共用一个队列。 安全层的固定规则在你用桌面时拒绝它的输入，发送、发布、付款、删除前等你批准（推送算发送；在私聊里回 “A7 同意”即可），并限制别人能让它做的事。日历上看得见它什么时候做了什么，每天早上有一份摘要。它默认学习： 每个回合后的回看和 0:30 的 dreaming 把做过的事变成带自测的技能，兼容 `SKILL.md`。新设置：`agent.reserve`、 `agent.proactive`、`agent.stale_hours`、`spaces.<地方>.proactive`、`approvals.timeout_minutes`， `learning.mode` 增加 `review_first` 和 `off`。
- agent 的每个入口在终端、命令行和 Python 里都和 app 一样。终端里的 `harness` 打开当前身份在 session host 上的主对话，和 app 显示同一个生活；其他对话里发生的事以"—"开头的行提示，`/sessions` 在它的对话之间切换。新增：`/calendar` 和 `harness calendar list | add | move | remove | pause`（做了什么、谁发起、结果、被拒绝、何时睡觉；暂停它主动做的事），`/channels` 和 `harness channels list | add | remove | pair`（先选身份和策略，再登录、选群、用一次性口令绑定主人、处理配对请求），`/library` 和 `harness library skills | tree [PATH] | memory | undo`（技能的证据、使用次数和来源；反射树像文件夹一样一层层浏览；记忆的范围和来源）。`/usage` 按对话和任务列出今天的花费，状态栏显示今天的花费。`harness host` 显示 session host 的运行情况和它承载的身份，`harness host stop` 停止它。`harness.sdk.Agent` 有一一对应的调用：`chats()`、`memory()`、`reactions(path)`、`learned()`、`calendar()`、`channels()`、`usage()` 以及相应的修改，都经过 session host。
- agent 身份：每个身份有不可改的 id 和任意语言的显示名，一个包含 `SOUL.md`、`IDENTITY.md`、`USER.md` 和记忆的文件夹，以及一对密钥。用 `harness agent new/use/list/about/rename/delete/say/memory` 管理，`harness --identity ID` 让终端对话以某个身份运行，Python 里用 `harness.sdk.Agent`。多个身份且未选定时，终端会询问、脚本会报错。一个身份同一时间只在一个 host 里活着。旧身份第一次打开时迁移，原文件全部保留，旧版本仍能打开。`harness agent "一句话"` 改为 `harness agent say "一句话"`，旧写法在一个版本内仍可用。
- The Harness 通过 Agent Space Protocol 和所有环境打交道：每个动作恰好得到一个有类型的结果（完成、拒绝、 失败、取消或不确定），重发的动作不会做两次，环境推来的东西先进记录和反射，再叫醒模型。现有的 worker 经转换层照常工作；workspace、computer 和 browser 声明了各自的 space。`--space ADDRESS` 进入任何说这个 协议的 space，agent 按它的词汇行动。新的 `qq` 包把一个 QQ 账号变成 space（OneBot 11），带群白名单、 主人绑定和配对码。核心现在依赖这个协议的 Python SDK，它只需要标准库。
- 每个 agent 身份有每日模型调用额度（默认 2 美元，0:00 重置，设置 `agent.daily_budget`）和没有价格的调用的每日次数上限（500 次，设置 `agent.daily_calls`），它的每次调用之前都会检查，包括对话里的和它启动的任务里的。OpenRouter 报告的费用按实计；其他 provider 按模型条目上的 `prices` 估算；本地模型不花钱，计入调用次数上限。到达额度时，已经发出的调用会做完，到 0:00 之前不再调用模型，正在运行的程序继续。`harness usage`、`/usage` 和 `harness` 的状态行显示身份今天花了多少；`harness usage --raise-today DOLLARS` 只提高今天的额度。
- agent 身份可以带走了。`harness agent share ID --to PLACE` 像 `harness share` 发送学习库那样，把它的人设、头像、技能和反应作为包发出去（新建的 GitHub 仓库是私有的），发送前打印所有将公开的文字；本机位置换成名字，反应里提到的群换成占位符，私钥、渠道凭据和模型 key 永远不带；`--card` 导出 Character Card V3。`harness agent adopt` 用分享的身份或角色卡新建一个有新密钥的身份：领养的技能在自己的测试在本机通过之前一直是提议，领养的反应一开始是停用的。`harness agent backup` 和 `restore` 用口令加密的文件搬运整个身份，包括密钥、记忆和渠道凭据；`harness agent retire` 在旧电脑上停下它，之后在那里打开会提示它已搬走。`harness agent import openclaw|hermes` 带来人设、记忆和技能，不带渠道 token。身份出现之前终端对话和 app 的对话作为早期对话列在 `default` 下。新文档：常驻的 agent，带走身份。
- - 原生识别内置 ACP CLI（如 `Google · Antigravity CLI` 的 `agy acp`），`external-agents` 直接解析 `acp:antigravity`，不再依赖公开 ACP Registry 或错配的 `acp:custom/` 别名。 - 自动扫描用户级安装目录（Windows `%LOCALAPPDATA%\agy\bin`、macOS/Linux `~/.local/bin` 等），即使在应用运行期间新装 `agy` 无需重启也能立刻检测到，并在未安装时直接给出对应平台的一键安装命令。 - 在 Windows 上新建或重启内置终端时自动合并注册表最新 `PATH`，刚装好的命令行工具（如 `agy`）点一下终端重启即可直接运行，无需重启桌面端。
- 在保留四层异步并发能力的前提下，将 API Ghost Bot 与工作区运行时行为对齐 ACP：无具身模式（`embodiment="none"`）默认启用 30 秒轮次宽限窗口，新增显式 `python(background=true)` 支持立即非阻塞的边想边做，将具身 `after("e1")` 流水线与 `reply_pace` 节奏引导限定于 `realtime_control` 运行，在共享提示词中强化面向用户的静默边界，并将后台学习复盘中的贪婪正则 JSON 提取替换为 `JSONDecoder.raw_decode()`。
- API 对话现默认使用原生 OpenAI/OpenRouter `tools=[...]` 工具调用（支持通过 `tool_calling = "auto" | "native" | "text"` 配置）：宿主 `life__*` 工具零冷启动直连执行，完整保留 `python`/`wait`/`answer_program` 非阻塞“边做边想”并发语义，统一 API 与 ACP 的唤醒/工具提示词单一事实源，并加固零宽字符与半角竖线 DSML 兜底拦截。
- - 升级桌面端对话排版（`--chat-max-width: 760px` 居中阅读列与简洁助手排版）。 - 新增只读附件接口与图片缩略图 / `<dialog>` 大图灯箱预览。 - 新增首轮对话自动生成标题（`title_source` 保护手动改名 + SSE 实时同步）。 - 离线打包 Marked + DOMPurify + KaTeX，支持 Pandoc 风格数学公式渲染。 - 右侧工具收敛为可折叠 ~280px Overview 面板（聚合真实后端状态，无数据区块自动隐藏）。
- 在 `atomic_write` 执行 `os.replace` 前先 `flush` 并 `os.fsync`，避免突然断电或重启导致 NTFS 留下全零损坏的 JSON 文件；为损坏的 `meta.json` 和 `origin.json` 增加优雅降级恢复，避免单个异常文件拖垮整个对话列表或技能列表；并将对话时间线放进 `.pg-composer-dock` 对齐容器内，修复悬浮概览卡片显示时时间线向右偏移错位的问题。
- 聊天渠道完全由已安装的扩展包声明：类型、要填的字段、怎么登录、群、怎么绑定主人，以及 agent 使用的动词和事件（包的 `spaces/<类型>.toml` 里的 `[channel]` 表，见“写一个聊天渠道”）。agent、app 和终端聊天自己不再认识任何一种渠道。一个渠道包都没装时，类型列表为空，并说明渠道从哪里来。`harness channels kinds` 列出类型；`harness channels add 类型` 用 `--字段 值` 给出这个类型自己的字段（原来的 `--groups mention|all` 和某一种渠道专用的参数没有了：群的模式在进群时用 `--mode` 给）；新增 `harness channels set`、`groups`、`owner-code`。API 里 `POST /api/agent/channels` 的 `add` 接收 `values`，账号带 `values` 和 `state`（`starting`、`waiting_login`、`logged_in`）。陌生人的配对请求现在也出现在主对话里。
- agent 的程序运行的命令如果会打开凭据文件（如 `cat .env`）或删除它文件夹以外的东西（如 `rm -rf ~/x`），现在会先等你确认，与程序自己打开或删除时一致，不受 approvals.programs 对其他命令的设置影响。
- 命令行改成了大家在别的 agent 里用惯的写法。`harness "第一句话"` 带着这句话进对话；`harness -p "问题"` 答完就退，管道送进来的内容一起交给它（`--output-format text|json|stream-json`）；`-c` 接着最近的对话，`-r [对话]` 按 id 或标题接着某个对话；`-v` 打印版本。命令打错时得到“Did you mean harness update?”和退出码 2，不会启动任何东西。`harness --help` 只有一屏，日常命令在前，扩展包加的每条命令各有一行说明（包里的 `commands.toml`）。新增：`harness status`（版本、模型、身份、后台服务、接入的东西）、`harness config show|get|set|unset|edit|path`（设置按 `段.键` 读写；`--identity ID` 读写身份自己的值；提供商的 key 用它的变量名）、`harness logs [名字] [-n N] [-f]`、`harness host status|start|stop|restart` 和 `harness host --help`、`harness completion bash|zsh|fish`，以及用 `harness sessions` 管身份的对话（列出、改名、归档、删除）。`harness doctor` 逐项列出 Python、模型及其 key 或登录状态、后台服务能否启动、被跳过的扩展包、终端里的 `harness` 是哪一个，每项带修法；只有 deploy 真的放置了服务时才显示 deploy 和 GPU。有变化的地方：`harness config 实验名` 仍然是 eval 包的，但 `harness config` 后面跟 `show`、`get`、`set`、`unset`、`edit`、`path`（或什么都不跟）是设置；单独的 `harness status` 是新的状态，带服务名或 `--deploy` 时是 local-models 包的；装了 agent 包时 `harness -c`/`-r` 打开的是身份的对话。另外为 app 的页面增加：单个对话自己的模型和推理强度、随消息发送的附件（`/api/agent/attach`、`say` 的 `files`）、通过 API 读日志（`/api/app/log`）、失败回合的记录带修法和代码、回复的记录带模型的思考内容。
- agent 接入的每一样东西都用同一种方式管理：列出、添加、删除、测试。MCP 服务：`harness mcp list | add | get | remove | enable | disable | test`（`harness mcp add 名字 地址`，或 `harness mcp add 名字 -- 命令 参数`；`test` 连接一次并列出工具）、`/api/app/mcp`、`harness.sdk.connectors`。把 The Harness 当成 MCP 服务是 `harness mcp serve`；单独的 `harness mcp` 仍然是它。外部 agent：`harness agents list [--registry] | add | get | remove | test`（`test` 让它回答一个词）、`/api/app/acp`；`harness agents ls` 现在打印表格（`--json` 输出 JSON）。新增技能来源：`harness skills sources | add 来源 | test | update | remove` 从文件夹、`SKILL.md`、仓库或压缩包把技能装进一个身份，每个都记为“提议”（`/api/agent/skill_sources`、`Agent.skill_source_add`）。`harness channels test 账号` 说明一个渠道账号现在能不能用。描述写成 YAML 块（`description: >`）的 `SKILL.md` 现在能完整读出。
- agent 正在写的回复可以边写边读；正在进行的回合可以停下（模型调用被取消、任务被取消，已经做完的保留）；排在后面的消息可以改、删、清空、立即发送或按住。对话可以改名、置顶、归档、删除和搜索。API（`/api/agent/chat`、`queue`、`stop`、`chats`）、Python（`Agent.chat`、`queue`、`stop`、`send_now`、`rename_chat` 等）和命令行（`harness agent say`、`queue`、`stop`、`chats`）都能做。`harness agent say` 和 `Agent.say` 现在进入这个身份在后台服务里的同一个队列；带 `--session`、`--model`、`--workspace` 或 `--folder` 时保持原来的形式。
- agent 的程序打开 Harness 自己存放密钥的 config.toml，或 Codex、GitHub CLI、Docker、npm 的登录文件之前，现在都会先等你确认，和 `.env`、`.ssh` 一样。
- 对照 Cursor Remote-SSH 从底向上重构端到端 SSH 能力：新增纯标准库持久 SSH JSON-RPC 桥（`harness.core.ssh`），支持递归解析 `~/.ssh/config` 的 `Include`、自动继承远端登录 shell 环境与全平台 shell 兼容；在 `packages/workspace` 中实现一等公民的 `ssh` 工作区（彻底解决 SSH 任务报错 `unsupported binding for none: ['folder']` 并支持读取远端 `AGENTS.md`/`CLAUDE.md`）；补齐 SSH 下的文件树、`@` 搜索、Git 审查/改动/撤销、概览分支与 PR 以及兼容 `fish`/`csh` 的远程交互终端；并将前端升级为“先连主机探测（含终端认证回退）→ 再浏览/直达任意远端目录（含 `/pfs/...` 与软链目录）”的二段式交互。
- Windows（.exe、.msi）、macOS（.dmg）和 Linux（AppImage、.deb）的桌面安装包自带 Python 运行时，没有 Python 也能装好 The Harness。应用窗口关掉后留在托盘（打开、暂停、开机时启动、退出），只为等待批准、花费到达额度、失败或结果未知的动作、渠道登录过期发系统通知，并从 GitHub Releases 自动更新。`harness host install`、`harness host uninstall`、`harness host status` 用系统自己的登录项（Windows 计划任务、macOS LaunchAgent、Linux systemd 用户服务）让 session host 登录时启动，安装包默认打开；新设置 `agent.autostart` 显示并开关同一个登录项。桌面应用可以在线更新：后台下载并验证签名，好了以后在身份旁、托盘和设置“关于”（含“检查更新”）里出现“重启以更新到 x.y.z”（可收起到身份菜单）；不点就不安装不重启，agent 正在做事时会等它告一段落或问要不要中断，重启后回到原来的对话。新设置 `app.update`（default、start、manual、none）决定何时检查。pip 安装用新命令 `harness update` 更新，终端聊天在 PyPI 有新版时出一行提示。
- 桌面应用启动不了时，窗口里直接说明原因、怎么办和日志位置，并带“重试”和“打开日志”，不再一直停在“正在启动”；后台服务在后台停掉时会发一条系统通知。托盘菜单和外壳发出的通知跟随应用的语言。桌面应用现在自带给终端用的 `harness` 命令，用应用自己的 Python 运行，并且已经带上终端聊天需要的库：Windows 安装包把它加进 PATH、卸载时移除，macOS 在菜单栏菜单里提供“在 PATH 中安装 harness 命令”；PATH 里如果已经有另一个排在前面的 `harness`，安装包的最后一页会指出它在哪里、怎么卸载。
- 新增开发版渠道：The Harness Dev，一个和 The Harness 并存的独立桌面应用，就像 VS Code Insiders 之于 VS Code。它有自己的图标（光标是琥珀色）、终端命令（`harness-dev`）、数据目录（`~/.harness-dev`）、安装目录（`~/.cache/harness-dev`）、登录项和端口，两者可以同时安装、同时运行，互不影响。main 分支每次变更都会构建它，发布在 tag 为 `dev` 的 prerelease 里，它从那里自动更新，和正式版一样提示“重启以更新”。`harness --version` 会显示构建号和渠道（`harness-dev 0.87.0-dev.412 (dev channel)`）。正式版的 `latest.json` 现在也包含 macOS 的更新包，macOS 上的 app 重新能自动更新。
- 出错时，每个前端都直接说明原因、怎么修、日志在哪，不再只给一个日志路径：后台服务起不来时会指出异常和出问题的扩展包；与当前版本不匹配、或后台服务启动失败的扩展包会被单独跳过并在 `harness list` 里标出，后台照常运行。数据目录如果被更新的版本用过，会给出明确提示和处理办法。发布时，随核心一起发布的扩展包的 `harness` 范围从该核心版本起算。
- 新增统一斜杠命令架构（桌面端/Web 端与终端 TUI 共用单一后端内核），对齐 Claude Code、Antigravity、Codex、Cursor 与 ACP 标准：内置高频工作流命令（`/goal`、`/learn`、`/plan [任务]`、`/grill-me`、`/schedule`、`/review`、`/init`、`/boost`、`/teamwork`）、全量带参动作命令（`/compact [保留重点]`、`/rename <标题>`、`/rewind [N]`、`/effort [档位]`、`/diff`、`/context`、`/usage`、`/status`、`/memory`、`/rules`、`/skills`、`/mcp`、`/calendar`、`/export`、`/copy`、`/settings`、`/help`），自动发现 `SKILL.md` 及 `.harness/commands` / `.claude/commands` / `.cursor/commands` 自定义命令并支持 `$ARGUMENTS` 后端静默展开，同时透传外部 ACP Agent 广告的原生命令。
- 对齐 Codex、Claude Code 与 Antigravity 的单空间绑定原则：对话一旦开始即锁定工作空间（前后端双重禁止中途切换文件夹），并在输入框底部新增直观的 `本地 / Worktree` 及分支/已有 Worktree 选择器，支持基于指定分支新建隔离 Worktree、安全绑定已有 Worktree（绝不误删）以及在底部直接合并/丢弃托管 Worktree。
- 首次引导在终端和 app 里是同一套流程，并且不再必须有 API key：它列出这台电脑上能当模型用的东西（已登录的 Claude Code、Codex、Gemini CLI 或 Grok，用你自己的订阅，没装或没登录的也列出来并写明怎么装、怎么登录，ACP Registry 里其余的 agent 在“更多 agent”里；环境变量或凭据里已有的 key；本机模型；或者现在填一个 key），让你选的那个回答一个词，答得出来才保存。能用的 key 即使来自 shell 的环境变量也会写进凭据文件。`default` 身份从第一次启动起就存在。`harness setup` 重新走一遍首次引导，`harness model` 换模型，`harness model --list` 打印发现的来源。订阅下的 agent 调用计入身份的每日调用次数，不计入美元额度。桌面 app 自带连接 agent 的扩展包，选 agent 不再取决于公开仓库里有什么。终端首次运行原来的编号问答已移除。
- 恢复休眠的 ACP 会话（例如 Claude Code）时，若适配器在 `session/resume` 返回的是模型族别名而非 `session/new` 时的具体版本号 ID，不再报模型不存在错误。
- - 修复电脑重启或异常中断后会话永久卡死、无法停止且无法发消息的问题： - 宿主 `/api/stream` 检测到孤儿任务（已不在当前运行会话中且未写完 `summary.json`）时立即结束流，不再无限发送 keep-alive 挂死监听线程。 - `Session._observe()` 向 `Tasks.observe()` 传入取消信号 `stop`，点击停止按钮必定能立即打断任务等待。 - 在 `Life.start()` 与 `Session.turn()` 启动恢复阶段自动清理异常断电/重启残留的孤儿 `pending` 任务并补写 `cancelled` 终态，同时不再把已开始执行但被强行中断的消息重复发送一遍。
- 空闲对话中发送的用户消息现在会立即显示在“工作中 / 思考中”提示上方且无渐显延迟；同时 `Session.turn` 会在生成 git 检查点前先发出 `user` 事件，并完整保留回退与文件恢复能力。
- 通过统一的 `noninteractive_environment()`（默认注入 `GIT_TERMINAL_PROMPT=0`、`GCM_INTERACTIVE=never`、`GIT_PAGER=cat`、`PAGER=cat`、`GH_PAGER=cat`、`SSH_ASKPASS_REQUIRE=never`）防止外部 ACP 代理、工作区命令与项目后台检查因无头 Git / 凭据管理器 / 分页器交互提示而无限卡死；同时在桌面端（新增 `commentary_tool` 阶段）与终端 TUI 中将同轮中间说明文案之后发起的活跃工具调用以单转圈与实时计时清晰展示。
- - **支持小任务断点续跑与重启优雅收尾**：`TaskApp.resume()` 支持按 `conversations/<run>` 目录直接恢复后台子任务的 `conversation.json` 断点；`Life.close()` 与 `_recover_interrupted()` 保留可续跑的 `interrupted_task`（含已完成步骤摘要）且不再因关停服务产生 `[WinError 10061]` 假网络报错或重复结果卡片；输入「继续」或点击中断/失败卡片上的 **「继续」** 按钮会直接续跑中断的小任务，不再把最初整条大指令重发一遍。 - **完整查看与编辑 Memory 记忆条目**：修复 `MEMORY.md` 索引在 100 字符处把单词拦腰截断的问题，并在「自定义 › 规则」中直接列出 `memory/*.md` 全部完整记忆条目（支持查看、编辑、删除并自动同步索引）。 - **修复输入框 `/` 命令与 `@` 文件引用弹层不可见**：移除 `.pg-compose` 上误裁切 `.pg-ac` 弹层的 `overflow: hidden`，启动时预加载已学会技能，补全 `/continue`、`/new`、`/stop`、`/memory` 等常用命令，并让 `@` 支持引用当前对话的方案文档与未绑定项目提示。
- 修复工作区概览中拉取请求（PR）的状态颜色与图标方向（打开为绿色、草稿为灰色、已合并为紫色、已关闭为红色），并统一状态栏上下文预警色、Git 合并冲突角标、动作汇总状态、后台任务圆点及时间轴失败任务的语义配色。
- 统一桌面端界面报错提示、托盘菜单项、终端 TUI 提示以及核心与各扩展包中遗漏的用户可见命令行提示，全部使用主命令 `the-harness` 而非旧名 `harness`。
- 修复 Windows 桌面端（无控制台 GUI 宿主）下 Cursor 的 `cursor-agent.cmd` 经由 PowerShell 启动导致 ACP 握手超时卡死的问题，直接启动其自带的 `node.exe` + `index.js`（启动提速一倍且零卡死），并同步迁移已保存聊天对旧括号模型 ID 的引用。
- 修复准备工作区失败时任务永久卡在“进行中”的死锁（落盘终态 `summary.json`、`/api/stream` 在终态自动结束流、`Tasks.observe()` 收到 `ERROR`/`FINISHED` 立即退出），并让 SSH workspace worker 直接在宿主进程内复用共享的 `ssh.POOL` 持久桥，避免每个 worker 子进程二次建立 SSH 连接导致超时。
- - 修复工作区拦截 `[sending]` 对外命令时因缺少 `"executed"` / `"shield"` 字段触发 `tick.py` `KeyError: 'executed'` 崩溃的问题。 - 将 `workspace.toml` 的 `gh release*` 规则收窄为 `create / edit / delete / upload`，不再误拦只读的 `gh release list` / `gh release view`。 - 在用户显式开启「完整权限（`full`）」模式时，自动向后台任务传递 `granted: ["*"]`，放行 `gh pr create` 等命令。
- Ghost Bot 现已具备 Markdown 边界感知的协议解析、API 与 ACP 双跑道统一的静态系统前缀与时间线增量上下文分层、统一的实时 `Life` 状态单一数据源（`life.state()` 及沙箱 `facts`/`reflexes()` 同步）、统一的 `end_turn_silent` / `<done>` 静默结束、更完整的客观世界快照与习得技能归因，以及 Web / TUI / CLI 三端一致的审批文案与静默后台折叠。
- 正式将常驻身份体系升级为 **Ghost Bot**，在命令行（`the-harness ghost` ≡ `the-harness agent`）、斜杠命令（`/ghost` ≡ `/agent`）、Python SDK（`Ghost is Agent`）、HTTP/SSE API（`/api/ghost/*` ≡ `/api/agent/*`）与配置键（`ghost.*` ≡ `agent.*`）上实现 `ghost` 一等公民严格等价；同步落地第一性自主架构：统一 `scope="world"` / `scope="internal"` 观察流、21 节点零定时行为树（`FORMAT = 4`）与带感官冷却的 `unhandled_world` 回退叶、`SOUL.md` 一等决策先验、非对称 `life.place_policy`、修复 Skill 证明/入口/晋升链，以及带 0-LLM 历史回放精度门控的 `PolicyCompiler`。
- ### 统一全局模型选择器、身份切换器与弹窗一致性（GUI & TUI） - **全端统一可搜索模型选择器（`models.openModelPicker` / `models.modelTriggerHtml`）**：将“新建身份”“设置 › 模型与提供方”“设置 › 资料与人设”“设置 › 学习与记忆（反思模型）”全部统一为与对话输入栏一致的可搜索分组菜单，支持实时搜索、异步展开 ACP 提供方完整模型目录、“浏览更多模型…”（新建身份弹窗内自动保留已填表单草稿）以及“添加提供方…”。 - **清理重复提供方名称与冗余“默认模型”占位项**：修复 `Cursor · Cursor` 等重复标签，当提供方已有具体模型时自动隐藏未解析的 `default` 占位项。 - **统一身份切换器与浮层挂载点**：设置页身份切换器改用 `ui.js` 统一 `menu()`（移除手写 `.id-pop`），侧边栏身份菜单在身份 >4 个时启用搜索，输入栏与状态栏浮层统一挂载至 `overlayHost()`。 - **修复“新建身份”双栏表单错位并统一格式化函数**：修复 `.dlg label` 覆盖 `.dlg-grid2` 导致输入框错位的问题，统一 `i18n.js` 的 `usd()` 与 `formatDuration()`。 - **TUI 同步对齐（`src/harness/tui/settings.py`）**：TUI `_pick_model` 同步过滤冗余默认项并支持“浏览更多模型…”目录选择；身份删除确认清单 `_goes_with` 补齐中英文双语。
- 批准卡片现已在桌面端、终端对话、系统通知与渠道消息中统一使用人类可读的结构化文案，并将技术参数折叠在「详情」中；ACP 会话会自动放行宿主内部 `harness-host` 桥接调用（如 `end_turn_silent`）并统一经由安全层裁决外部工具权限，同时将连续的静默后台事件折叠为单行可展开摘要。
- 统一 Ghost Bot 切换列表（桌面端侧栏、设置页切换器及 TUI 身份选择器）中所有身份的副标题格式，为当前和非当前身份一致展示连接的环境数与今日花费；同时将 `agent.model` 的内部 SHA-256 条目 ID 解析为可读的模型名称（`model_name`），避免界面暴露原始哈希字符串。
- 项目工作区改为进程内轻量化运行且默认不再受 4 个并发上限限制，受限环境池满载时可正常回收空闲常驻对话，启动超时会及时清理等待线程，并过滤 HTTP 服务中无害的客户端断连异常日志。
- 智能体可通过 `write_artifact` 发布自包含的交互式 HTML 卡片，在桌面端对话流中以安全沙盒内联渲染，支持自动高度、亮暗主题实时同步、一键展开至右侧面板，并在 TUI 中优雅降级展示。
- 在 macOS 上，从 Finder 打开 The Harness 或登录时自动启动，也能找到用 Homebrew 安装的 ACP agent。
- 对齐成熟编码 Agent 产品的对话活动日志、按时间顺序穿插的思考块以及 ACP 工具参数展示（覆盖桌面端 GUI、终端 TUI 与执行轨迹面板）。 - 在 `sanitize_skill_args`、`summarize_skill_result` 与 `AcpConversationRun` 中统一规范 ACP/厂商工具输入（`CommandLine`、`TargetFile`、`AbsolutePath`、`locations`、`title`）与输出（`exitCode`、`stdout`/`stderr`），并在后续 `tool_call_update` 补充参数时通过 `span_update` 实时刷新运行中步骤，彻底消除空白的“运行 Run”/“Run Run”。 - 在 `AcpConversationRun` 与 `TaskRun` 中按真实时间顺序在工具调用前切分并归档思考段（`thought_segment` → `task_step(kind="thought")`），并在 `Session`、`Life`、GUI 与 TUI 中强制单一活跃阶段状态机，杜绝工具步骤与“思考中”双转圈及思考日志倒挂在底部的问题。
- 将右侧内置浏览器从裸 `<iframe>` 升级为 Tauri 2 原生子 WebView（`Window::add_child`），完整支持任意外网加载、地址栏双向同步与弹窗自动避让；并在桌面端与终端首次启动向导中新增“偏好设置”步骤（每日额度、自主运行、记录保留天数、开机自启）。
- 移除后台任务完成或需要处理时自动调用 `--focus` 强抢前台窗口置顶的逻辑，改为仅通过系统桌面通知与不抢焦点的任务栏/Dock 温和提醒（`request_user_attention`）提示用户。
- 每日预算、调用上限、预留额度、记录保留天数、自主运行与开机自启现默认不设限或关闭，全部交由用户按需决定；`the-harness` 成为默认主命令（同时兼容 `harness`）；并修复长对话中摘要卡片被纵向压扁的问题。
- 在 macOS 的终端聊天中，Option+左方向键跳到词首，Option+右方向键跳到词尾。
- 通过缓存本地及非阻塞 SSH Git 状态、概览读取时跳过完整上下文扫描、宿主启动时预热开机自启状态，以及在前端立即展示缓存或骨架概览并去除重复启动请求，消除 Overview 悬浮卡片的启动延迟。
- 按 ACP 提供方复用单个长驻探测会话（串行互斥 + 闲置自动回收）并实现目录模型瞬切与后台无感补齐参数，彻底消除切模型时反复冷启动多个 `node.exe` 进程造成的 5~10 秒卡顿，将切换耗时降至毫秒级。
- app 和终端聊天只显示名称和状态，去掉了名称下面那些描述和解释的句子：设置页和对话框不再有开头的说明，表单下面不再有备注，空列表和菜单项下面不再有解释，模型来源只显示它的状态（已登录、未登录、可安装、未安装）。有代价或不可撤销的操作的后果、报错和修法、输入框接受什么，仍然会说。
- 桌面应用现已升级为完整工作区体验：首次启动引导新增「身份」配置步骤（自定义助手名称、身份 ID 自动替换全新占位 `default` 及可选人设与用户简介），左下角身份菜单支持一键编辑身份与人设；左侧栏提供同级「主对话」、一级「项目」、Google Calendar 五视图「日历（日/周/月/年/日程）」与一级「自定义」（技能、规则、双栏目录式行为树、MCP 与连接器、扩展包）；打开文件夹接入系统现代原生目录选择器（Windows IFileOpenDialog）；右侧工作区并排支持交互式本地 PTY 终端（xterm.js）、可展开项目文件树与代码高亮预览、逐文件 Git Diff / 撤销与 Worktree 合并/丢弃以及内置浏览器预览；对话区支持代码高亮、可点击文件路径、`@` 文件引用与 `/` 命令补全、实时 SSE 流式推送、端到端贯通的四级权限模式（计划 / 询问 / 自动 / 完整权限）、会话级审批记忆以及消息检查点回退（回退到此处 / 重新生成）。
- 从第一性原理重构桌面端、后端与终端 TUI 工作台架构： - **桌面端根壳与设计系统**：用独立 32px 顶栏 `.pg-titlebar`（品牌、File/View/Window 菜单、拖拽区及各平台原生窗口按钮）替换固定悬浮 `.pg-win`，消除 Chat、Overview、Calendar、Customizations 与 Settings 的顶栏遮挡，并统一圆角与单调 Z-index 体系。 - **工作台空间模型**：新增 40px 全宽对话面包屑头，将 Overview 重构为嵌入式圆角卡片（最多展示 20 个 PR、可折叠 Tasks/Goals/Artifacts），在输入框上方新增 Diff 摘要条，将终端移至底部可调全宽抽屉（`Ctrl+\``），并将 Review/Files/Artifact/Browser 收归右侧可调分栏工作区。 - **桌面端交互面**：侧边栏单行 30px 列表与前进/后退导航（`Alt+Left/Right`）、置顶项目对话保留在项目内、用户气泡中可点击 `@scope:ref` 标签、24px 单行输入底栏、响应式日历视图，以及 6 标签页 Customizations（含独立 Memory 增删改查、不丢搜索焦点）。 - **后端与 SSH 一致性**：统一本地与 SSH 工作区的 `overview()` 和 `place_search()`，PR 上限提至 20，补齐 diff 增删行数，并以 SSE 优先防轮询状态抖动。 - **终端 TUI 对齐**：`Shift+Tab` 与 `/mode` 对齐 4 级执行模式，审批升级为 3 选项并透传 `scope="session"`，新增结构化 `@` 补全与 `/artifacts`、`/rewind`、`/diff`，渲染 `artifact` 和 `task_step` 事件，接入真实附件上传并实时同步自动生成的对话标题到状态栏。
- 基于第一性原理移除多处拍脑袋硬上限：交互式会话中的 `limits.max_steps`、`limits.max_minutes`、`approvals.timeout_minutes`、`computer.workspaces` 与 `computer.chromes` 默认改为 `0`（不限 / 按需扩展）；不再于空闲 30 分钟后静默杀掉活跃内置终端或硬限制 12 个终端；解除 Git 分支、Worktree、时间线泳道、模型目录与目录树的静默截断，并将内联图片与附件大小上限统一为 `chats.ATTACHMENT_BYTES`。
- 基于后端单一设置目录（`harness.settings.CATALOG_PAGES`）全面重做桌面端与终端（`/settings`、`/usage`、`/agent`）的设置体系：分离「本机全局」与「身份专属」双区导航，新增设置实时搜索与可搜索身份切换器（按当前 → 最近活跃 → 名称排序）；重做用量页为顶部 KPI 与今日额度条 + Tab 分组明细（支持筛选、排序、隐藏已删、Top-10 分页与点击跳转），并修复 `thoughts.py` / `learning.py` 漏记 `seconds` 导致的 `0.0 秒` 问题；统一模型自动保存语义并区分参数化模型变体；升级桌面端与 TUI 的新建身份流程，支持创建时原子配置默认模型、每日额度、无计费调用上限、自主运行模式及可勾选克隆项；全面对齐 TUI 的中英双语、模型选择器、规则编辑器与用量视图。
- 每个设置都有中英文的标题、说明和每个选项的名字，包括 computer 包的（`computer.*`、`physical.rules`、`privacy.rules`）和 `workspace.workers`。设置的描述里说明它要不要显示给人（`shown`：已经不起作用的两个 `model.think_*` 和只保存旧版本数据的 `personal.*` 为 false），以及它是不是少数人才需要的调节（`advanced`）；扩展包在 `settings.toml` 里写 `shown = false` 和 `advanced = true`。`harness config show` 不列出不显示的项（`--all` 才列）。
- 将左上角单点跳转铃铛升级为对标 Codex / T3 的侧栏优先事项收件箱（`Ctrl+Shift+I`），在后端 `Chats.listing()` 统一派生 `waiting="approval"`、`approval_count`、`preview`、`needs_plan_approval` 与 `last_error` 并同步至桌面端 / TUI / CLI，在输入框上方新增待批准快捷跳转条，标明自主运行审批来源并移除聊天流中重复的 `approval.waiting` 提醒噪音。
- 模型的来源、模型本身和思考强度在各处都是分开的三样东西。选一个来源（Claude Code、Codex、某个提供商的 key）时，保存的是它的某个模型，用模型自己的名字，agent 来源保存的是它自己当前设的那个，不再把来源当成模型显示；来源提供的其它模型都只差一步（app 里的 **某来源的其它模型…**，终端聊天里的 `/model`，首次引导在选了 agent 之后会问用它的哪个模型）。思考强度的选项是当前模型有的档位，app 的输入框旁、设置 › 模型 和 `/effort` 都是这样。你自己开的对话可以开在一个项目上，就像 Claude Code 或 Codex 的一次会话：输入框旁新的“在哪里做”菜单列出你的项目、**打开文件夹…**，git 项目还可以选隔离副本（对话自己分支上的 git worktree）；对话的事就在那里做，对话列表按项目分组（终端聊天里的 `/project`、`harness agent chats new 标题 --in 文件夹 [--worktree]`、`harness agent chats place`、`Agent.new_chat(folder=...)`）。Gemini CLI、Grok 和 ACP Registry 里的其它 agent 不用先装它们的命令行：选中后自动装好适配器，没登录的用它自己提供的方式登录（app 里是报错下面的按钮，终端里是一个问题，命令行是 `harness agents login 名字`）。用 API 的模型，思考强度有提供商的 API 能区分的那几档，直连提供商时也一样。设置页的“返回”在它左栏的最下面，就是“设置”入口所在的位置。app 窗口各部分之间的边可以拖动（对话列表、工具面板、设置页的列表、日历的左栏）：窗口会记住宽度，双击边恢复原样。
- 已连接的空间会跟随连接状态：空间无法访问时显示为离线，空间重启或恢复后重新进入，它所启动的空间进程退出后会重新启动； 之后智能体仍能收到期间空间里发生的事。在空间中的动作返回空间给出的完整结果，包括原因的文字和细节； 迟迟没有结果的动作返回带有动作 ID 的 `unknown`，而不再是没有内容的超时错误。
- 将工具执行块主标题从电报体缩写（如 `6 读 · 6 运行`）改为标准的 `工作中` / `已工作 …` + 步数展示并移除行尾重复的进行中标签；同步规范全站 Web UI、快捷键与配置项中的口语化、拟人化及分裂文案，并补充回归测试防止回退。
- 新增基于纯标准库 `ctypes` 的 Windows 10/11 原生 ConPTY（`CreatePseudoConsole`）交互终端与完整复制粘贴快捷键（`Ctrl+V` / `Ctrl+Shift+V` / `Shift+Insert`、选中即 `Ctrl+C` 复制、右键复制/粘贴）；将 Google 默认 CLI 模型来源从旧版 Gemini CLI 切换为 `Google · Antigravity CLI`（`agy`）；浏览器面板补齐标准「后退 / 前进 / 刷新」历史导航并移除空白页多余的 `localhost` 预设项；将输入框控件拆分为清爽双层结构（模型/思考强度与权限/项目分离），彻底杜绝右侧栏展开时挤压或遮挡发送按钮；项目体系新增一级 **SSH 远程项目**（自动读取 `~/.ssh/config` 主机列表、远程 SSH 交互终端与远程文件浏览）。
- 终端聊天的用法和 Claude Code 一样。Shift+Enter、Ctrl+J、Alt+Enter 和 `\` 加 Enter 换行，粘贴不会触发发送；支持 readline 的编辑键；上下键先在草稿里移动再翻历史，历史按目录保存；Ctrl+R 搜索，Ctrl+S 暂存，Ctrl+G 打开编辑器。它做事时回复随写随出，这时发的消息会排队（上键取回），Esc 停下当前回合并保留已做的事，Ctrl+O 是详细记录，Shift+Tab 切换批准档位。命令使用 Claude Code 的名字和别名（`/clear`、`/resume`、`/config`、`/status`、`/copy`、`/export`、`/keybindings`、`/terminal-setup` 等），打错的命令回答 `Unknown command`，技能可以当命令调用。按键可以在 `keybindings.json` 里改绑（`/keybindings`），`terminal.editor_mode = vim` 提供 Vim 键位。有变化的地方：`/continue` 现在是恢复一个对话（停下之后发消息即可继续），`/host` 并入 `/status`，`/models` 并入 `/model`，`/reject` 也可以写成 `/deny`，历史文件改为 `history.jsonl`（旧的 `tui-history` 会被读入一次）。
- 终端聊天里，`/config` 把每项设置放在 app 里它所在的那一页，不再列出不该给人看的设置，高级项排在最后；`/calendar` 用 `/` 搜索，并把放在过去的条目标为错过；从 `/model` 添加模型时先试一次、不保存任何东西，你确认之后才保存。
- 终端聊天的全屏视图做的事和 app 的页面一样，用的是同一份数据。`/calendar` 显示一天、一周或一个月，可以新建、编辑、删除和撤销（`d` `w` `m`、`t`、`n` `p`、`c`、`e`、`x`、`z`）。`/usage` 显示今天、7 天、30 天，按天、按对话、按事、按模型。`/channels`、`/mcp`、`/acp` 和 `/skills sources` 是同一张连接器列表，每一类都用同样的方式添加、测试、删除；渠道按它的包声明的内容来画。`/config` 按名字和页面列出设置并支持搜索，`/agent` 管理身份，`/library` 增加了技能的改动对比、批准、恢复和删除，`/compact` 腾出上下文，`/agents` 可以打开或停掉一个子 agent，`/rename` 不带名字时按对话的开头起名。`harness "一句话"` 把它作为第一条消息发出。有变化的地方：在身份的对话里 `/usage` 打开的是视图；与其它 agent 的会话相关的命令（`/steer`、`/terminal`、`/answer`、`/merge`、`/handoff`）只在那种会话里出现。
- 可以只试一个模型而不保存任何东西（`POST /api/app/model/test`：一次真实调用，不写模型条目、不改默认、不存 key）。备份可以用页面送来的文件恢复（`POST /api/agent/take` 的 `restore`），拒绝的情况和 `harness agent restore` 相同：口令不对、文件不是备份、这里已有同 id 的身份而没有选择替换。后台拒绝一个请求时，用平常的话说明原因，知道怎么办时一并说明；Python 异常的类名不再出现在给人看的文字里（它在回答的 `code` 里）。把今天的额度提高到不高于现有额度的数时，会说明该给多少。
- 模型思考过程现已在桌面端和终端对话中默认收起为带耗时的单行状态（通过全局设置 `general.thinking` 切换 `collapsed` / `expanded` / `hidden`），终端按 `Ctrl+O` 可随时在 Transcript 中查看完整思考与实时推理过程。
- 采用三层自主权限默认策略：已接入的项目目录（`folder`/`ssh`）默认 `do`，未接入的非敏感目录在自主轮次中默认只读（`learn`），敏感空间（`space`/`desktop`/`browser`）及凭证路径（`~/.ssh`、`~/.aws`、`.env` 等）默认 `off`/拒绝访问。
- 工具执行步骤现已在 workspace worker、运行时 trace、常驻 agent、Web 端与终端 TUI 中全链路记录并展示结构化详情，包括脱敏后的调用参数、文件读取行号范围（Web 端支持点击跳转到对应行）、文件写入的有界 unified diff、命令输出、实时运行步骤状态以及执行耗时。
- 终端聊天（`the-harness`）现已与桌面端的执行与会话模型对齐：支持 SSE 实时流（不可用时回退轮询）、四档执行模式（`/mode`、`/plan`、`/ask`、`/auto`、`/full`、`Shift+Tab`）、统一斜杠命令（`/init`、`/learn`、`/rules`、`/customizations`、`/rewind`、`/export`、支持 Approve & Proceed 的 `/artifacts`）、单对话 `/model` 与外部 agent 模型选项、git worktree 与 Remote-SSH 的 `/project` / `/merge` / `/diff` 流程、`@file:` / `@skill:` / `@rule:` / `@memory:` / `@chat:` / `@artifact:` 引用、精简去重的实时任务进度、切会话后台回调防串台保护、历史中断记录清晰展示，以及统一的 `the-harness` 命令名与界面文案。
- 模型配置统一采用自绘主题下拉菜单与实时关键词搜索的模型选择框，覆盖首次引导、设置页、聊天栏搜索与 TUI 配置；API 模式支持基于当前输入的 Key/接口地址自动拉取并搜索可选模型列表，连接成功后同样支持直接切换模型与思考强度。
- 将常驻 Agent 统一到每个对话一套单大脑 `TaskRun` 生命周期：支持按需懒启动 Kernel、宿主安全边界内 `life.*` 工具、自主唤醒静默 `<done>` 结束、空闲休眠恢复，以及 App/TUI/CLI/SDK 全端一致的回合中实时插话（`/api/agent/steer` 与终端 `/steer`）。
- ### 统一“无上限 = None”预算契约并消除模型思考死锁 - **全链路统一以 `None` 表示无上限**：`TaskRun.seconds_left()` 在不限时改为返回 `None`（与 `delegation.left()` 中的 `calls`、`cost` 三维一致），彻底移除 `float("inf")` 哨兵，修复 `limits.max_minutes = 0` 下写入 trace 抛出 `ValueError: Out of range float values are not JSON compliant: inf` 导致 `decision-tick` 线程崩溃、对话永久卡在“思考中”的回归问题。 - **共享可选超时原语（`harness.core.wait`）**：新增 `cap_timeout()` 与 `time_expired()`，由 `TaskRun`、`Thought`、`delegation`、`active` 学习进度与 `fixtures.Budget` 统一消费。 - **`ThoughtQueue._tick()` 异常必唤醒契约**：调度线程发生未预期异常时立即回填错误并唤醒所有等待中的 `thought`，防止界面静默死等。
- 用量可以看一段时间：`harness usage --range week|month`（或 `--from`/`--to`）、`Agent.usage("week")` 和 `GET /api/agent/usage?range=` 给出总花费，有价格的、走你自己订阅的、没有价格的调用次数，这段时间里的每一天，以及按对话、按任务的拆分。日历条目可以改（`harness calendar update ID --title/--at/--until/--kind`、`Agent.calendar_update`），删掉的可以放回（`harness calendar restore`）。一个设置在哪里都只有一个名字 `段.键`；身份自己的值按这个名字读写（`Agent.settings()`、`Agent.set("agent.daily_budget", 3)`、`POST /api/agent/settings {key, value}`），写身份的值不会再落到全局设置上。每个设置都带中英文的标题、说明和每个选项的名字。新增按身份的 `agent.model`（它的模型）和 `agent.keep_days`（对话原始记录保留天数，默认 90）。单个对话可以用自己的模型（`Agent.chat_model`）。换模型从下一回合起生效，不用重启后台服务。反射树的节点可以用路径指定。
- App 对话中的 `search()` 现已开箱即用（默认使用 Exa 公开 MCP 端点或已配置的 `TAVILY_API_KEY` / `BRAVE_API_KEY` / `EXA_API_KEY`，可在 `search.provider` 设置中切换或关闭），并实现能力门控：未开启或不可用的工具（`search`、`environments`、`agents` 及当前对话无权限/未激活的 `life.*` 工具）不再暴露给模型或提示词。
- 修复 Windows 下并发对话或后台任务同时读写模型配置与状态文件时偶发的 `PermissionError` 报错。
- 工作区与远程 SSH 任务不再默认强制执行面向实时环境的反射树、`situations()`、`expect()` 或 2 秒异步拆轮，将只读工作区操作标记为读取，避免对简单探查做目标膨胀，并在释放单次任务进程和隔离产物的前提下跨任务复用 SSH 持久桥。
- `read_file` 默认读取窗口提升至 48KB（原 12KB），`read_output` 默认窗口提升至 32KB，并为本地与 SSH 工作区的 `read_file` 新增 1-based 闭区间 `start_line`/`end_line` 行号切片参数，大文件可直接按行号精准读取而无需从头翻页。

## 0.87.0

- 通过自身测试入库的库条目，现在会把文本写进库里的文件。以前这种入库只在索引里记下新版本（加载时用的是索引里的版本），文件却还是旧文本，候选区里等待的那份也被删掉了；所以读文件的人或者复制整个库的工具，看到的和实际在用的不是同一个条目。有一局里，反射树改过并通过自身测试入库，索引里是新树，文件里还是改之前的树。
- `atomic(seconds=5)` 包住程序里不能被打断的一步：期间树上没有节点接管环境，超过秒数后节点又可以接管。提示里写明只包这一步，越小越好。
- 反射树按行为树来判断。一个节点是「条件 + 动作」的顺序节点：`when` 只决定动作是否开始，动作开始后一直运行到有结果为止。`over=` 说明情况什么时候算过去：这时动作被结束、算完成；在这之前就返回的动作算失败。带下层节点的节点是选择节点：先按顺序试下层节点，最后是它自己的动作；失败的节点在同一次情况里不再重试，由下一个接手。先后由树里的顺序决定（`before=`）。这是不兼容的改动：set_reflex 不再有 `priority`、`again_seconds`、`while_holds`，按时间重试（0.2 秒、2 秒）也没有了；at_priority 改为接受节点的名字（它的位置），不给名字则高于所有节点。智能体不能行动时（会话的 can_act），树不做任何判断。
- 在会暂停、并且声明了通道（channel）的环境里，单元按通道共享环境：一个单元只占用它声明的通道（节点用 set_reflex 的 claims= 声明），只暂停用到这些通道的低优先级单元，其余单元在旁边照常运行。环境会被告知要暂停哪些通道，同一时刻启动的多个单元的命令会合并成一条交给它（session._combine）。
- `runtime.compact_at_share`：模型说了自己最多能读多少 token 时（ACP agent 会在用量更新里说），对话在它的这个比例处压缩，不再用固定的 `compact_at_tokens`，和 Claude Code 在窗口约 83% 处压缩一样。摘要仍在这个上限的 70% 处提前写。模型没说窗口时照旧用 `compact_at_tokens`。
- 压缩对话用的摘要会提前写好：上下文达到 runtime.compact_arm_tokens（默认是 compact_at_tokens 的 70%）时，就在后台、与模型自己的调用并行地请求摘要，到达上限时换上，并保留请求摘要之后新增的消息。对话只会等一份还没写完的摘要剩下的时间；只有没有提前请求、或者提前请求失败时，才在上限处当场写一份。以前长时间的运行每次压缩都要停 43 到 70 秒。
- 压缩上下文之后，下一次调用末尾的那条消息改为告诉模型压缩完成时的实际情况：身体状态、正在运行的单元和反射树，都在摘要写完后重新生成，替换掉压缩前那一份。写摘要要花时间（有一局花了 80 秒），这期间世界还在变；之前模型拿到的是摘要之前的背包和运行中的程序，结果去等一个早已被取消的程序。
- 在判断反射条件的过程中调用库函数，不再每调用一次就写一条步骤记录。这些记录的时间原本算进条件的时间预算：由几个辅助函数组成的条件会超出 5 毫秒，连同下面所有节点一起被搁置。程序调用的函数照常记录步骤；条件成立时，反射树仍会记下该条目被用到了一次。
- 程序可以在只有模型才能判断的地方当场问模型：decide(question, show) 会等模型用 <answer> 回答再返回，要看当时情况才能定的事就在当时定，不再提前写死。<wait> 现在必须带上检查，一段只读的程序（<wait>60<check>...</check></wait>）：等待结束时执行，并把输出告诉模型；没有检查的 wait 会被拒绝，检查里不能做任何动作。
- 紧急事件或单元结束不再丢掉模型正在写的回复：它会结束等待，并在下一次调用时最先告诉模型；回复里的程序照常运行，并用 expect 检查它依赖的条件。只有用户的消息仍会作废正在写的回复。以前写了半分钟的程序，会被这期间到来的第一个事件扔掉。
- 带 `over` 的反射节点失败后，情况重新出现时会再次尝试，包括条件和 `over` 永远不会同时成立的节点（低于某个值算饿、高于另一个值算饱）。以前它会永远停在失败状态：只有条件成立时才会检查它的 `over`。
- 在新进程中继续的对话会保留已读过的指南页：页名随对话一起保存，新的程序进程启动时就视为已读。以前每次继续都要被一页一页地拒绝，直到把每一页重新读一遍。
- 反射树什么时候起作用由模型决定。节点分“已启动”和“未启动”：`stop_reflex(names)` 让节点停下（仍在树里，但不回应任何情况），`start_reflex(names)` 让它们开始起作用。库里保存的树在新一局开始时会进到树里，但处于未启动状态（以前是开局立即起作用）：模型在合适的时候用 `start_reflex()` 启动它。只有未启动的节点回应的 `situations()` 条目视为没有被回应。
- 学习说明把“第一次”和“重试”分开：第一次到某一步要靠真的做完前面的步骤走到那里；重试时可以直接把同一个起始状况摆回去，但不能多出前面步骤没留下的东西。按顺序串起来的技能要从任务的起点跑一遍。
- 程序可以读出自己库里一条条目的全文：`library.read(kind, name)` 给出技能的代码和测试、笔记的文字，以便在原名下修改它。库的列表改为用种类和名字指一条条目，不再给库目录里的文件路径。
- 模型可以把条目从自己的库里撤下：library.retire(kind, name, why)，原因记在索引里，文本保留在历史中。学习页要求它每个主题只保留一条，条目错了或过时了就改写或撤下，而不是在旁边再加一条。
- 反射树的节点在设置时就按它调用的东西检查说明页，节点执行时不再检查。set_reflex 拒绝一个调用了未读说明页的 skill 调用的节点，并把节点里交给环境执行的代码（函数里写着的或引用的字符串）交给环境自己的说明页检查；对话开始时从笔记库加载的节点，在写下它时已经检查过。节点执行时没有人在读，也就不再等说明页。
- 反射树的节点可以声明它的程序不占用环境的任何通道（`set_reflex(..., claims=[])`）：它自己不做动作（只设一个 fact，或者设一条别的代码会读的规则），所以不从任何人手里拿走环境，不让后面的节点等待，在它的情况持续期间和其他一切并行。
- 运行中的程序后面只排一个，不排成一串。模型的程序在跑时，仍然让它用 after(unit) 写好并发出下一个程序，现在补了一句"只发这一个"；后面已经排了一个时，改成告诉它不要再往后接，去看正在跑的那个、做准备，并在正在跑的那个的结果不合适时改掉或取消排着的那个。after(unit) 拒绝去等一个自己还在排队的程序。
- 如果一个程序的检查全部成立、却没达到结果，下一个程序只要检查的还是这些，就会被拒绝运行。现在，只要某个程序提出了新的检查，即使这个新检查不成立、它什么都没做，这条拒绝也会解除：它已经找到了之前没检查的东西。之前一局里，模型正是这样发现光标上挂着一个东西；可接下来那个清掉它的程序，因为检查还是原来那几条，被拒绝了。
- 智能体的提示词多了三项要求。每个程序的工作量大约等于模型写下一个程序所需的时间，这样既不会模型在写时智能体站着等，也不会模型反复等一个很长的程序；每次调用都会告知上一次回复写了多久、其中有多久没有模型的程序在运行。练习时，一个部分学会的标准是跑完后带着下一部分需要的所有东西；存下来的是一个目标一个技能，而不是把整个任务存成一个技能。反应树的节点要比较应对当前情况的几种方式（避开、甩掉、处理掉）各自对任务的代价，选代价最小的。
- 模型在得知上一条回复的节奏时，也会得知自上一个程序以来它为等自己的程序结束等了几次、共多少秒，这样程序太长和太短它都看得到。学习页改为：一种做法从前面步骤真正留下的状态出发、不添加任何东西做成了，才算学会；练习时和平时干活一样按节奏分程序。
- 环境表示智能体现在不能行动时（状态里 `can_act` 为 false），不再告诉模型上一次回复的节奏：这时没有东西在等模型。反射树不被判断用的是同一个信号，现在默认从状态里读取。
- 练习说明改为让 agent 把还没学会的部分按顺序拿来练（原来写的是“直奔还没学会的部分”），并加了一句“聪明地用你的时间”。
- 练习任务外面的那段文字说明了练习是为了什么：学会任务需要的东西；这一局里没有任何事算作任务本身，任务的规则在这里不约束它，agent 直接去练还没学会的部分。原来的“从比任务更好的起点练习证明不了什么”一句已删除。
- 反射超时看门狗不会再让整棵反射树卡死。看门狗把"超时"异常抛进调用方的线程，这个异常会在该线程执行下一条字节码时落下；如果恰好落在看门狗自己的登记代码里、刚拿到锁之后，这把锁就永远不会释放，之后所有反射调用都卡在等这把锁上（有一局里所有反射全部停止，程序也都卡在一个永远不结束的单元后面）。现在调用方这边不再拿任何锁：登记和注销都是单次的字典操作，看门狗通过队列被唤醒，到期的调用由谁处理，靠"谁先把它从登记表里取走"来决定。
- 反射树的节点在它的情况结束时立刻交还环境：它的程序就此结束，算作完成（set_reflex 的 while_holds=True，默认如此；设为 False 则一直运行到程序返回）。以前条件已经不成立、或者 fact 已经让它让开的节点，会一直占着环境，直到它的程序自己返回。
- 记录里会写下反射节点没做的事：带程序的节点会记下它对应的情况什么时候出现、什么时候结束（rule holds、rule over）；情况成立期间如果程序没有启动，也会记下原因（waiting：下面有节点在应对更窄的情况、它的下一轮还没到、另一个节点先在运行），每个原因只记一次。之前有一局反射没有动作，记录里看不出原因。另外，反射的程序不再要求先读说明页：在另一个进程里接着跑的对话，开始时没有任何说明页被记为已读，它的反射一触发就会报 "read how routine is used first" 并失败。
- 反射的单元不再被当成模型自己的程序告诉它。以前正在跑的反射会被列为"你的程序"，排队下一个程序的提示也指向它，有反射在跑时还会漏掉"程序已结束"的提示；模型于是把反射当成自己的工作去盯着、去取消。
- `harness share` 把 agent 学到的东西（一个 library）作为包发到 GitHub、其他 git 远端、网站文件夹或另一台电脑，并给出安装它的那一行命令。安装后在 `$HARNESS_HOME/libraries` 下得到一份副本，`--library NAME` 直接使用并在里面继续学；之后再安装时，只有没被学过的副本才会被替换。`harness install` 也接受 GitHub 仓库地址。
- 学习页改为：每件要做的事写一个技能，大小以调用一次就是一个合乎模型节奏的程序为准；不再要求写一个按顺序调用其他技能、从任务开头跑一遍的技能。
- 系统提示词保持对话开始时的样子：库条目生效、技能或环境加入或离开时，改为在模型下一次调用时以一条消息告知。对话被摘要后，读过的页面只列名字，不再整页附上，要再读用 `guide(name)`。这两点都让模型读过的内容保持为服务商可缓存的前缀，也让摘要之后剩下的上下文更小。
- 条件读状态的反射节点在没有程序运行时也每个周期判断：这时也读环境状态，因为环境会自己变化。以前只在有程序运行时读，所以像“没气了就上浮”这样的节点在模型两段程序之间思考时得不到判断。
- 没有用户的运行和有用户的会话使用同一套轮次规则。模型的答案结束这一轮；它启动的程序还在运行时，运行继续，程序结束会开启下一轮；没有程序在运行时给出的答案才结束整个运行。以前第一条答案就结束运行并取消正在运行的程序。运行的上限（模型调用次数、时长）覆盖它的所有轮次。纯文字回复一律是答案：只说“接下来要做什么”的回复不再被当作格式错误退回。
- 立即告知（优先级 `now`）的事件，不再打断正在回应另一件立即告知事件的模型调用：同一紧急程度的事件互不打断，后来的随下一次调用告知。之前一个反射节点每次失败都立即告知，几秒内反复失败、动作、再失败，每次失败都把回应上一次失败的调用作废，身体被打死时模型一次都没回应上。节点自己设定的队列位置也覆盖了"正在回应的同一事件不打断"的规则。
- 程序运行时，先告诉模型写好并发出下一步的程序（用 after() 排在后面），然后才是回来查看正在运行的程序：一个程序结束时，智能体立刻接着做，而不是站着等下一个程序写完。

## 0.86.0

- 反射的条件出故障时，不再把这个节点和它下面的节点删掉。条件抛异常，这一次算不成立，下一次照常判断；连续三次太慢，节点留在树里但暂停判断，重新设这个节点后恢复。每种原因只告诉模型一次，节点的状态行里写出次数。节点试验时条件抛异常，试验结果里会写明。
- 反射节点是什么、自己说明什么，有了变化。模型设的每个节点都要做点什么：不带 `do=` 的 `set_reflex` 会被拒绝，上面带着其他节点的节点也要有程序（它是整个处境的兜底，管下面没有节点应对或没解决的部分），事件名只用于盯着某个程序的目的，不是对处境的应对。每个节点自己说明模型会听到什么：`tell=`（"never"、默认的 "first"，或每次都告诉的 "later"、"next"、"now"，对应模型队列里的位置）管事办成时，`tell_failed=`（默认 "now"）管事没办成又没有别的节点接手时。试验（`test=`）不再是必须的，也不再接受用一句话代替试验；改为设节点时把条件当场判断一次，抛出异常的被拒绝。提交给库的反射树按节点在树里的样子收下。`runtime.reflex_trials` 改名为 `runtime.reflex_method`。修了两处故障：告诉模型并结束正在运行的东西的节点（`do="EVENT", ends=True`）不再把它下面节点的应对结束掉；挂在别的节点下面的节点，在自己的条件或上面某一层的条件不再成立时就算完成。
- 存进库的树（`reactive` 条目）除了 `set_reflex(...)` 还可以调用 `situations(...)`，这样清单会和节点一起恢复；加载时 `covers=` 里指向清单中不存在的行会被略过。存进库的树调用了别的东西时，拒绝里写明是哪一行的哪个调用，库的说明页写出了这条规则并给了例子。
- 程序还在运行、回合回到模型手里时收到的消息，以及核心提示词里对应的一条，现在写的是一个运行中的程序要求模型做什么：知道它还要跑多久，不要等到它结束才知道失败，在它该结束之前早早回来看，让它的报告显示进度，并在两次查看之间为之后做准备。此前这条消息在程序刚开始两秒时就要求模型“跟住它”，而那时还没有任何东西可跟。
- `expect(text, check)` 的要求从"程序启动时"改到"动手的那一刻"：程序此前没有检查过任何东西时，对环境的动作调用会被拒绝；不动手的程序（读说明页、保存代码、设置节点）不需要它。检查函数自己在环境里做的事算作读取；反射节点的程序不受此限制。程序还在运行、模型被问到时收到的消息，现在写明此时要做的两件事：跟住这个程序，并用不需要对环境动手的事为之后做准备。`after(unit)` 等到某个单元结束（不论怎样结束）：在另一个程序还在运行时发出的程序以它开头，然后用 `expect` 检查，再动手。
- 核心提示词缩短到不到原来的一半，只留每次回复都用得上的内容：怎么回复、怎么工作、每个调用一行。反射树的细节（节点的每一项设置）和单元的细节（等待、会被告知什么及顺序、自己启动的单元、谁占用环境）放进两页按需读的说明里：`guide("tree")` 和 `guide("units")`。读过的页在对话被摘要之后会重新给一遍。`reflex_method()` 仍然可用，返回的就是 `guide("tree")`。其余几段按同一标准整理：一轮结束后的复盘请求（不论 agent 在什么环境里行动都一样）只要笔记、记忆或技能，不再要“反应式辅助”，反射树的节点从 agent 设好的树里保留；学习库那一段在 `library.propose` 的签名里补上了 `setup`，不再提并不存在的 `tree` 调用；清单那一段不再带具体任务的例子；讲世界记忆的那一段没有任何设置能打开，提到的调用也不存在，已删除。核心不再点名任何一种环境。默认配置里没有电脑或游戏的专用段落，也没有提示词对照表：每种环境的包在自己的 `kinds.toml` 里声明它的提示词包和 agent 在它上面的设置（`prompt`、`agent`），也可以声明这种环境特有的东西（`unnamed_in_lock`、`library_experience`、`record_waits`、`memory_report`、`interfaces`）。没有指明环境种类时，默认是 `none`（没有环境的对话），不再是机器人。会受影响的：`skill.toml` 必须写 `embodiments`（它运行在哪些种类上，或 `["*"]`）；环境文件和 worker 的 profile 必须写明 `kind`；`harness.embodiments.profile()` 已删除（它只为一种环境构造 profile，应当放在那种环境的包里）。`verify(claim)` 现在每种环境都有。核心里其余属于某个包的东西也都还给了那个包。会话主机和命令行不再点名任何工作区种类：提供者自己说明它的种类排在第几位（`describe` 里的 `order`）、预选哪一个（`preselected`），包可以给 `harness run` 加自己的参数（主机模块的 `run_arguments` 和 `run_sets`；`--vm-image` 现在是 computer 包的）。`environment_kinds()` 列出对话能切换到的环境，提示词里不再列举。包自带它用到的第三方源码地址（包内的 `third_party/sources.toml`），核心的列表是空的。不属于核心协议（`http`、`openai_chat`、`mcp`）的服务写明自己的协议名并给出该协议自己的表，读作 `ServiceSpec.options`（原来是 `ServiceSpec.xpolicylab`）。守卫动作 `OPEN_GRIPPER`、`BACK_OFF` 和提示词特性 `measured_gripper` 不再由核心提供，由拥有它们的那种环境的包来命名。核心里的固定版本文件 `environment/constraints.txt` 原本属于某一个 benchmark，已删除：browser benchmark 的环境不再引用它（下次用到时会重新构建一次）。提示词包必须有 `pack.toml`：给没有它的包用的默认段落表点名了某些包的技能，已删除。direct 模式的动作词表（`runtime.actions`）改为收到 `skills`（已启用的技能），不再收到 `allow_policy`。
- `fetch` 现在以 the-harness 加版本号表明自己，不再冒充浏览器：向程序提供页面的网站会拒绝之前那个名字。
- 讲反射树怎么建的那一页说明了试验是为了什么：一个节点只有一个说得清的目标（它的情况过去并且保持过去时，什么成立），节点的条件在这一点还没成立时一直成立，应对照这种情况最难的样子来写，试验用一个普通的情况检查这个目标。达到目标的节点就算通过，之后不再往目标上加东西。先把整棵树都设上，每个节点带一次试验，再回头修没通过的节点。
- 程序在动手前先检查它依赖的东西：`expect(text, check)` 立刻运行 `check`，返回 True 或它实际看到的内容。不成立时，会动手的程序就此结束并把看到的内容告诉模型；只读的程序继续读完。没有 `expect` 的程序不会启动（`runtime.purpose` 为 "required" 时）。程序结束时列出每条预期及其检查结果；全部成立而结果没有达到时会明说。核心提示词还写明了做事的方法：计划拆成有先后、各有可检查结果的目标；程序运行期间先跟住它，再准备下一步；同类问题再次出现时先列出可能的原因。在不该动的时候动了的节点，在树里改；`at_priority` 只用于少数情况。库的说明页写明了怎样学会库里没有的东西，以及什么算学会。
- 核心提示词去掉了“知道得够了就动手”一句：它被理解成可以不先规划整棵树、不先检查动作所依赖的东西就动手。
- 提示词只在一处说明怎样算试过，其余各处都跟它一致：一样东西照它要应对的最难情况来做，用能看出它是否达到目的的最小情况来试，达到了就算完成。主提示词不再要求先试最难的情况，也不再要求失败代价越高试得越多；练习说明不再要求每样东西都做成不止一次（只有结果靠运气的才多做），并说明反射树的节点按树自己那一页的办法来试。那一页要求把铺开的每个节点都设上、各带一次试验，然后才回头修。agent 提交给库的反射树不再附测试：它凭节点设上时做过的试验收进库，不会再运行一遍；带测试的 `library.propose("reactive", ...)` 会被拒绝，设出来的节点和树里的不一样也不收。
- 模型有程序在运行时，每一次被叫起来都会收到同一段话，说明这个运行中的程序要求它做什么：程序刚启动时、一次等待结束时、另一个程序结束时、有事件到来时都一样。此前只有启动后的那一次带着这段话；模型回来查看时只收到状态，别的什么都没有；而在运行中的程序旁边结束的另一个程序，后面还跟着“程序结束了，回答或者写剩下的部分”。
- skill 可以带自己的说明页。在 `skill.toml` 里声明（`[guides.<名字>]`，`file` 是相对 skill 目录的路径），模型用 `guide("<名字>")` 读，和读核心的 `tree`、`units` 一样。一页可以指明要等它读过才能调用的函数（`before`）：这一页读过之前调用这些函数会被拒绝，拒绝信息里写明该读哪一页。读过的页在对话被摘要之后会重新给一遍。
- 核心提示词说明了反射树的用途：及时行动，因为模型回复一次要好几秒。节点的应对是一个在这种情况留出的时间内生效的动作；告诉模型只用于还不知道该用什么动作的情况，或者在动手之外。告诉模型的节点也可以让正在运行的东西结束（`set_reflex(name, when, "EVENT", ends=True)`）：那次执行以这个事件结束。会告诉模型树里有几个节点只是告诉它、自己不动手；树里什么都没变、也没有这类情况可说时，这一轮就不写树的那一行。
- 反射树的节点现在和它的试验一起设置，设计树的方法在建树时才读。`set_reflex(..., test=...)`：`test` 是一个把节点的情况造出来的函数（当场运行，`set_reflex` 返回试验显示的结果：节点有没有轮到、花了多久、它的程序有没有让情况过去），或者一句话，说明这个情况在这里为什么造不出来；两种写法节点都立刻生效。一局里设第一个节点之前，模型要先读 `reflex_method()`，也就是讲树怎么设计和试验的那一页，核心提示词里不再带这部分；没读过时 `set_reflex` 会被拒绝，对话被摘要之后这一页会重新给一遍。节点的程序第一次在试验之外把事办成时，会告诉模型它做了什么（`REFLEX_ACTED`）。树的那一行会说明有几个节点没试过、几个在试验里没起作用。`runtime.reflex_trials = "optional"` 关闭以上全部。不兼容之处：除非把这个设置改成 `optional`，不带 `test` 的 `set_reflex` 会被拒绝；库条目设置的节点不受影响。
- 说明页改为按用途讲上报，而不是按函数的参数讲：节点的 `report` 是模型被告知这个节点时读到的消息，为这个节点的处境而写（到时候判断处境过去没有、下一步做什么所需要的东西）；程序的 `until(report=)` 同理，为这个程序而写。函数怎么调用放在后面交代。原来把图片说成"能说明处境的值"之外的补充的那句话已删除。
- 节点和程序对自己的上报是一条消息，不再是一行文字：上报函数可以返回文字、普通数据、图片（`look(...)` 或 `get_observation()` 的结果，或程序自己做的图）、文件（`pathlib.Path`：图片文件显示出来，文件夹列出名字，其他文件给出文本），或者按想要的顺序把这些放在一个列表里；上限是 2000 字文字、4 张图、4 个文件。上报函数里的 `look` 只属于这条上报。`look(camera, ...)` 会把它不认识的设置原样传给环境，这样环境的画面可以有自己的设置（看哪一段时间、抽几帧），具体有哪些由环境的说明页写明。一个反射从另一个反射的程序手里拿走环境时，不再告诉模型"这是你写那个程序时选的"。
- 模型用 `situations(...)` 列出整个任务里会发生在智能体身上的事，每条一行；每个节点写明它接的是哪几行（`set_reflex(..., covers=[...])`），不需要节点的行要给出理由。没给清单时 `set_reflex` 被拒绝；清单里有没着落的行时，对环境动手的程序被拒绝。一个程序的预期全部成立而结果没有达到之后，下一个要动手的程序必须带一条上次没有的预期，否则被拒绝。技能可以声明某次执行只是读取（`reads=True`），这样的执行不要求 `expect`。因为没读说明页而被拒绝的调用，现在随拒绝一起把页交给模型。核心提示词只保留一份目标清单，库的说明页不再要求第二份清单；树的说明页写明了节点何时可以再次开始（`again_seconds`）。
- 讲反射树的那一页，把“节点告诉模型什么”和“被打断的事怎么办”各归到一个问题上来选：模型拿到这条消息会做什么；节点行动之后，被打断的事是否还正确。不再写“危险的事用最急的那一档”。
- “会发生什么”的清单（`situations(...)`）只对列清单时环境的情况值有效：状态显示情况变成了别的值之后，要动手的程序会被拒绝，直到重新给出清单；拒绝里写明先把这个地方想清楚。环境可以给每一条要求列清单的消息加上自己的一句话（profile 里的 `situations_hint`），例如先去读它自己的说明。没有 `expect` 就动手时的拒绝写明：对每个动作都成立的事不算预期；“预期全部成立但结果没到”的消息把 `until` 写错列为另一种原因；程序还在运行时的消息写明：下一个程序依赖它的结果时，先看结果。
- 反射树的节点和程序自己决定模型被告知时读到什么。会告诉模型任何事的节点现在必须带 `about=`（一句话：它管的是什么处境）和 `report=`（视图和节点程序返回值的函数），否则拒绝；只有 `tell="never"` 且 `tell_failed="never"` 的节点可以不带。程序可以写 `until(condition, report=..., interrupted=...)`：`report` 的返回值在模型每次听到这个程序时都会带上；`interrupted` 说明被反射拿走环境时怎么办：`"tell"`（默认：程序继续并告诉模型，同一个程序最多单独告诉三次，其余随它的结束一起告诉）、`"stop"`（在那里结束）、`"never"`。关于反射的通知现在是一段话，不再是一条原始记录：节点和它的那句话、它从哪个程序手里拿走了环境以及第几次、节点的 report、那个程序自己的 report。
- 核心提示词和“未检查就动作”的拒绝文字多要求一类 `expect`：这个动作除了它要改的东西之外还会改变什么，做完以后 agent 处在什么状态；它必须能从那个状态接着做下去。
- 核心提示词把“怎么干活”写成一个环：从一个动作是为了什么，到观测到它做成了什么；并且在用得上的时刻多告诉 agent 一些事实。程序必须说明自己是为了什么（`until(condition)`，只读的程序写 `until(None)`），否则不会启动；`runtime.purpose = "optional"` 可关闭这一要求。反射可以让被它的程序打断的东西结束而不是恢复（`set_reflex(..., ends=True)`）。事件带上它是这一局里同类的第几次；在跑的单元带上被哪些反射暂停过几次；反射树带上有几个节点从没轮到过。写了时间的等待按所写的时间（以前会被截到 `runtime.longest_wait_seconds`，现在这个设置只用于没写时间的等待）。告诉模型的和模型回复的全部内容保存在运行目录的 `record.jsonl` 里，压缩之后的那段话会给出它的路径。计划（`plan`、`step_done`）在模型十次调用没碰它时会重新给它看。环境可以在自己的说明里指出状态中哪一项表示 agent 的处境（`"situation"`）：这一项第一次出现新值时会告诉模型。`review(code, purpose)` 让一个没看过对话的子代理来读代码。

## 0.85.1

- 文档：“多模态优先”页面改为讲原则（每种模态保持原样，没有哪种排在前面，新模态不需要新系统）；原来写在这页的调用移到了新的参考页“观测与画面”。Discord 邀请链接改为 discord.gg/JbxU88aZyZ。

## 0.85.0

- 对话会像 Codex 和 Claude Code 那样读取说明文件：你自己的 `~/.harness/AGENTS.md`，以及项目的说明文件，从项目根（最近的含 `.git` 的文件夹）一直读到对话所在的文件夹，每个目录读一个：`AGENTS.override.md`、`AGENTS.md` 或 `CLAUDE.md`，再加上该目录的 `CLAUDE.local.md`。`@path` 可以引入另一个文件。设置项 `instructions.load`、`.files`、`.root_markers`、`.max_bytes`（32768）和 `.exclude` 决定读取哪些；`harness --bare` 和 `harness run --bare` 一个都不读。
- 反射树的任何节点下面都可以挂节点。节点自己做的事，应对的是属于它这种情况、又不属于下面任何一个节点的那部分：下面的节点先轮到，没有一个在应对时才轮到节点自己的程序或上报，下面有节点开始应对时它让位。所以不必先把一个节点改成“组”才能往下挂：只要那个节点的 `when` 是条件，`set_reflex(..., under="name")` 就可以用，而且不用重新设置它。核心提示词说明：节点的条件按 agent 身上正在发生什么来写，不按原因来写；以后学到的东西挂到它下面。
- 在 macOS 和 Linux 上，调整终端窗口大小后不再残留输入区的旧行：终端对话会清屏，按新宽度重新输出整段对话，再画出输入区。聊天开始之前的终端滚动记录也会一并清除。
- 反射树应对不了的事现在会到达模型。上报节点（`do="NAME"`）现在真的会告诉模型：此前它的事件只被记录，从未送出。它和同一处的其他节点一样按次序轮到，只有排在它前面的节点都没有在应对时才上报，所以一种情况下面的最后一个节点告诉模型的正是没人应对的那部分。条件能看到变化：`view["was"]`、`view["unchanged"]` 和 `view["units"]`。程序的优先级只为一个动作持有：用 `with at_priority(n):` 代替 `at_priority(n)`，后者在 `with` 之外不再持有任何东西并会说明；在环境里长时间运行的代码通过 worker 状态里的 `"priority"` 要优先级。这个优先级和实际运行的那个节点自己的优先级比，不管它在树的哪一层：此前是和这部分树最顶上的节点比，所以一个优先级为 0 的组会让组里所有节点都排在任何要了位置的程序之下。核心提示词说明意外有两种：发生了却没有应对的事，以及该发生却没有发生的事，两种树都要告诉模型。
- 核心提示词说明了反射树怎么设计：从上往下，先定最宽的情况，再把每个分成更窄的；几个条件里共同的部分只在它们上面的节点里判断一次；宁可树深不要树宽，因为挂在别的节点下面的节点只有上面那个条件成立时才被判断，而且宽的节点能接住没列出来的情况；新节点挂到它所属的最窄的那个节点下面。

## 0.84.0

- 配置文件有误时会显示路径和原因，不再覆盖原内容。补齐缺失的密钥后可以继续配置模型；就绪检查使用实际启用的模型，默认模型冲突会明确报错，OpenRouter 使用你指定的端点，并复用已有凭据。自定义端点支持不需要密钥的本地服务。 续接时会拒绝用于新对话的选项，不再默默忽略。选项须写在命令之后；模型恢复期间无法应用的推理强度会明确提示。启动终端时，模型或推理强度参数也不能与外部 agent 参数合用。
- 一个持续失败的反射，在它成功完成一次之前只告诉模型一次，即使它的情况时有时无也一样；此前每次新的失败都会再报一次，并把模型正在进行的调用放到一边。重复一条模型尚未回应的事件，也不再把调用放到一边。
- 连接 POSIX 托管终端后会同步本地窗口尺寸，并在窗口变化时更新；客户端连接前也有有效的初始尺寸。旧 host 和其他终端后端保留原有行为。
- npm 启动器保留 Python 子进程被信号终止的退出状态，不再误报成功。
- 卸载包会保留其他项目或数据目录可能仍在使用的共享缓存。更新选择兼容版本并保留声明的版本范围，在运行中的应用里也会刷新 registry。项目安装等待信任确认时，如果依赖声明发生变化，会要求重新安装，避免覆盖修改。下载来源和等待确认不会锁住其他包操作；如果另一项操作正在写入包文件或记录，新请求会立即说明未排队并提示稍后重试。损坏的环境会自动重建，安装失败会显示原因，只重试暂时性网络故障；终端会使用声明的固定依赖版本。 Browser 依赖 computer 0.8；browser、computer 和 external-agents 要求 Harness 0.82 或更新版本。核心遇到旧 computer 包时会给出升级命令，不再运行不兼容的托管工作区协议。 项目更新只改变锁定结果，不会把间接依赖加入声明；在项目外执行 `--update --project` 会拒绝操作，不会改动用户级包。 按项目清单安装会保留原来的来源引用与版本范围，也兼容旧的本地路径记录。单独更新依赖时会遵守保留的父包约束；一起更新或替换父包时则使用它的新依赖要求。 本地来源不会被当成 registry 包，相对路径以项目根目录为起点，旧 URL 记录也可继续使用。按清单安装会沿用仍兼容的 registry 锁定版本。依赖变更与本地替换都会遵守保留父包和已记录的范围；已有记录不兼容时会在写入前拒绝。旧 computer/browser 可用一条命令联合升级，项目的过时锁定记录冲突会提示显式移除。 复用缓存会检查来源身份与兼容性，包括从开发副本或其他 registry 切换到同版本包。清理会拒绝当前目录、它的祖先目录、用户主目录及文件系统根目录。 Registry 镜像按相同归档校验和识别；隐式恢复遇到不同或缺失的内容，会要求显式更新或选择来源。来源选择会同步声明和依赖。自动安装尊重开发来源、禁用状态与固定范围；更新保留启用状态，并选择当前平台兼容的版本。 恢复已有能力时会刷新进程中的包信息，并补齐缺失的缓存文件，保留用户设置。恢复命令保留已保存的范围；未具名的开发依赖和不可恢复的项目锁会在写入前拒绝，缺缓存时也会核对锁定归档的校验和。 自动恢复会在所有作用域核验已有 registry 内容，显式更新则保留选择新内容的权限。依赖恢复给出联合命令，registry 读取失败保留真实原因；已安装且可用的能力会在安装策略检查之前复用，不再反复发出包变更通知。 恢复命令只处理相关的已安装包，也能处理过时锁条目或孤立锁文件。首次安装新 provider 时，同样会保护已经选定的共享依赖。
- 学习环境的运行不再在开头被告知它有多少分钟。设置 `runtime.tell_budget = "always"` 时，剩余时间仍然每次调用都告知。
- 模型服务错误会保留原始回复并给出恢复提示。无需认证的兼容端点不再收到虚构的 API key。
- 日志最后一条事件未写完时，会话可以安全恢复；host 停止后仍未关闭的会话会标为已中断。续接会话以最近的用户消息或恢复操作为准，不受后台事件影响。只请求会话信息时不再加载整份对话记录，事件流中断后会逐步延长重试间隔，并允许取消。Host 一致使用选中的启用模型，并支持无需密钥的自定义端点。 尚未安装或选择环境时也能管理包；新安装的环境会立即可用。RPC 不再忽略续接参数后另起会话；续接现有会话请使用 `harness run --continue` 或 `--session ID`。
- `harness install --tui` 可以在离线前准备终端依赖，无需启动对话或配置模型密钥，也可以和包、worker 的准备一起执行。
- 终端将后台启动结果和 shell 输出留在发起它们的会话中，host 失联后可以重新连接，并通过运行中的 host 管理包。程序详情保留完整输出，长段落和草稿正确换行；内容和宽度未变时复用详情渲染。等待 host 响应时界面保持可操作，可以退出等待；包操作则继续在后台完成。调整推理强度会保留命令行选定的模型，不会把该强度带到后来选择的其他模型。删除选中的模型后会提示通过 `/model` 重新选择，不会暗中改用默认模型。

## 0.83.0

- 审批设置和权限页面写明了目前哪些环境会识别敏感步骤；项目文件夹里的命令和文件写入还不检查，只有 设置 `approvals.ask = "programs"` 时才会等你批准。
- 不再每次调用都告诉模型这次运行还剩多少（模型调用次数、环境步数、练习时间）：上限由宿主执行，到了就结束这一轮。需要倒计时的运行，例如单局只有几十次调用的评测，设置 `runtime.tell_budget = "always"` 即可恢复原来的告知。反思提示词里不再有属于某一个游戏的内容。
- `harness --help` 和包的描述把 The Harness 称为自主控制，让智能付诸行动。
- 自己到达模型的东西现在走同一个队列，分三级优先。事件、环境告知的事、以出错结束的单元会把途中的调用放在一边（`now`）；单元的结束和用户的消息随下一次调用送达（`next`）；被程序的优先级挡住的反射在模型下一次等待之后送达（`later`）。每次调用，模型都按同样的顺序被告知：它上一条回复的结果、到达它的东西、现在的情况（状态、正在运行的单元、反射树的变化、剩余调用次数），等待只是到了时限时也一样。对你的变化：模型正在写回复时发来的消息不再把这条回复放在一边，回复先照常完成；要让它就地停下，先暂停（Esc 或"停止"）。事件的写法由 `Unresolved event: {...}` 改为 `Event KIND from SOURCE: ...`。
- 核心提示词说明了反射树怎么组织：一个节点就是一种情况，它下面的节点把这种情况再分细，其中最后一个应对其他节点都不管的部分，每一层都是如此。不管 agent 在做什么都会发生在它身上的事属于这棵树，不属于当时碰巧在跑的程序。

## 0.82.0

- ACP agent（Claude Code、Codex 以及 ACP Registry 里的其他 agent）可以当作 Harness agent 的模型：`models.json` 里 provider 为 `acp:ID` 的条目现在让 Harness agent 用它做决策，程序、工作区、学习和 library 都可用；以前选这个条目会启动 agent 自己的会话。要启动 agent 自己在目录里的会话，用 `--agent acp:ID`；`--agent` 加 `--library` 现在会报错，不再被悄悄忽略。`harness agents update` 不再返回 HTTP 403。
- 把 ACP agent 当作模型时，一次运行内会持续使用同一个会话：只是去掉了旧图片、丢弃了未采用的回复、或系统提示局部变化的调用，不再重发整个对话。对话结束或更换模型时，agent 的进程随之结束。agent 无法设置的模型或推理档位现在会报错，不再被忽略；填 `"default"` 表示使用 agent 自己的选择。
- 终端聊天会按原样显示 agent 回答里像 HTML 的文字，不再把它丢掉：`Vec<String>` 不会再只剩 `Vec`，以 `<div>` 等标签开头的一行也不会再连同后面几行一起消失。`<br>` 显示为换行，`<kbd>` 保留按键样式。
- 在终端对话里输入 `/approve ` 会提示 app、session 和 always，不再弹出错误页面。
- 给模型的内容处处有上限，有省略的地方会明说。 - 对话改为压缩而不是截断：一次调用读到的上下文达到 `runtime.compact_at_tokens`（默认 150000）时，模型写一份摘要，替换掉最近消息（最后 1 万到 4 万 token，至少五条）之前的对话。模型超过 `runtime.clear_results_after_minutes`（默认 60）没有回复、服务商缓存已冷时，除最近五个以外的程序结果被清掉。发给 OpenRouter 上 Anthropic 和 Qwen 模型的请求会给系统提示词和最后一条消息打上缓存标记。`runtime.max_history_turns` 已移除（仍设置它的配置会被拒绝），改用 `compact_at_tokens`。trace 记录 `compaction`，不再有 `context_shortened`。 - 单元打印或返回的内容在 30,000 字符以内完整告知（原来截到 8,000 和 2,000）；超过时存成程序可读的文件，模型看到文件位置和开头 2,000 字符。`output_of` 最多读 30,000 字符。 - 每一轮只告诉模型反射树里有多少个会行动的节点、上次告知以来哪些有变化（最多 10 个），不再发整棵树。`reflexes()` 给出顶层节点，`reflexes("name")` 给出某节点下面的节点，一次最多 50 个；节点的 `under` 现在是它下面节点的名字。 - 系统提示词在各次调用之间保持不变：主动学习的运行学到了什么，随程序结果告知，有变化时才完整给出。库里的技能列表不超过 8,000 字符（超出部分只列名字），笔记不超过 200 行或 25,000 字符。
- 能在自己那边运行代码的环境提供感知量：`sense(name, code)` 让环境每次报告状态时用它自己的语言算出一个值，规则和树的条件用 `view["sensed"][name]` 读它，程序用 `get_state()["sensed"][name]` 读它。条件原先在状态里看不到的东西只需定义一次，反应层和程序共用。worker 在 profile 里声明 `"senses": True` 并提供 `sense`、`senses`、`drop_sense` 即可。
- 环境可以把自己发生的事情作为一条消息告诉模型。运行为此保留了一个入口 `TaskRun.tell(content)`：`content` 是一个字符串，或者像对话内容那样由文字和图片组成的列表，它会立刻到达模型（等待结束，在途的调用重新询问），模型读到的是"Message from the environment"。profile 里写着 `"tells": True` 的 worker 会被告知往哪里说（`tell_to`），它的 `tell(content)` 把消息投递过去并立刻返回；`BenchWorker` 两者都有。不为此按时间读取任何东西，没有声明 `tells` 的 worker 行为与之前相同。监听只在运行所在的这台电脑上。
- 反射的条件偶尔慢一下，不再让树失去节点。某个周期里因为前面的节点把预算用完而没轮到判断的节点，改为下一个周期再判断，不再被移除；条件超过预算要连续三次才算故障。此前，一个条件超出预算 0.6 毫秒就移除了整棵树的全部节点。 模型是某个 agent 的会话时（`acp` 后端），压缩后的对话现在会开一个新会话，只带摘要和最近的消息。此前它会在旧会话里继续，而旧会话仍保留着全部内容：上下文没有变小，于是每次调用前都再压缩一次。
- 环境可以说明它交给 agent 使用的东西放在哪些目录（worker 的 profile：`"references": [path, ...]`）：程序所调用的库的文档和源码。程序可以读这些目录，模型在第一条消息里得知它们的位置。核心提示词说明：交给 agent 使用的东西也是“现有的东西”的一部分；在依赖一个不是自己做的东西之前，要从它本身弄清它做什么、默认假设什么、哪些留给 agent 决定，而不是凭对它的印象。
- session host 停掉后，终端对话会在大约 15 秒内说明情况，不再一直显示 working；agent 工作时连按两次 Ctrl+C 也能退出。
- 用 `harness install` 或 `harness remove` 安装、删除或更新的包，下一个对话就能用上：session host 会在没有打开的会话时自动重启，不再需要手动 `/host stop`。
- 核心提示词里的原则整体重写成一套，取代原来分开的三段。世界自己在走；替模型行动的有三样，快慢不同（模型带着判断、程序一步步、反射立刻），工作就是把每一种可能出现的情况交给合适的那一样。由此推出：从现有的出发，把任务需要的东西说成一组必须成立的事，而不是一串步骤；说清会出现什么（危险、反复出现的需要、恰好够得着的所需之物、失败的动作），不能等的在它出现之前交给反射；把反射树作为整体来设计，做到完备（每种情况都有节点）和自洽（节点的先后由此刻不出手的代价决定，条件是模型的完整判断）；造和测的力度与失败代价相称，出了问题修它所属的那一类。 学习运行的指令说明练习时间用来做什么：还做不成的事，自下而上，每一部分做到可靠再去学依赖它的；一个部分花多少时间与它失败的可能和代价成比例；环境允许时直接布置出要练的情境。 每个单元结束时都给出同一份报告，不论是谁启动的：怎么结束的（`ended`：自己跑完、出错、某个事件、被取消、到了时限）和它要办的事办成了没有（`done`），这是两回事。单元要办的事是它的完成条件：程序里的 `until(condition)`、`spawn(fn, until=condition)`；反射的程序则是"反射的条件不再成立"。反射的程序结束时情况还没过去，就算没办成：同一处后面的节点得到环境，或者把程序的报告告诉模型（以前只有抛出异常的程序才算失败，反射可以长时间无效地行动而模型不知情）。模型看到的程序结果开头从 `Program N status: ok` 变为 `Program N ended: by itself; done: no` 这样的形式。反射的优先级为 0 或更大，每个反射都从模型的程序手里接管环境：模型主动要做的事是它自己的程序，不是反射。 学习运行的指令是三小段：这是练习、有多少实时时间及其留下什么、什么算学会：一件事不靠帮助办成了不止一次，而且起点是它前面那些部分真正留下的状态。它不再规定按什么顺序练习，也不再说明代码如何被采纳和 situations 条目。 能暂停的环境会被告知是谁接管的（`pause(episode_id, by)`），被保持的一方恢复时可以知道自己被打断过、被谁打断。 核心提示词说明了反应层是做什么的。Agent 做两种事：应对发生在它身上和身边的事、应对完还在原处（它的反射树，自己运行，不经过模型）；以及主动去让一件原本不成立的事成立（模型的事，由它的程序去做）。树要整体设计，不是出了什么事就长一块：会发生在 agent 身上的每一类事都有节点，模型还不会应对的那一类有一个告诉它的节点；学会的做事方法是技能，不是节点。每一轮都会告诉模型树的近况：有哪些节点，每个节点的程序启动、办成、没办成各几次；树是空的也会明说。
- 学习运行现在可以留下 agent 自己写的 skill 和反应规则。新设置 `learning.admission`（`HARNESS_LEARNING_ADMISSION` 优先于它）决定这类代码如何被接纳：`fixture`（默认，与之前相同：只靠这台电脑为该条目提供的 fixture）、`own_test`（环境报告 `physical: false` 时，宿主还会在两个程序之间运行条目自带的测试；通过则以 provisional 接纳，显示为 `provisional (own test)`，该 library 之后的运行会加载它）或 `off`（不接纳也不加载任何学到的代码）。靠自带测试接纳的条目，记录满 3 次使用且成功不足四分之一时退回待验证。`harness library show` 会为每个代码条目标明它是由 fixture 还是自带测试接纳的。
- 反应层是一棵树，只有一个调用往树上放节点：`set_reflex(name, when, do=None, under=None, priority=0, every=None, again_seconds=0)`。`when` 是看视图的条件或事件名；`do` 是程序、要发出的事件名、结束执行的动作（`"stop"`），或不写：此时节点是一个组，供挂在它下面的节点使用。挂在另一个节点下面的节点，只有在上面那个节点的条件成立时才轮到；同一处的节点里靠前的从靠后的手里接管环境，做完还回去；节点的程序失败且同一处后面没有节点接手时，告诉模型（`REFLEX_FAILED`）。树顶优先级低于 0 的节点只在模型没有程序运行时才轮到。 以下已删除，不保留兼容：`tree`、`subtree`、`select`、`sequence`、`branch`、`do`、`check`、`raise_event`、`ref`、`when`、`watch`（守卫）、`on`、事件 `BRANCH_FAILED`，以及 `set_reflex` 的参数 `ends`、`min_seconds`、`while_holds`、`reads`、`raises`。守卫写作 `set_reflex(name, condition, "stop")`，给模型的事件写作 `set_reflex(name, condition, "NAME")`，事件的处理写作 `set_reflex(name, "EVENT", program)`。学到的 reactive 条目就是设置其节点的 `set_reflex` 那几行。
- 你发起的对话不再隔离：agent 的程序以你的身份在你的电脑上运行。它们能读你的文件，超出自己文件夹的事按你的审批处理：`approvals.programs`（`never`、`ask_each`、默认 `ask_once_session`、`allow`）和 `approvals.rules`（针对 `command`、`network`、`write` 的 `{level, action, match}`）决定程序能否运行命令、访问网络、在别处写文件；打开凭据文件和在别处删除永远等你点头。没有人可问时，需要询问的级别会拒绝，并告诉程序原因。隔离保持原样，作为评测的设置：实验仍是 `runtime.isolation = "auto"`。 程序可以用 `fetch(url)` 读网页、用 `search(query)` 搜索（`web` skill，app 的对话默认启用；搜索需要 `runtime.search`，即 OpenRouter 上一个带联网搜索插件的模型）。
- 程序用 `at_priority(n)` 在反射中间取得自己的位置：从这个调用到程序结束，它以优先级 n 持有环境。优先级为 n 或更高的反射仍然能从它手里接管环境；低于它的等待，程序结束后重新判断，每个被挡住的反射会告知模型一次。`uninterruptible()` 已移除：它把所有反射都挡在外面，包括那些应对与程序无关的危险的反射。确实不能被任何东西打断的程序，用一个高于最高反射的数调用 `at_priority`。
- 反应在开始时就告诉模型。规则的程序（优先级更高的单元）从一次正在进行的调用手里接管环境时，模型会立即得知，和每个到达它的事件一样：哪条规则接管了环境、从哪个程序手里、以及当时的状态；等待结束，正在进行的模型调用被重新发起。被打断的调用在当前位置以事件 `PREEMPTED` 结束，并带着它已经做了的事，接下来做什么由模型决定。接管环境的单元持有环境直到自己结束：模型在此期间启动的东西排在它之后，等它结束再继续。 不再兼容的部分：被打断的调用不再自动重新启动。需要时用 `spawn(fn, restart=True)` 要求（默认值原来是 `restart=True`，现在是 `restart=False`）；调用被打断的程序会以 `PREEMPTED` 结束，除非有 handler 处理它（`on("PREEMPTED", ...)`）。`preempted` 记录还会写出规则、单元和执行的名字。
- 规则可以组织成一棵树，和游戏角色的行为树一样：`tree(root)`，节点有 `select`、`sequence`、`branch`、`do`、`check`、`raise_event` 以及 `ref`/`subtree`。节点的位置就是它的优先级；放在树的某一部分之上的条件对它下面的一切都成立；用 `subtree` 命名的部分可以在任意多处使用，只需在一处修改。树自己运行：被接管的部分会被结束，树再次被判断时回到它；树自己的程序结束时只做记录，不引起对模型的调用；当某个叶子的程序失败而树里没有别的部分接手时，模型会被告知（事件 `BRANCH_FAILED`）。`rules_set()` 显示各棵树和正在运行的分支，`clear_rules(name)` 移除一棵树。用 `rule`、`when`、`watch` 设置的规则和以前一样，与树并存。
- 反射的条件偶尔一次被强制中止（超过预算的四倍），不再让树失去这个节点：节点保持原来的结果，下一个周期再判断，连续三次才算故障。此前机器卡顿 20 毫秒就会立刻移除节点。
- 学习相关的提示词与调用用词一致：学习目标、库的说明和反思提示词原先把同一个东西叫作 reactive rule，现在统一称 reflex。
- 设置自己行动的规则的调用改为 `set_reflex(name, when, do=None, ...)`；`reflexes()` 列出它们，`drop_reflex(names=None)` 移除它们。它们取代 `rule`、`rules_set` 和 `clear_rules`：调用旧名字的程序和库条目需要改名（名字在最前，条件是 `when`，程序是 `do`）。 环境如果能把一个调用正在做的事保持住、之后让它继续，就在 worker 的 profile 里声明 `"pauses": True` 并提供 `pause` 和 `resume`。在这样的环境里，优先级高的单元不再结束它所接管的调用：该调用被暂停，高优先级单元行动，等它结束后调用接着进行，仍在同一个程序里，也不询问模型。trace 记录 `call_paused` 和 `call_resumed`。不能暂停的环境行为不变（调用以 PREEMPTED 结束）。 反射的程序正常结束时只记录、不再唤醒模型；失败时仍会告知。学到的 reactive 条目在加载时除了反射也可以设置树；条目里 lambda 的函数体和函数一样算作之后才运行的代码：像 `set_reflex("low", lambda view: view["facts"].get("low"), refill)` 这样的条目现在可以加载，以前会被拒绝。
- `answer=$(harness run "task" -p)` 会在终端里询问在哪里工作，不再报错：回答进管道，问题走 stderr； 没有终端时，给人看的错误只有一行，只有程序读取时才输出 JSON。
- 为其他 Harness 版本制作的包不再让所有对话失败：session host 会跳过它，`harness doctor` 和需要它的任务会写明是哪个包，并提示运行 `harness install --update`。
- 模型可以读取正在运行的单元到目前为止打印的内容：用单元的名字调用 `output_of(unit)`（或对 `entries()` 给出的句柄调用 `.output()`），得到最后的若干字符（默认 2000，最多 4000），并且不会从单元的结果里取走它们。一次等待结束时，每个正在运行的程序都会列出它上一次打印是多久以前；核心提示词现在说明，留下仍在运行的工作由模型自己看管：继续等待之前先检查，没有按预期进行时就取消。隔离工作区里的程序仍然只在结束时给出它的输出。
- 核心提示词在"怎么造、怎么测"的原则旁边加了一条关于时间的原则：你的回复要几秒，程序在下一步才响应，反射立刻响应；开始一件事之前，先说清可能发生哪些需要更快响应的事，并在去到它可能发生的地方之前把反射设好。 学习环境的运行，其指令不再规定怎么学。它只说明：这是练习、有多少实时时间、库和环境保留的东西就是任务运行开局拥有的全部、什么算学会、提交的代码如何被采纳。原来的六个步骤删除；每个程序之后的"Next: ……"提示和库清单里的"先用这些"也删除，那里只告诉模型库里有什么、什么还在等待。
- 终端聊天里，带默认值的输入框（设置项、项目文件夹）和取消启动后保留在输入框里的消息，都从末尾接着输入；新对话在选择环境时取消或启动失败后， 后续消息不再发给已结束的对话。拒绝理由留空按 Enter 会直接拒绝，Ctrl+O 详情里的程序输出保持分行， models.json 存坏后 `/models` 仍能打开它进行修改。
- 对话会一直继续，直到你结束它。agent 的回答（一条纯文本回复）结束的是它的这一轮，不是对话：下一条消息发给同一个对话，它保留自己的消息、程序的变量、规则、facts 和环境。agent 留下仍在运行的东西在回答之后继续运行，某个单元结束或有事件到达时，不需要消息就开始它的下一轮。模型调用次数和时间是一轮的上限，随下一轮重新开始；达到上限、出错或被取消（`/cancel`）的一轮带着这个原因结束，对话继续等待；费用按整个对话统计。每一轮以一条 `turn_result` 记录结束。`/clear` 是 `/new` 的另一个名字。session 随进行随时写到磁盘上（trace 旁边的 `conversation.json`），已经结束的 session 用一个新的 kernel 在它自己的 session id 里继续：`harness --continue`、`harness --resume ID`、`harness run --continue | --session ID "task"`、`harness sessions resume ID`、`/resume`、`Host.resume_session()`；旧进程里的东西（变量、规则、正在运行的程序）没有了，agent 会被告知。一轮结束的子 agent 可以再收到消息（`send_agent`），并带着它的历史继续。工作区被别的对话需要的对话会被暂存，它的下一条消息让它继续。没有用户的运行同样保留它的对话：`harness program CONFIG --continue EPISODE --message "..."` 让该目录里的 episode 在它自己的 session 里、对着正在运行的 worker 再走一轮。 不再兼容的部分：提示词不再教 `<finish>`；`<finish>` 和 `finish()` 仍被接受，含义与纯文本回答相同。在没有用户的运行（benchmark）里，纯文本回复现在作为回答结束这次运行，不再被当作格式错误退回。原来在回答之后等待 `FINISHED` 的前端，改为等待 `turn_result` 记录（之后的状态是 `IDLE`，它的 `reason` 说明这一轮怎样结束）；`harness run "task"` 和 MCP server 的 `run_task` 仍然在这一轮之后结束它们启动的 session。子 agent 的报告不再有 `question`，也没有 `asks` 状态：它问的问题就是它的回答。ACP 的 `session/cancel` 结束这一轮并保留对话。agent package（`harness agent`）交出的任务随它的这一轮结束，所以它提的问题会作为任务的回答返回。在 `summary.json` 里，在两轮之间被关闭的对话保留最后一轮的状态；`closed` 表示一轮被中途打断。评测结果仍在对话结束时读取，因为 worker 只评一次。kernel 死掉会结束对话；用 `--resume` 继续它。终端对话里的 Esc 仍然是暂停。
- 程序可以一直持有环境：调用 `uninterruptible()` 之后，直到它结束，不管优先级多少，任何规则的程序和其他单元都不会从它手里接管环境。期间条件成立的规则不会行动；程序结束后重新判断，条件仍然成立才行动，模型会被告知一次该规则被挡住（事件 `HELD_BACK`）。取消这个程序、它的调用到时限、结束执行的规则以及 episode 结束，仍然会结束它。`rules_set()` 按优先级从高到低列出现有的规则及其优先级。数字优先级不变。
- 一次运行现在由一个模型和它启动的单元组成。模型写的每个程序都作为一个单元与其他单元并排运行，各有自己的输出和结果：模型的这一轮立刻回来（程序在 `runtime.turn_grace_seconds`（默认 2 秒）内结束时带着结果，否则程序仍在运行），模型可以再启动一个程序、取消一个，或者回复 `<wait>`，直到某个单元结束、有消息或事件到达、或时间到（`runtime.longest_wait_seconds`）。规则是一个条件、一个优先级和一个程序：`rule(begins, program, ends=..., priority=...)` 在条件变为成立时把程序作为单元启动；`facts` 是程序和规则条件共享的命名值存储。优先级高的单元从优先级低的单元手里接管环境，低优先级的那次调用之后被重新启动。子 agent 结束时会唤醒启动它的模型。 不再兼容的部分：程序运行期间的前瞻（`<assume>`）、`watch(every=秒数)`、反射规则（`reflex`、`remove_reflex`、命名优先级）和 `USER_MESSAGE` 事件已移除；`runtime.think_while_acting`、`model.think_while_acting` 和 `--think` 仍被接受，但不起作用。worker 的 profile 用 `max_hz` 和 `step_seconds` 说明它如何被驱动，不再用 `clock`（旧的 `clock` 仍可读取）；没有东西运行时每个周期也需要命令的环境，现在需要一条按时间判断的规则。暂停会停下每个单元，直到对话继续。trace 去掉了 `ahead`、`side_program`、`side_program_end` 和 `program_stopped`，新增 `unit_end`、`wait`、`wait_end`、`rule`、`fact` 和 `preempted`。
- worker 自己的方法可以有名为 `name` 的参数：直接调用它或通过挂载的环境调用它，不再报错 "got multiple values for argument 'name'"。
- 核心提示词说明了工作方式：为一个东西需要起作用的那些情况而做；在失败代价高的地方运行它之前，列出它的假设；对不确定又要紧的假设，用能证明它错的最小测试去验证；失败之后，修复对这一类情况负责的部分，并在别处寻找同样的缺陷。

## 0.81.2

不再显示花费，也不再按花费设上限。只有 OpenRouter 会报告一次调用的花费，其他 provider 一律显示 $0，金额上限也只在 OpenRouter 上生效。终端对话的状态栏、`/sessions` 和 `harness sessions`（花费一列现在只统计模型调用次数）、时间线的用量行和子 agent 报告都不再显示金额。设置里去掉了 `limits.max_cost_usd`（已保存的值被忽略，更新它会被拒绝），session host 启动的对话不再带花费预算：assistant 默认的 $5 上限已去掉，对话仍受模型调用次数和分钟数限制。trace 和 summary 仍记录 `cost_usd`；实验的 `[budget] max_cost_usd`、host API 的 `budget.max_cost_usd` 和评测报告不变。App 去掉了花费显示、设置和日历任务里的花费字段，以及 TapTab 的每日和每次执行花费上限（app 0.9.2）。检查：新增的 `tests/test_cost_hidden.py`（时间线文本、会话单元格、状态栏、设置项）和 app 的 `tests/test_no_cost_limit.py`（超过原每日预算后后台任务仍会启动，预算只含调用次数和秒数）在 0.81.1 上失败、改后通过；0.81.1 的状态栏在一次回复和一次子 agent 报告后显示 `$0.2842`。回复显示、终端详情、CLI、packages、模型署名、环境选择和首次使用的专项测试通过；app 的设置测试通过。App 和终端对话没有做实机操作。没有跑全量测试。

## 0.81.1

新安装的 Harness 会自动安装任务所需环境的包。以前在没装任何环境包时，`harness run "..." --folder .` 和 `--workspace project` 会以 "no installed package provides workspace" 结束，新对话也只提供“不使用环境”：bench、skill 和服务会在首次使用时安装，但环境只在已安装的包里找。现在包在清单里声明它的 host 提供的环境（`[provides]` 下的 `workspaces`；workspace 0.2.1：project；computer 0.7.3：desktop、browser、apps、display），registry 的索引带上这些信息，会话宿主按 `packages.auto_install` 的设置安装被点名或被选中的环境所在的包；只给一个目录就表示 project。在装上第一个环境包之前，新对话的选择里会列出 registry 中的环境。已验证：回归测试在 0.81.0 上失败、在本次改动上通过；从 wheel 装进全新环境、数据目录为空时，只给目录的任务自动安装了 `workspace` 并完成。未跑全量测试。

## 0.80.2（尚未发布）

终端对话在对话打开时（启动时和 `/new` 之后）、输入第一条消息之前就询问在哪里工作；高亮上一次的选择，回车即确认。0.80.0 里这个询问要等第一条消息发出后才打开，而发送消息的那次回车会立刻确认高亮的选项，所以看不到选择。开场的选择被关掉后、消息发出时仍会打开的选择，在打开后的 0.6 秒内不接受回车。第一条消息之前，状态栏显示已选的环境。不用环境的对话不再打印评测器一行；browser 包可以和 computer 0.7 一起安装（browser 0.5.1）。检查：环境选择的 15 项专项测试通过，其中一项通过管道送入残留的回车；终端对话本身没有做实机操作。

## 0.80.1（尚未发布）

普通对话回答只显示一次。对应的 `agent_message` 通知现在标明已有的模型回答，共享 transcript 只展示原回答，原始 trace 和收件箱仍保留通知。独立消息、不同轮次的相同回答，以及模型和程序的结束输出保持正常。专项回归贯通运行时事件、终端渲染和 trace 回放，修复前复现重复，修复后覆盖上述边界；未运行全量测试或真实模型评测。

## 0.80.0（尚未发布）

对话的环境不再由一项保存的设置决定，观测也不再是每种环境固定的一套。

- **每个对话选择在哪里工作。** 选项来自已安装的包：不用环境（只对话：没有工作进程，没有画面）、项目文件夹、后台浏览器、后台应用、你的桌面、独立显示环境。`session.environment` 可取 `ask`（默认：每个新对话都问，高亮上一次的选择）、`last` 或某一种环境。`computer.mode` 现在是首先高亮的电脑环境，已保存的值继续生效。终端有开场选择和 `/environment`，app 的输入框多了两个选项，命令行接受 `--workspace none|project|...`，Python 接受 `workspace="none"`。没有人可问而设置为 `ask` 时，任务不会启动，错误信息会指出该用哪个参数。
- **一个 agent 在需要时取用别的环境。** `use_environment(kind, why)` 把它接入同一个对话，`release_environment(kind)` 归还；它的调用带环境名（`desktop.click(...)`、`project.run_command(...)`、`browser.read_page()`）。`environments.attach` 对许可分级（`never`、`ask_each`、`ask_once_session`、`allow`，默认 `ask_once_session`），可按环境设规则。询问里显示模型给出的理由。`physical.level = "allow"` 时不询问；`never` 仍然拒绝；没有人可问而级别要求询问时，拒绝并说明原因。每次取用及其理由都出现在对话、时间轴和 trace 里。真实鼠标键盘仍受真实键鼠策略约束。
- **子 agent 默认关闭。** 用 `session.agents`、`--agents`、`/agents`、app 里的开关或 `runtime={"agents": True}` 打开，或者 agent 用 `request_agents(why)` 提出、你同意后打开。
- **模型需要时才看。** 每一轮都是文本。`look()` 把画面连同该程序的结果放进下一轮，`watch()` 让每个程序（或每隔几秒）都带上画面直到 `unwatch()`，一张图默认只保留一次回复，除非模型保留或钉住它。声明了 `runtime.cameras` 的配置保持原有的持续画面：解析后的评测 agent 在机器人、桌面和游戏三张表上与 0.79.2 逐字节一致，机器人相关的包没有改动。
- **不能读图的模型。** 模型条目记录这一点（provider 目录给出时采用，可修改）。这样的模型不会收到图；`model.vision` 指定为它描述画面的模型；选择环境时，有屏幕的环境旁边会注明。
- **验证器**拿到状态、环境报告的元素或页面文本，以及画面。

在 Windows、Python 3.14 上检查：针对改动契约的 75 项专项测试通过（环境选择 13、取用环境与子 agent 22、画面与模型标记 17、首次选择 14、工作区提供方 7、模型归属 2）；文档类型检查、构建（121 页）和体积预算通过。用 DeepSeek V4.1 Flash 经 Python 接口和命令行跑了真实任务：不用环境时 0 个工作进程、0 张图，1 次模型调用作答；项目任务修改样式表后带理由询问一次取用后台浏览器，同意后在同一对话里完成（26 次模型调用，3 张图，全部来自它自己的查看）；拒绝后不用浏览器继续完成（12 次调用，0 张图）；桌面任务从窗口元素读出表格单元格（1745），3 次调用、1 张图（来自它自己的查看）；把模型标记为不能读图后，项目任务 0 张图完成，桌面上查看也发送 0 张图，环境选择里显示了说明。应用端只跑了一次不用环境；应用里的取用询问和终端对话的界面没有做实机操作。没有做新旧对比实验：默认行为遵循"由模型决定何时看"的设计决定。未运行完整测试套件。
## 0.79.2（尚未发布）

Windows 终端聊天在窗口宽度改变后，先根据控制台的折行结果修正光标位置，再清理或刷新输入区，避免反复缩窄和拉宽后分隔线残留、堆积。修复保留原有布局和聊天记录，不清空整个可见区域。回归使用 Windows ConPTY 中的真实 Chat 界面，覆盖输入草稿、聊天记录保留、高度变化和快速连续缩放，无需模型调用。

## 0.79.1（尚未发布）

新客户端不再把新任务静默交给运行不同代码的忙碌宿主。已有会话仍可查看和结束；旧宿主空闲后会被替换，启动锁内发现的宿主也会核对版本，避免升级后绕过首次选择。Ctrl+O 改为打开临时程序详情视图，再按 Ctrl+O 或 Esc 返回折叠聊天，不再把展开内容永久留在终端历史中。正在运行的程序详情持续刷新，查看期间的新聊天输出会保留并在返回后显示。

## 0.79.0（尚未发布）

Computer 0.6.0 在首次涉及时要求明确选择工作方式、真实键鼠权限、其他窗口信息和屏幕录像。TUI 与交互式 run 命令在启动任务前询问，仅保存明确回答；取消则不启动任务。已有配置和本次任务显式参数继续生效。非交互客户端收到结构化 `choice_required` 响应，子任务申请工作区也检查相同选择。项目目录任务和按需自动安装策略不变。专项检查覆盖未选及无效值、取消、持久化、任务参数覆盖、HTTP 传输和子任务申请。

## 0.78.3（尚未发布）

运行 `harness` 或 `harness chat` 现在会打开新的终端 UI 对话，而不是可选 agent 包的纯文本提示符。第一条消息通过现有宿主启动任务，保留任务选项和附件；打开并关闭空白聊天不会启动任务。专项回归检查复现了原有入口错误，并覆盖两个命令、首条消息选项、模型选择、正常退出和输入输出重定向。

## 0.78.2（尚未发布）

安装新包时，先启用已安装包的模块，再加载其 host 扩展。任务宿主先解析数据目录的实际路径，再创建运行路径，覆盖 macOS 临时目录和符号链接。Computer 0.5.25 不再请求已移除的可选 `chat` 技能，浏览器和桌面任务无需应用前端即可完成配置。新增回归检查在修复前复现了安装、路径和技能错误；macOS 上的 45 项相关检查现已通过。在源码目录外安装 wheel 后，使用 DeepSeek V4.1 Flash 验证了包安装、真实浏览器任务，以及交互聊天中的项目修复。此次本地验证使用本机包仓库，公开仓库尚未更新。未运行全量测试。

终端恢复检查忽略 Darwin 内核自动管理的 `PENDIN` 标记；仅用标准库切换原始输入模式再恢复，也会产生该标记。所有可配置的终端属性仍会逐项比较。

## 0.78.1（尚未发布）

OpenRouter 模型请求现在通过 `HTTP-Referer: https://harness.lmms-lab.com/` 和 `X-OpenRouter-Title: the-harness` 标识应用归属。流式、非流式请求均携带这两个头，覆盖显式 OpenRouter 中转及直连官方域名的兼容客户端；其他提供商保持原有请求头。HTTP 接收端专项检查覆盖取消路径与提供商边界；从独立环境安装 wheel 后，使用 DeepSeek V4.1 Flash 完成两次真实调用，验证实际出站头和成功响应。未运行全量测试。

## 0.78.0（尚未发布）

安装 core 不预选外部产品；任务所需包仍默认自动安装。用户显式配置的 MCP 可通过 stdio 或 HTTP 使用，无需 app 或持久 agent。自定义连接在派发前复核当前授权，排队期间的撤权也对运行中任务生效。任务保留完整 MCP 结果，串行化共享资源，拒绝过期派发并记录迟到回执。MCP 任务入口接受已安装的 workspace 类型、显式目录和任务预算。传输、包管理及任务入口的专项检查覆盖这些契约；真实任务验收在 PR 交付前单独记录。

`harness --version` 输出已安装的 core 版本并退出。

## 0.77.0（尚未发布）

可选前端命令由包提供，core CLI 保持独立。包通过 SDK 调用 core，源码和归档采用明确边界。包管理、workspace 和 agent 专项检查已通过；正式发布仍待确认。

在 macOS 上，`pid_alive` 不再把已经退出、但父进程还没回收的进程（僵尸进程）算作在运行：macOS 没有 `/proc`，现在用 `sysctl` 读取进程状态。运行存活判断、computer 的协调和虚拟机，以及启动锁都依赖它。
