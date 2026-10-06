# Repository Guidelines

> **项目说明**：本文件是 `/home/samera2022/Projects/MRLC` 工作区所有 Agent 和开发者的强制性规范。执行任何操作前，先阅读本文件及目标子仓库适用的 `AGENTS.md`、`README.md`。

## 1. 项目定位

MRLC 是统一 Agent 平台的实施工作区，不再按旧的 Toolkit 四仓库叙事组织。规范基线是 `docs/prd/00_README.md` 至 `docs/prd/15_reference_configuration_and_api.md`；若旧设计、讨论记录或本文件与 PRD 冲突，以 PRD 为准。

最终架构是“三核、两线、一个网关”：

- **三核**：`Infra Core`、`Agent Runtime Core`、`Delegation Framework`。
- **两线**：`Dev Plugin`（软件工程开发）与 `A2CM Plugin`（长期认知）。
- **一个网关**：CCR / Model Gateway，负责 Provider、模型选择、故障切换、预算和远端高级模型连接。

核心边界：

- `Infra` 是 `History`、`Runtime State`、`Project Bank`、`Memory` 和事件的唯一正式真源。
- 只有一个正式 `Infra-Memory`；CCR/A2CM 的 Memory 仅作为迁移来源，不能形成第二套运行时真源。
- `Role`、`Capability`、`Model`、`Runtime/Harness` 必须解耦；不得按模型名或 Harness 写死角色。
- PM–Engineer 是 `Owner–Executor` 委派框架上的 Workflow Template，不是底层固定的两个 Agent 类。
- Dev 与 A2CM 通过 `Profile`、`Policy`、`Adapter` 装配，不得复制 Scheduler、Session、Child、Expert 或 Memory 等 Core 机制。
- Frontier 同时支持 `CONSULT` 与 `DELEGATE`；开关只授权 `DELEGATE`，每次调用仍必须显式选择模式。
- `DELEGATE` 必须创建受管理的 Child Session、任务所有权、隔离 Worktree/Branch 和 Return Contract，并经过 Parent Review；Child/Frontier 不得直接合并主线或写入最终 Belief。
- 176B 是主要高质量本地资源，27B 是廉价 Agent-as-a-Tool/Fast Cognition 资源；二者不得被固定绑定为 PM 或 Engineer。
- 初始共享算力池采用 `active capacity=2`；只有经过数据验证后才评估增加 Slot。

## 2. 工作区结构

```text
MRLC/
├─ Harness/
│  ├─ codex/                 # Codex Runtime/Adapter 来源
│  ├─ deepseek-harness/      # DSH Runtime/Adapter 来源
│  └─ agent-tools-mcp/       # Agent Tool/MCP 原型
├─ Router/
│  ├─ CLIProxyAPI/            # Go 模型代理/网关来源
│  └─ claude-code-router/     # CCR 模型网关来源
├─ docs/
│  ├─ prd/                   # 当前规范性 PRD，优先级最高
│  └─ instructions/          # 工作流等仓库规范
├─ pros_docs/                # 草稿、调研、会议记录和临时设计
├─ pros_scripts/              # 调试、迁移和实验脚本
├─ scripts/                  # 稳定的 CI/CD、构建和分发脚本
└─ refs/                     # 外部参考材料
```

这些子目录可能是独立 Git 仓库或迁移来源。开工前检查目标目录的分支、工作区状态、`AGENTS.md` 和 `README.md`，不要假设它们共享分支、语言或发布流程。

## 3. PRD 与文档规范

开始设计或实现前，至少阅读：

1. `docs/prd/00_README.md`：最终原则、规范优先级和不可回退决策；
2. `docs/prd/01_product_vision_and_architecture.md`：责任边界和总体架构；
3. `docs/prd/13_implementation_roadmap_and_acceptance.md`：实施顺序、退出条件和总验收；
4. `docs/prd/14_decision_traceability_matrix.md`：旧设计的保留、修改和废弃状态；
5. `docs/prd/15_reference_configuration_and_api.md`：目录、Profile、配置和 API 示例。

涉及具体模块时，再阅读对应分册 `02`–`12`。冲突按以下顺序处理：`00_README` 与 `14_decision_traceability_matrix`，主题分册的 `MUST/MUST NOT`，主题分册的 `SHOULD/SHOULD NOT`，最后才是旧 PRD 或讨论记录。

- `docs/prd/` 是当前架构和产品规范，不得把旧方案当作现行状态。
- 面向发布、经过整理审校的最终文档放在 `docs/`。
- 草稿、调研、临时设计和过程记录只能放在 `pros_docs/`。
- 稳定长期脚本放在 `scripts/`；一次性、实验性或调试脚本只能放在 `pros_scripts/`。
- 未经明确整理决策，不得把 `pros_docs/` 或 `pros_scripts/` 内容直接复制到正式目录。

## 4. 实施顺序与验收

按 PRD 的 Epic 顺序推进，不得跳过真源和契约：

1. `Epic 0`：完成 CCR/A2CM/DSH/Codex 考古、调用图、数据图、所有权矩阵、Golden Traces、Memory Bake-off Dataset 和风险登记。
2. `Epic 1`：先实现 Infra Foundation，包括 Identity、Event Envelope、Append-only Store、Session Registry、Artifact Metadata、权限、Snapshot/Replay。
3. `Epic 2`：迁移 CCR 的 History/Session/MCP/Skills/Worker Registry；迁移后 CCR 只保留 Model Gateway，旧 API 通过 Adapter 兼容。
4. `Epic 3`：建立唯一 Infra-Memory，完成 History/Memory/Retrieval/Evidence、迁移、Context Projection，并关闭旧写路径。
5. `Epic 4`：实现通用 Role/Capability/Profile、Task、Logical Session、DelegationRelation、Agent Tool 和 Worker Adapter Contract。
6. `Epic 5`：实现 `capacity=2`、双状态轴、Ready Queue、Cooperative Park、Reservation、Watchdog 和 Crash/Lease Recovery。
7. `Epic 6`–`Epic 8`：实现 Frontier 双模式、Dev Plugin、Project Bank/Event Contracts 和 Subagent/Worktree/Provenance 协调。
8. `Epic 9`–`Epic 10`：装配 A2CM Plugin、统一 UI、权限、预算、安全、审计、指标和恢复能力。

每个阶段都必须可运行、可观测、可回滚；优先 Adapter 兼容，再替换内部实现；避免长期双写。总验收至少要求：一个真实小项目从需求到交付全链路可追溯，关键状态可 Replay，Dev 与 A2CM 不重复实现 Core，危险动作需要用户确认，且故障恢复和回滚路径有证据。

## 5. 运行时和数据约束

- 区分 `Task State`、`Slot State` 和 `Session Lifecycle`，不得用单一混合状态字段替代。
- 区分 Raw History、Project Bank、Long-term Memory 和 Runtime Projection；“Memory fact”不是正式通用术语。
- `TURN_END`、`YIELD_POINT`、`TASK_COMPLETE` 语义不同；不得把 `TURN_END` 自动当作释放 Slot。
- Hard-blocking Parent 通常应 Park 并释放 Slot；Child 完成后先进入 Family Review Reservation，而不是直接回全局队尾。
- 并行写入必须使用独立 Worktree 和 Branch；无文本冲突不等于无 Semantic Conflict，必须检查 Change Intent。
- Project Bank 的正式决策不可静默编辑，只能由新的 `DEC` supersede；`ISS`、`DEC`、`CHG`、Commit、`PRG`、`LES` 之间必须可追溯。
- 一小时 PM fallback 只适用于可逆、可自动决定的低风险事项；危险或不可逆操作必须持续等待用户。
- 普通 Worker Tool Call 留在 Worker；只有跨角色或工作流事件才上交 Orchestrator。

参考 Profile、服务接口、`CONSULT`/`DELEGATE` 请求和 `READY_FOR_REVIEW` 事件以 `docs/prd/15_reference_configuration_and_api.md` 为准。

## 6. Git 工作流

完整规则见 `docs/instructions/git-workflow.md`：

- 从最新 `dev` 切出 `feat/*`、`fix/*`、`refactor/*`、`docs/*` 等功能分支；禁止直接在 `dev`、`main` 或 `master` 上开发。
- 若目标子仓库没有 `dev`，先确认其集成基线，不要自行假设。
- Commit 格式为 `<type>: <subject>`；`subject` 小写开头、不加句号、每段不超过 5 个单词，最多 3 段，段间使用 ` & `。
- 未经用户明确确认，禁止执行 `git commit`、`git push`、`git reset --hard`、`git clean -f`、`git branch -D` 或 tag 推送。
- 准备提交前必须列出变更文件、拟用 commit 消息和目标分支，等待用户确认。
- `dev` 合入功能分支使用普通 merge；发布时从 `dev` squash merge 到 `main`。

## 7. 子仓库开发与测试

先遵守目标仓库自身的 `AGENTS.md` 和 `README.md`。当前已知入口如下，不能用中间产物替代真实验收：

- **Codex**：使用 `just install`、`just codex`、`just test -p codex-tui`、`just fmt-check`；完整 Rust 测试使用 `just test`，不要直接调用 `cargo test`。
- **DeepSeek Harness**：使用 `pnpm install`、`make dev-web`、`pnpm test`、`pnpm test:coverage`、`pnpm lint`；相关 `packages/*/*/src` 的 CI 覆盖率要求逐文件 100%。
- **CLIProxyAPI**：使用 `go run ./cmd/server`、`go test ./...`、`go build -o cli-proxy-api ./cmd/server`；Go 修改后运行 `gofmt`。
- **Claude Code Router**：使用 `npm ci`、`npm run dev`、`npm test`、`npm run typecheck`、`npm run build:assets`；UI 修改还需相关 Playwright 测试。

验证应区分：代码存在、编译/单测通过、真实进程启动、交互式行为、认证端点和端到端产物；不得把较低层级证据表述为完整验收。

## 8. UI、配置与安全

- UI 布局、样式、交互或组件设计在修改代码前，必须先加载可用的设计审查/设计系统 skill；优先遵循 PRD 12 的统一 UI、权限、预算、调试和观测要求。
- 任何敏感信息只放在本地环境变量或被忽略的配置中；禁止提交 Token、凭据、`.env`、认证状态和 `Router/CLIProxyAPI/auths/` 内容。
- 新增配置必须明确 Owner、版本、默认值、兼容策略和回滚方式；不要引入第二个真源或永久兼容层。
- 不得为了方便验收而绕过权限、用户确认、审计、Parent Review 或安全回滚约束。
