# UI v1 执行状态

日期：2026-10-08。

## 当前结论

- Overall：UI-G0–UI-G4 本地验收 PASS；UI-G5 仅剩外部设备条件（`ISS-0138` `BLOCKED_EXTERNAL`）。
- UI-G0：PASS（分册、来源审计、设计/字段映射已落盘）。
- UI-G1：PASS（认证、项目隔离、快照/游标、CAS、幂等、审计与重连合同测试通过）。
- UI-G2：本地自动化 PASS（电脑/手机 Web 仿真、真实 PTY、resize、中文、无色和退出恢复；真实 Chromium 回归覆盖快捷导航、两级导航分组展开、精确名定位、项目总览资源、Debug 检查器、手机资源展开与新增可访问性断言）。物理设备仍未验。
- UI-G3：PASS（项目/任务/Session/优先级/Issue/Review/高风险授权的真实事务命令与权限拒绝测试通过）。
- UI-G4：本地自动化 PASS（证据齐备）。Frontier CONSULT/DELEGATE（Codex 与 DSH Child、硬预算网关计量器、Parent Review 合并）、A2CM 候选审查、只读证据链、网关与 Strata 双源资源、两个不同角色（`dev.pm`/`dev.engineer`）的真实群聊回复及 Session/Task/usage 追溯、真实 Chromium E2E 均已通过。未验证：systemd 部署态与物理设备仍属外部条件，见 UI-G5。
- UI-G5：本地可完成部分全部通过（真实 Chromium 业务链路、桌面/移动仿真、真实 PTY）；**唯一未满足要素是外部物理设备**——物理手机浏览器与屏幕阅读器。该外部条件已按 `BLOCKED_EXTERNAL`（hard）记录为 `ISS-0138`，不伪造 PASS。

## 本轮已实现

- 项目总览增加待处理动作入口、按 Task State 分组的任务流、资源摘要和最近事件时间线。
- 任务/Issue/Session 等检查器改为产品语义字段；基础设施原始字段仅在显式 Debug Mode 展开，并保持敏感信息脱敏。
- Task 投影补充同项目依赖及依赖状态；`NONE` 统一显示为“资源状态未确认”，不再伪装为空闲或未分配。
- 群聊侧栏在电脑端显示角色与 Strata 资源；移动端使用可展开的角色/资源详情区域。
- 增加 `Ctrl/Cmd+K` 快速导航，仅允许安全的只读页面跳转，不绕过任何授权动作。
- TUI 资源和 Slot 显示沿用“未确认/未知”语义。
- Strata 只读资源适配器接通 `/v1/models`、`/slots`、`/metrics`，分开呈现原生 Slot、队列、运行请求与 slot 外请求；实现部分数据降级、失败及 stale cache。
- 项目角色回复改为经 CCR `router-managed` 路由；Systemd 通过本地 `/etc/mrlc/console.env` 注入 CCR/可选 Strata 凭据，不把密钥放入仓库。
- 核对 `~/Qwen/tools/strata` 后决定不内嵌该独立运行时，只维护 MRLC 的 API 适配器。
- 端点去硬编码：新增 `infra/endpoints.py` 统一解析 `MRLC_STRATA_URL`/`MRLC_CCR_BASE_URL`（默认回环），`infra/console_resources.py`、`runtime/conversation.py`、`scripts/verify_runtime.py`、`verify_a2cm.py`、`verify_provider.py`、`final_acceptance.py` 全部改用该解析层，源码中不再出现站点 LAN 地址；`tests/contract/infra/test_endpoints.py` 增加跨源扫描守卫。
- Strata 凭据引用改为无条件 `api_key_env="MRLC_STRATA_API_KEY"`，缺凭据时明确失败而非匿名探测；`/api/resources` 在真实凭据下返回 `ONLINE` 与原生槽位实测值。

## 本轮验证

- `node --check ui/console/web/app.js`：通过。
- `python3 -m compileall -q infra ui`：通过。
- 控制面、群聊、资源、操作和三端测试：最新定向回归 `36 passed, 1 skipped`；真实 Chromium 场景 `MRLC_UI_BROWSER_TESTS=1` → `4 passed`；全量根测试 `295 passed, 1 skipped`（含新增 `tests/contract/infra/test_endpoints.py` 11 项）。
- 2026-10-08 真实 Strata 只读探测确认模型 `qwen3.8-flash-next-iq3_s`；实时 `/metrics` 曾观测 `generating / running=1 / outside_slots=1`，后续观测到 `idle / running=0`。这是服务遥测活性证据，不代表完整 MRLC→CCR→Strata 用户消息 E2E。
- `git diff --check`：通过。
- 浏览器真实业务链路仍需在具备 Playwright 与测试服务的环境中运行；现有自动化证据不覆盖真实 Strata 占用、跨模块真实 Provider 回复、Frontier Child/Review、物理手机和屏幕阅读器。

## 未完成与边界

- 2026-10-09 复核更正：Strata 现监听 `0.0.0.0:18203` 且 `/health` 返回 `api_key:true`，`/v1/models`、`/slots`、`/metrics` 匿名请求均为 `401`，原“无认证暴露”风险已由 Strata 侧启用 Key 消除（`ISS-0142` RESOLVED）。此前采集失败的真实原因是 MRLC 源码硬编码 `192.168.50.2`：该地址来自已拆除的台式机—笔记本直连以太网，本机现无 `192.168.50.x` 网段，见 `ISS-0143`、DEC-0143。
- 2026-10-10 凭据修复：新增 `infra/credentials.py`，控制台启动时从服务账户私有文件 `~/.config/mrlc/credentials.env`（0600、键白名单、环境变量优先）补齐 `CCR_API_KEY`/`MRLC_STRATA_API_KEY`/端点（DEC-0149 supersede DEC-0145，ISS-0143–0145 RESOLVED）。systemd 服务自动重启后，部署态 `/api/resources` 返回 Strata `ONLINE`、原生槽位 `0/2`，Frontier CONSULT 能力 `available=true`；临时实例群聊经 CCR 得到 `COMPLETED` 回复（`usage_total=309`）。
- 2026-10-09 已在临时库、临时端口 `8791` 的独立控制台进程上用真实凭据验证链路：`/api/resources` 返回 Strata `ONLINE`、模型 `qwen3.8-flash-next-iq3_s`、原生槽位 `occupied=0 capacity=2 queued=0 running=0 outside_slots=0 state=idle`；`/api/commands` 发送“调度器的 slot 容量现在是多少？”经 CCR 得 `dev.infra` 分派、`COMPLETED`、`model=qwen3.8-flash-next-iq3_s`、`usage_total=472`，回复明确声明只读咨询无实时查询权限。该证据来自代理启动的临时进程，**不等于** systemd 部署态验收，UI-028 的“两个不同模块角色真实回复可追溯”仍未完成。
- 两个真实模块完整 Runtime → Session → Task → Invocation → Reply 及跨模块 Delegation 尚无生产 Provider 证据；Frontier CONSULT/DELEGATE、A2CM 候选提升、Evidence Graph、完整 Debug Trace、Operations Runbook 仍未全部实现。
- Frontier CONSULT/DELEGATE、A2CM 候选提升、Evidence Graph 已实现并有真实链路证据；完整 Debug Trace、Command Palette 的业务动作、以及完整 Operations Runbook 仍未全部实现。
- `feat/epic-0-infra-foundation` 是当前用户批准的功能分支；本阶段 Strata/CCR 适配变更尚未提交。

- 2026-10-11 群聊双角色真实链路：受管理角色对齐参考 Profile（`dev.pm`/`dev.engineer`），两个角色分别经真实 CCR 回复，路由理由、Session、Task 与 usage 均可追溯（DEC-0165，证据 `completion-evidence/e2e/ui/conversation-live-20261011.json`）。角色回复限定 200 字以内，避免 `finish_reason=length` 被误判为网关故障。
- 2026-10-11 控制台事实补全：`/api/resources` 新增只读网关字段（CCR `/health` + `/v1/models`，30 秒缓存），管理页展示真实 Frontier 预算/委派开关、Worker 类型与权限模式、命令能力清单，`admin` 与 `command_capabilities` 一并排除出 CAS 修订以免假冲突（DEC-0163、DEC-0164）。真实探测返回网关 `ONLINE`、`gateway_status=running`、17 个模型。Child Task 记录父任务血缘并在控制面输出 `parent_task`（DEC-0162）。本轮新增合同 18 项，全套 352 passed, 1 skipped，真实 Chromium E2E 7 passed。
- 2026-10-11 硬预算与证据链：DELEGATE 预算由 run 级 loopback 计量器在调用前拦截（402 `BUDGET_REJECTED`，不接触 Provider），计量器持有网关凭据而 Worker 只拿到计量器 URL；用量以网关实测为准，超限记录 `FRONTIER_DELEGATE_BUDGET_EXCEEDED`（DEC-0161）。真实 Codex→CCR 运行 3 次调用实测 81,817 输入/382 输出 token 并经 Parent Review 合并，1 token 预算在调用前被拒且无 Provider 流量。新增只读证据链视图，按 requirement→task→delegation→invocation→artifact→tests→review→commit 逐段读取已有记录，缺失环节显式标注 PENDING/MISSING/NOT_REACHED（DEC-0160）。本轮：新增合同 15 项，全套 347 passed, 1 skipped，真实 Chromium E2E 7 passed。
- 2026-10-10 Frontier DELEGATE：Web/TUI 经 R3 授权（绑定 actor/项目/父任务/revision，复述目标）创建 Child Session、Child Task、DelegationRelation 与 Return Contract；后台执行器在 `frontier/<request_id>` 独立 Worktree/Branch 中运行 Codex Worker，Parent 侧独立复跑验收命令后才进入 `WAIT_OWNER_REVIEW`，只有 Owner Review `ACCEPT` 才以 merge commit 并入项目 `main`，`REWORK` 不改动主线；重启中断记为 `UNKNOWN` 且不重跑。真实 Codex→CCR 验收见 `completion-evidence/e2e/frontier/frontier-delegate-live-20261010.json`（DEC-0155–0157）。DSH Child 已于托管路径复验通过（DEC-0159）。未验证：systemd 部署态开启委派、执行前 token 预算硬限制。
- 2026-10-10 Child 取消：`cancel_child` 对运行中 Child 返回 `CANCEL_REQUESTED` 并终止进程组，执行器确认 `CANCELLED`/`UNKNOWN` 后才显示终态（DEC-0158）。
- 2026-10-10 A2CM 候选 Primary 审查：Web/TUI 支持 PROMOTE/REJECT/DEFER，记录 Policy 版本、反证、不确定性（DEC-0154）。
- 2026-10-10 用量账本：群聊与 Frontier CONSULT 的每次网关调用都写入 `gateway_invocations`（成功为真实 token，失败/中断为 `UNKNOWN`），控制台“预算与用量”视图有统一数据源（ISS-0148 RESOLVED，DEC-0150）。
- 2026-10-11 G3 验收真实性：`verify_provider` 恢复精确 token 断言并把观测内容写入证据；`MRLC_VERIFY_MODEL_BINDING` 允许显式绑定可靠路由，默认仍 `router-managed`。现场实测 `router-managed` 当前全局路由（第三方 `kedaya.ai` 中继）在 `temperature=0` 下 12/12 截断，属外部上游缺陷，见 ISS-0167、DEC-0168。
- 2026-10-11 部署态进程落后：`mrlc-console.service` 运行进程早于网关目录/管理页/证据链提交，部署态 `/api/resources` 仍返回 `gateway=null`；新代码经同工作区临时实例（`gateway.status=ONLINE`、17 个模型）与真实 Chromium（7 passed）验证通过，部署态需 root 重启，见 ISS-0168、DEC-0169。

- 2026-10-11 群聊读法与导航（ISS-0173 / DEC-0173）：群聊改为“一轮 = 一条用户请求 + 系统同步 + 一条角色回复气泡”，展示层按 `turn_id` 折叠，角色气泡正文只取 `reply`，不再把用户 `content` 重复渲染；分派与委派进展是独立系统行并回帖到发起它的那一轮。交织对话按 `turn_complete`/`conversation_turns.phase` 判定可切割，先完整显示先开始的 turn，后一个 turn 延后并按原时间顺序补齐，所有行恰好渲染一次。左栏导航两级化：4 个置顶常驻项 + 4 个可折叠分组（一次只开一组、当前分组不可关闭）、项目上下文二级子导航，折叠状态只存 `localStorage`；投影新增 `messages[].turn_phase`。验证：`tests/e2e/orderTimeline.cjs`（块与委派断言）、`tests/e2e/consoleRows.cjs`（真实 `snapshot` 渲染行模型）、根测试 `373 passed, 1 skipped`、真实 Chromium 临时实例群聊 2 行且页面无 JS 错误（证据 `completion-evidence/e2e/ui/chat-timeline-20261011.json` 与两张截图）。未验证：systemd 部署态需 root 重启才加载本轮前端改动。

- 2026-10-11 产品线 Gate 据实重跑（DEC-0174）：`scripts/mrlc acceptance dev` 在真实 Git 隔离 Worktree 上跑全 13 场景并报 PASS（`frontier_delegate_worktree`、`async_text_conflict`、`semantic_conflict` 现要求真实 `commit`+`worktree` 产物，否则判 FAIL）；`acceptance a2cm` 带真实 Strata 多轮回忆与 Primary 提升 trace（`qwen3.8-flash-next-iq3_s`，`ACK`/`ORCHID-742`、`usage_total=266`、`PROMOTED`）；`acceptance control-plane` 聚合两条产品线并报 PASS。`verify_completion --refresh` 先按依赖顺序重导出全部 Gate 再重算 manifest sha256，消除 2026-10-08 的旧哈希；G11 为真实 1800 秒 `FULL_SOAK`。最终 `verify-completion` 报 `COMPLETE`（G0–G12 PASS）。

- 2026-10-11 左栏分组与可访问性（ISS-0175 / DEC-0176）：修复“分组标题点了没反应”——根因是默认视图 `projects` 属 `工作区`，`renderNavigation` 让“当前分区所在分组”无条件压过用户选择。现仅项目作用域分区（`项目工作`/`项目认知`）强制可达，用户显式选择优先（`requiredNavGroup()`/`effectiveNavGroup()`）。置顶控件从行按钮内移出为同级按钮（`.nav-group-row`），消除非法嵌套按钮对可访问名的污染。`#connection`/`#sync-time` 增补 `role="status"` 与 `aria-live="polite"`。验证：真实 Chromium 全流程通过（含新断言“图标按钮必有可访问名”）、`tests/e2e`+`tests/ui` 共 `10 passed`、根测试 `378 passed, 1 skipped`。

- 2026-10-11 G11 Soak 真实负载（ISS-0174 / DEC-0175）：G11 的 30 分钟 Soak 原为 `time.sleep` 空转，现改为 `InfraSoakWorkload` 真实经过 `create_project/session/task → transition_task ×3 → enqueue → dispatch(真实 Slot) → finish`，证据新增 `workload` 计数（`business_writes`/`events_appended`/`scheduler_cycles`），`validate_recovery_gate` 要求三项均为正，虚载 Soak 判 FAIL。根测试 `378 passed, 1 skipped`。

- 2026-10-12 分组切换后图标丢失（ISS-0177 / DEC-0178）：真实 Chromium 复现确认，展开/收起任意左栏分组后 `#navigation` 的 38 个 `svg.lucide` 全部变回未渲染的 `<i data-lucide>`（图标消失、文字左移、展开标题变白，被误读为“字体变化”）。根因是 `renderNavigation()` 重建左栏后未重跑 `lucide.createIcons()`，而分组切换只走 `renderNavigation()`。修复：在 `renderNavigation()` 末尾统一调用 `icons()`；新增 e2e 断言 `nav-icons-survive-toggle`。逐元素比对确认切换前后无任何 `font-size` 变化。验证：`tests/e2e/test_console_surfaces.py::test_web_browser_workflows` 通过、根测试 `380 passed, 1 skipped`。

## 历史与外部条件

- 当前根工作区无 `dev` 分支，沿用既有用户批准的功能分支，不创建或切换新分支。
- `ui/console/__init__.py` 是既有未跟踪导出文件，保留不改。
- 物理手机与屏幕阅读器属于独立外部验收条件，不以 Chromium 仿真或静态证据伪造 PASS。
