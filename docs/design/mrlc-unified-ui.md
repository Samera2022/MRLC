# MRLC 统一控制台三端 UI 设计

> 文档状态：APPROVED BASELINE — 三端要求已纳入，尚未实现验收  
> 日期：2026-10-08  
> 适用范围：电脑 Web、手机 Web、交互式 TUI、统一控制面 API；CLI 保留用于自动化  
> 规范依据：`docs/prd_v2.0/09_ui_security_observability_ops.md`、`docs/prd_v2.0/06_runtime_delegation_scheduler.md`、`docs/prd_v2.0/11_master_execution_plan_and_gates.md`、`docs/prd_v1.0/12_ui_policy_security_observability_prd.md`  
> 本文性质：用户已批准的设计基线及三端补充规格，不代表 UI 已实现或验收通过。

用户于 2026-10-08 批准原方案，并追加手机端、电脑端、TUI 三种展示方式。本文件经整理成为正式设计入口；原草稿仅作为历史材料。新增三端约束优先于原方案的 Web-only 和移动端仅观察限制。整理决定见 DEC-0132；不修改既有验收证据或宣称新增界面已完成。

## 1. 设计结论摘要

MRLC 的 UI 应设计为一个**面向项目交付和长期认知任务的实时 Agent 控制台**，而不是聊天窗口、模型管理器或传统 CRUD 后台。

核心设计选择如下：

1. **电脑 Web、手机 Web、交互式 TUI 均为正式用户入口，CLI 单独保留用于自动化和恢复。**
2. **Project Workspace 是核心工作空间。** 用户首先看到项目、里程碑、任务、Logical Session、待决问题和交付状态，而不是 Provider 或模型列表。
3. **采用三栏“导航—工作区—检查器”结构。** 中央工作区展示任务和执行进度，右侧检查器承载细节、Trace、证据和授权上下文。
4. **默认使用产品语义，Debug Mode 才展示基础设施语义。** 默认显示“谁在做什么、为何等待、下一步是什么”；Provider、Harness、Event、Context Manifest、Fencing Token 等信息仅在 Debug Mode 展开。
5. **Task State、Session Lifecycle、Slot State 必须视觉上分离。** 不用一个颜色或一个“运行中”标签混合表达三条状态轴。
6. **ISS / WAIT_USER 是一级工作对象。** 所有需要用户回答的事项进入统一 Decision Inbox，危险事项没有自动倒计时。
7. **权限、预算和风险必须在动作发生前可见。** R3/R4 操作使用结构化确认，不允许用普通确认弹窗弱化风险。
8. **所有修改通过 Runtime/Policy/API。** UI 不直接写数据库，不提供隐藏的状态强制修改入口。
9. **界面采用“Calm Operations”设计语言。** 深色优先、低眩光、信息密度高但层级清晰，以青绿色表达健康和可执行状态，以琥珀和朱红表达等待与风险。
10. **实时更新采用 Snapshot + Event Stream。** 断线后先重新获取权威 Snapshot，再从 Event Cursor 补齐，不能仅依赖浏览器内存恢复状态。

## 2. 产品目标

### 2.1 用户必须在十秒内回答的问题

进入任意项目后，用户应能快速回答：

- 当前项目是否健康；
- 哪些任务正在推进、排队、阻塞或等待验收；
- PM、Engineer、A2CM、Child、Frontier 分别在做什么；
- 两个本地 Slot 当前被谁占用；
- 是否有需要用户立即回答的问题；
- 是否存在权限、预算、Provider、Worker 或恢复告警；
- 最近一次重要产物、测试、Review 和决策是什么；
- 当前是否可以安全离开，后台是否会继续执行。

### 2.2 主要用户任务

| 用户任务 | 目标交互成本 | 主入口 |
|---|---:|---|
| 查看项目当前状态 | 1 次进入 | Project Overview |
| 回答待决问题 | 2 次以内 | Decision Inbox |
| 查看任务为何阻塞 | 1 次选择 | Task Inspector |
| 查看谁占用 Slot | 1 次进入 | Scheduler |
| 查看 Child / Frontier 进度 | 1 次展开 | Delegation Map |
| Review Worker 结果 | 3 次以内 | Review Queue |
| 修改可授权优先级 | 3 次以内 | Scheduler Inspector |
| 追踪一次完整调用 | 2 次以内 | Debug Trace |
| 导出审计或证据 | 2 次以内 | Evidence & Audit |
| 运行备份/恢复演练 | 结构化确认后执行 | Operations |

### 2.3 非目标

- 不在 MRLC UI 中复制 Codex 或 DSH 的完整终端、编辑器和工具调用界面；需要时深链到 Worker UI。
- 不让用户手工选择每一次模型调用的具体模型；CCR 仍负责 Provider、模型选择和故障切换。
- 不把 Provider 排序、内部 Harness 细节或 Token 日志放在默认首页。
- 不把 A2CM 的长期主体状态简化为聊天历史。
- 不通过 UI 强行覆盖 Task version、Lease、fencing token 或 Event sequence。

## 3. 信息架构

### 3.1 全局层级

```text
MRLC
├── Home / Command Center
├── Projects
│   └── Project Workspace
│       ├── Overview
│       ├── Tasks
│       ├── Sessions
│       ├── Delegation
│       ├── Decisions
│       ├── Reviews
│       ├── Artifacts
│       ├── Memory / A2CM
│       ├── Evidence
│       └── Debug Trace
├── Scheduler
├── Frontier
├── Budgets & Usage
├── Observability
├── Operations
└── Administration
```

### 3.2 一级导航

一级导航保持两级层级，解决“入口太多”的问题：

- **置顶常驻可见**：项目群聊、总览、任务、待决策。
- **可折叠分组**（一次只展开一组，进入分区时自动展开其分组，当前分组的 Header 不可关闭）：
  - `项目工作`：项目角色、会话、调度、交付物；
  - `项目认知`：Memory、A2CM、Review、Frontier；
  - `工作区`：项目、证据链；
  - `运营与审计`：预算与用量、审计、Debug Trace、运维、管理。
- 折叠状态与置顶集合只存浏览器 `localStorage`（不是服务端状态、不是第二套权限）。

| 导航项 | 目的 | 默认可见性 |
|---|---|---|
| Project Conversation | 默认入口：项目群聊与负责角色回复 | 所有人 |
| Command / Overview | 跨项目健康度、待办和异常 | 所有人 |
| Tasks | 任务与依赖 | 所有人 |
| Decisions | 跨项目 WAIT_USER、ISS、审批 | 所有人，按项目隔离 |
| Scheduler | Queue、Slot、Lease、Park/Resume | Operator 及以上 |
| Frontier | CONSULT/DELEGATE 调用和 Child | 有权限角色 |
| Budget | Token、费用、并发、阈值 | Operator / Project Owner |
| Observe | 指标、告警、Trace、日志 | Operator / Debug 权限 |
| Operations | 备份、恢复、Runbook、迁移 | Admin / Operator |
| Admin | Profile、Role、Policy、权限引用 | Admin |

### 3.3 项目工作区二级导航

项目工作区使用水平页签，避免左栏同时承担全局和项目两套层级：

```text
Overview | Tasks | Sessions | Delegation | Decisions | Reviews | Artifacts | Memory | Evidence | Debug
```

其中 `Memory` 页签仅在项目启用 A2CM Profile 时出现；`Debug` 需要显式开启 Debug Mode。

## 4. 全局界面骨架

### 4.1 桌面布局

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ MRLC  / Project Atlas / Overview       LIVE ●   2 alerts   [⌘K]   User ▾    │
├──────────────┬────────────────────────────────────────────┬──────────────────┤
│ Command      │ Project Atlas                              │ Inspector        │
│ Projects     │ Milestone M4 · Delivery                    │ Selected object  │
│ Scheduler    │                                            │ state / owner    │
│ Frontier     │  ┌ Health ┐ ┌ Tasks ┐ ┌ Slots ┐ ┌ Budget┐ │ evidence / trace │
│ Decisions 3  │  └────────┘ └───────┘ └───────┘ └───────┘ │ actions          │
│ Budget       │                                            │                  │
│ Observe      │  Active work                               │                  │
│ Operations   │  ┌──────────────────────────────────────┐  │                  │
│              │  │ task graph / timeline / review queue │  │                  │
│              │  └──────────────────────────────────────┘  │                  │
├──────────────┴────────────────────────────────────────────┴──────────────────┤
│ Infra healthy · CCR healthy · Event cursor 18,203 · Last sync 1.2s          │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 4.2 栅格

- 全局导航：`224px`，紧凑模式 `72px`。
- 右侧检查器：默认 `360px`，可在 `320–520px` 范围调整。
- 中央工作区：最小 `640px`。
- 顶栏：`56px`；底部连接状态栏：`28px`。
- 主内容采用 12 列栅格，桌面间距基准为 `8px`。
- 所有数据表默认使用紧凑行高 `36px`，详情和 Review 使用舒适行高 `44px`。

### 4.3 右侧检查器

右侧检查器是统一细节面板，避免每次查看 Task、Session、ISS 或 Event 都跳转整页。

固定结构：

1. 对象名称和稳定 ID；
2. 主状态与次状态；
3. Owner、Profile、Runtime Adapter；
4. 原因、阻塞项、依赖；
5. 最近事件；
6. Artifact / Evidence / Trace 引用；
7. 可执行动作；
8. Debug Mode 下的原始字段。

检查器支持固定、复制稳定 ID、在独立页打开和生成可分享的项目内链接。

## 5. 核心页面设计

## 5.1 Command Center

Command Center 是跨项目态势页，不是营销首页。

### 页面内容

1. **System Pulse**：Infra、Runtime、CCR、Codex、DSH、A2CM、Artifact Store 的健康状态。
2. **Action Required**：WAIT_USER、R3/R4 授权、Review Queue、恢复失败。
3. **Active Projects**：项目健康度、当前 Milestone、完成比例、最新活动。
4. **Resource Strip**：本地 Slot、Frontier 并发、Provider UNKNOWN、Queue wait。
5. **Cost Strip**：今日使用量、项目预算、软阈值、硬阈值。
6. **Recent Incidents**：Critical/Warning 告警和 Runbook 状态。

### 线框

```text
┌ System Pulse ────────────────────────────────────────────────────────────────┐
│ Infra ●  Runtime ●  CCR ●  Codex ●  DSH ●  A2CM ●      Updated 1.2s ago    │
└──────────────────────────────────────────────────────────────────────────────┘
┌ Action Required ─────────────────────┐ ┌ Resources ─────────────────────────┐
│ 3 user decisions                    │ │ Local slots  2 / 2                 │
│ 2 reviews                           │ │ Frontier     1 / 4                 │
│ 1 critical provider reconciliation  │ │ Queue wait   42s p95               │
└──────────────────────────────────────┘ └─────────────────────────────────────┘
┌ Active Projects ─────────────────────────────────────────────────────────────┐
│ Atlas   M4 Delivery      RUNNING       8/12 tasks       1 blocked           │
│ A2CM    Belief Review    WAIT_USER     5 candidates     1 decision          │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 设计规则

- 首页最多展示一个主操作：`处理待办`。
- 健康状态不得只依赖颜色，必须同时包含图标和文字。
- 只有真实失败使用红色；等待用户使用琥珀色，排队使用蓝灰色。
- `COMPLETE` 必须来自权威 Gate 或 Task State，不由前端推断。

## 5.2 Project Overview

### 顶部项目条

显示：

- Project 名称、ID 和当前 Milestone；
- 产品线：Dev、A2CM 或 Mixed；
- Profile / Policy 版本；
- 项目健康状态；
- Frontier DELEGATE 项目级权限；
- 预算状态；
- 最近 Snapshot 和 Event Cursor。

### 主区块

1. **Now**：当前正在运行、等待和需 Review 的工作。
2. **Task Flow**：按依赖关系呈现的任务流。
3. **Logical Sessions**：PM、Engineer、A2CM、Child 的职责和生命周期。
4. **Decision & Review**：未决 ISS、Review、Rework。
5. **Delivery Evidence**：最新 CHG、Test、Commit、PRG、LES。
6. **Activity Timeline**：产品语义事件流。

### 任务流表现

默认使用分组列表而不是无限画布：

```text
Running
  TSK-104  Implement API adapter       Engineer     RUNNING       Slot A

Waiting
  TSK-105  Integration validation      QA           BLOCKED_CHILD Parent TSK-104

Review
  TSK-101  Provider fallback           PM           READY_REVIEW  3 artifacts

Queued
  TSK-109  Update runbook              Engineer     READY         Priority 40
```

用户切换到 `Dependency Graph` 后才显示 DAG。这样既保留复杂关系，又保证常规阅读效率。

## 5.3 Tasks

Tasks 页面提供 `Board`、`Table`、`Graph` 三种视图，共享同一筛选状态。

### Board

列按产品状态组织：

```text
Ready | Running | Blocked | Review | Accepted | Completed
```

`BLOCKED_CHILD`、`BLOCKED_USER`、`BLOCKED_RESOURCE`、`BLOCKED_ROLE` 作为 Blocked 列内的显式原因标签，不拆成大量列。

### Table

关键列：

- Task / stable ID；
- Kind；
- Owner Session；
- Task State；
- Slot State；
- Dependency；
- Risk；
- Priority；
- Updated；
- Evidence health。

### Task Inspector

```text
Task: Implement provider fallback
State: READY_FOR_REVIEW
Owner: Engineer / SES-0081
Slot: PARKED
Risk: R2

Objective
Acceptance contract
Dependencies
Delegation children
Artifacts and tests
Review history
Event timeline

[Accept] [Request rework] [Reject] [Open trace]
```

`Accept`、`Rework`、`Reject` 仅在当前用户拥有对应 Authority 且 Task 处于允许状态时展示。

## 5.4 Sessions

Sessions 页面强调 Logical Session，而不是模型实例。

每张 Session 卡片分三行显示：

1. **Identity**：Role、Profile、Session ID；
2. **Lifecycle**：ACTIVE / PARKED / ARCHIVED / FAILED；
3. **Resource**：Slot State、Worker Adapter、当前 Task。

示例：

```text
Engineer · Dev Profile v3                       SES-0081
Lifecycle ACTIVE        Slot ACTIVE             Codex
Working on TSK-104 · context 61% · lease 00:42
```

禁止将 `model_binding` 放在卡片标题中。具体 Provider/Model 仅在检查器 Debug 区域展示。

## 5.5 Scheduler

Scheduler 页面同时展示资源视角和任务视角。

### 上半区：资源池

```text
Local High-Quality Pool                 capacity 2
Slot A  ACTIVE    Engineer / TSK-104    lease 42s
Slot B  ACTIVE    A2CM Primary          lease 31s

Frontier API                            concurrency 1 / 4
Call F-88  CONSULT  Provider managed    elapsed 18s
```

### 下半区：Ready Queue

显示 score 的组成，但默认不显示复杂公式：

- Priority；
- Age；
- Interactive；
- Dependency；
- Family return credit；
- Estimated cost。

用户选择 `Why this order?` 后，右侧检查器解释调度原因。

### 手动调整

修改 Priority 时展示：

- 原值和新值；
- 影响的排队顺序；
- 风险等级；
- Authority；
- 审计记录说明。

不提供直接拖拽队列排序，因为拖拽无法准确表达 Policy、aging 和 dependency 约束。

## 5.6 Delegation & Frontier

### Delegation Map

以 Parent 为中心显示 Child 和 Frontier：

```text
TSK-100 Owner: PM
├── TSK-104 Engineer      HARD_BLOCKING   ACTIVE
├── TSK-106 QA            SOFT_BLOCKING   RETURNED → REVIEW
└── FRT-021 Frontier      CONSULT         COMPLETED → MODIFIED
```

### CONSULT 与 DELEGATE 的视觉差异

| 模式 | 视觉标识 | 文案 |
|---|---|---|
| CONSULT | 空心菱形、紫灰边框 | “建议已返回，Owner 仍负责” |
| DELEGATE | 实心分支节点、靛蓝边框 | “受管理 Child 正在执行” |

不得把 CONSULT 显示成任务所有权转移。

### 新建 Frontier 请求

采用三步侧边流程：

1. 选择 `CONSULT` 或 `DELEGATE`；
2. 确认 Context Manifest、预算、风险和最小披露范围；
3. Review 并提交。

选择 DELEGATE 时额外显示：

- Child Task；
- Return Contract；
- Worktree / Branch；
- Parent Reviewer；
- 最大递归深度；
- 取消语义。

## 5.7 Decision Inbox

Decision Inbox 聚合 ISS、WAIT_USER、R3/R4 授权和预算确认。

### 卡片信息

- 问题；
- 来源 Project / Task / Session；
- 为什么现在需要用户；
- 影响范围；
- 风险和可逆性；
- 选项及各自后果；
- 是否允许自动 fallback；
- Deadline 或“不会自动决定”；
- 相关 Evidence 和 DEC。

### 两种确认模式

#### 普通决策

适用于 R0–R2：

```text
Choose an option
( ) Continue with local fallback
( ) Wait for provider recovery
( ) Cancel task
[Confirm decision]
```

#### 高风险授权

适用于 R3/R4：

```text
Risk R4 · destructive / irreversible
Action: restore backup over target instance
Target: infra-prod-02
Environment: production
Rollback: unavailable after write begins

Type the target name to authorize:
[ infra-prod-02                         ]
[Authorize once]   [Cancel]
```

高风险确认不得使用预选项，不得通过按 Enter 意外提交。

## 5.8 Reviews

Review 页面统一 Parent Review、Dev 代码审查和 A2CM Promotion Review，但使用不同领域模板。

### 通用结构

- Objective 与 Acceptance Contract；
- Return Package；
- Evidence completeness；
- Change Intent；
- Risk / Budget；
- Reviewer decision：ACCEPT / REWORK / REJECT / DEFER；
- Review note；
- 后续状态变化预览。

### Dev Review

额外展示：

- Worktree / Branch；
- 文件变更和语义冲突；
- Build / Test 证据；
- Commit / CHG / Artifact；
- 是否触碰敏感路径。

### A2CM Promotion Review

额外展示：

- Candidate；
- Supporting Evidence；
- Counter-evidence；
- Confidence；
- Current Belief；
- Policy Version；
- 隐私等级和 disclosure 范围。

## 5.9 A2CM Memory

Memory 页面不是“记忆列表”，而是认知状态与证据审查页。

包含四个区域：

1. **Recent Episodes**：近期 Episodic Memory；
2. **Retrieved Context**：当前 Session 使用的检索结果及 provenance；
3. **Candidates**：待提升、争议、拒绝或延期的候选；
4. **Promoted State**：Self、Other、Relationship、Emotion、Belief 的版本化状态。

敏感字段默认遮蔽，用户显式展开时记录审计。不同项目的数据不可在同一检索结果中混合。

## 5.10 Evidence & Audit

Evidence 页面回答“这个结果凭什么成立”。

### Evidence Graph

```text
Requirement
  → Task
    → Delegation / Invocation
      → Artifact / Patch
        → Test Evidence
          → Review Decision
            → Commit / PRG / LES
```

### Audit Log

默认字段：

- 时间；
- Actor / Profile；
- Action；
- Target；
- Risk；
- Result；
- Reason；
- Authorization Ref。

支持按 project、actor、risk、result、action、time 查询和导出。Secret 和凭据始终脱敏。

## 5.11 Observability

Observability 分为四个页签：

1. **Platform**：Event、Replay、Queue、Slot、Lease、Worker、Provider；
2. **Product**：Task completion、Review、ISS age、冲突、A2CM latency；
3. **Cost**：Project / Task / Mode / Provider 的 Token 和费用；
4. **Recovery**：RPO、RTO、Backup、Restore、Runbook 演练。

图表原则：

- 优先使用折线、面积、条形和时间轴；
- 不使用 3D 图、仪表盘堆叠或装饰性环图；
- 所有图表提供表格替代和明确单位；
- 告警阈值在图中可见；
- UNKNOWN 与零值必须严格区分。

## 5.12 Debug Trace

Debug Mode 需要明确的顶部提示：`Debug Mode exposes infrastructure details. Secrets remain redacted.`

一次 Trace 以泳道呈现：

```text
Runtime       Task transition ─────── Dispatch ───────── Review
Scheduler                 Lease ───── Park ── Resume
Worker                         Tool calls ───── Result
CCR                            Route ─ Provider ─ Usage
Infra        Event append ───── Inbox ─ Artifact ─ Snapshot
```

每个节点展示：

- correlation_id；
- causation_id；
- event_id / invocation_id；
- started / completed；
- latency；
- retry / attempt；
- status；
- redacted request / response metadata；
- Context Manifest。

## 5.13 Operations

Operations 页面用于执行受控运维，不是任意命令终端。

包含：

- Backup 状态与创建；
- Restore rehearsal；
- Runbook 演练；
- Migration 状态与回滚点；
- Worker / Provider reconciliation；
- Orphan Lease / Child / Worktree 检查；
- Evidence export。

每个 Runbook 操作采用固定流程：

```text
Detect → Diagnose → Plan → Authorize → Execute → Verify → Save evidence
```

禁止动作必须在执行前显示，例如“恢复期间禁止启动新的写任务”。

## 6. 状态视觉语言

### 6.1 状态轴分离

Task State 使用实心状态胶囊：

| 状态 | 颜色语义 |
|---|---|
| DRAFT / READY | 蓝灰 |
| RUNNING | 青绿 |
| BLOCKED_* | 琥珀 |
| READY_FOR_REVIEW | 紫色 |
| ACCEPTED / COMPLETED | 绿色 |
| REWORK | 橙色 |
| REJECTED / FAILED | 红色 |
| CANCELLED | 中性灰 |

Slot State 使用边框标签和资源图标：

| 状态 | 表现 |
|---|---|
| UNBOUND | 虚线边框 |
| STARTING / RESUMING | 蓝色脉冲，仅在允许动画时 |
| ACTIVE | 青绿边框 |
| PARK_REQUESTED | 琥珀虚线 |
| PARKED | 灰蓝边框 |
| DRAINING | 紫灰边框 |
| FAILED | 红色边框 |

Session Lifecycle 使用文字 + 小型图标，不复用 Task 颜色。具体合法值由版本化后端 Schema 提供，不因界面用语增加新的状态；当前 Snapshot 的 `slot_state="NONE"` 是未获取调度记录的占位值，应显示“资源状态未确认”，不得未经验证映射为 `UNBOUND` 或空闲。

### 6.2 健康、等待和失败

- `Healthy`：系统已确认正常。
- `Degraded`：部分能力下降但主路径可继续。
- `Waiting`：需要外部条件或用户动作，不等于失败。
- `Unknown`：状态无法确认，必须显式显示，不能映射为灰色“空闲”。
- `Failed`：权威流程已失败且需要处理。

## 7. 视觉设计系统

### 7.1 设计方向：Calm Operations

关键词：精密、可信、低噪声、实时、可审计、工程化。

界面不使用常见 AI 产品的紫蓝渐变、发光机器人图标或大面积玻璃拟态。视觉特色来自：

- 类似控制室的深色层级；
- 清晰的状态线和事件时间轴；
- 高质量等宽数字；
- 克制的动态连接脉冲；
- 细微网格和数据流纹理；
- 强调“权威状态”和“证据链”的结构化布局。

### 7.2 色彩令牌

深色主题为第一实现目标，同时保留未来浅色主题的语义令牌。

```css
:root[data-theme="dark"] {
  --canvas: #090d12;
  --surface-1: #0f151c;
  --surface-2: #151d26;
  --surface-3: #1b2631;
  --border-subtle: #26323e;
  --border-strong: #3a4a59;

  --text-primary: #edf3f7;
  --text-secondary: #a8b6c3;
  --text-muted: #70808f;

  --accent: #25c2a0;
  --accent-strong: #42d9b8;
  --info: #68a9ff;
  --review: #aa8cff;
  --warning: #e7ad4d;
  --danger: #ef6b67;
  --success: #52c77a;

  --focus-ring: #7bd7ff;
  --selection: rgba(37, 194, 160, 0.18);
}
```

颜色只能强化语义，不得作为唯一信息载体。

### 7.3 字体

- UI 正文：`IBM Plex Sans`、`Noto Sans SC`、系统无衬线字体。
- 标题和数字：`IBM Plex Sans Condensed`，中文回退 `Noto Sans SC`。
- ID、Trace、代码、时间和数值：`IBM Plex Mono`、`Noto Sans Mono`。
- 不从运行时远程加载字体；发布产物内置必要字体子集或使用系统回退。

### 7.4 字号

| Token | Size / Line Height | 用途 |
|---|---|---|
| `display-sm` | 28 / 36 | Project 标题 |
| `heading-lg` | 20 / 28 | 页面区块 |
| `heading-md` | 16 / 24 | 卡片标题 |
| `body` | 14 / 21 | 常规正文 |
| `body-sm` | 13 / 19 | 表格与标签 |
| `mono-sm` | 12 / 18 | ID、Trace、元数据 |

### 7.5 圆角、阴影和纹理

- 卡片圆角 `8px`，输入框 `6px`，胶囊 `999px`。
- 使用边框和层级区分，不依赖大面积阴影。
- 浮层阴影保持窄而深：`0 12px 32px rgba(0,0,0,.36)`。
- 背景可使用极低对比度的 24px 网格；数据区不使用装饰纹理。

### 7.6 图标

- 使用统一 SVG 图标集，如 Lucide。
- 不使用 Emoji 作为状态或导航图标。
- Task、Session、Slot、Frontier、Decision 使用不同轮廓语言，避免仅靠颜色区分。

## 8. 交互规范

### 8.1 Command Palette

`Ctrl/Cmd + K` 打开全局命令面板，支持：

- 跳转 Project / Task / Session / ISS；
- 打开 Trace；
- 创建 Task；
- 进入 Decision Inbox；
- 切换 Debug Mode；
- 执行有权限的只读查询。

危险操作不能直接从命令面板一键执行，只能进入对应确认流程。

### 8.2 实时更新

- 初次进入：获取完整权威 Snapshot。
- 在线状态：通过 SSE 或 WebSocket 消费 Event Stream。
- 断线：保留只读页面并显示断线时间，不乐观更新权威状态。
- 重连：重新获取 Snapshot，从 cursor 补齐 Event，执行版本对账。
- 冲突：显示“状态已更新”，保留用户输入但要求重新审查。

### 8.3 乐观更新边界

允许：

- 本地筛选、排序、面板展开；
- 草稿文本；
- 非权威 UI 偏好。

不允许：

- Task transition；
- Review decision；
- Priority 修改；
- Frontier 开关；
- Budget 修改；
- Backup / Restore；
- Permission approval。

这些操作必须等待后端返回正式 Event / Decision ID 后再显示成功。

### 8.4 空状态

空状态必须区分：

- 尚未创建；
- 当前筛选无结果；
- 数据尚未加载；
- 当前用户无权限；
- 数据源不可用；
- 数据已被隐私策略隐藏。

禁止统一显示“暂无数据”。

## 9. 权限与安全设计

### 9.1 UI 权限原则

- 后端 Policy 是权威，前端权限仅用于减少误操作。
- 按钮隐藏不等于权限控制。
- 每次写操作携带 actor、profile、project、action、target 和 authorization reference。
- Cross-project 数据默认隔离。
- Debug Mode 仍需脱敏。

### 9.2 风险标签

| 风险 | UI 表现 | 交互 |
|---|---|---|
| R0 | 中性 | 直接执行 |
| R1 | 蓝灰 | 可撤销提示 |
| R2 | 琥珀 | 显示影响和 Authority |
| R3 | 橙红 | 显式授权、无默认选项 |
| R4 | 红色警戒框 | 目标复述、不可逆说明、二次确认 |

### 9.3 Secret

- Token、API Key、Credential 内容永不展示。
- UI 仅显示 credential reference、状态、scope 和最后轮换时间。
- 复制日志和导出 Evidence 时再次执行脱敏扫描。
- 敏感 A2CM 内容默认遮蔽，展开和导出均进入审计。

## 10. 响应式策略

### 10.1 1440px 及以上

- 三栏完整布局；
- Task Board 和 Inspector 同时可见；
- Scheduler 展示完整 Queue 和资源池。

### 10.2 1024–1439px

- 左栏收缩为图标模式；
- Inspector 以可覆盖抽屉打开；
- Board 允许横向滚动。

### 10.3 768–1023px

- 使用双栏或单栏；
- 全局导航变为侧滑抽屉；
- 默认进入 Table / List，隐藏复杂 DAG；
- 高风险动作仍保留完整确认信息。

### 10.4 375–767px

手机端采用响应式 Web，不要求安装原生 App；支持同权限下的核心业务操作，包括项目/任务创建、待决处理、Review、调度优先级和 Frontier。复杂分析采用分步详情，而不是强制用户转到电脑。

底部导航：

```text
Command | Projects | Decisions | Alerts | More
```

复杂 Graph 转为依赖树，Diff 转为逐文件统一差异，Trace 转为可展开事件时间线；摘要必须可进入完整授权详情。桌面端链接仅作为可选便捷入口，不能代替手机端核心能力。

## 11. 可访问性

目标：WCAG 2.2 AA。

- 所有操作支持键盘；
- 焦点环始终可见；
- 状态不只依赖颜色；
- 文本对比度至少 4.5:1；
- 重要大文本至少 3:1；
- 动画遵循 `prefers-reduced-motion`；
- 实时事件使用非打断式 `aria-live="polite"`；
- Critical 告警只在首次出现时公告，避免重复播报；
- Graph 同时提供可导航的树或表格表示；
- 表格支持列标题、排序状态和屏幕阅读器描述；
- 时间同时提供绝对时间和相对时间；
- 所有 Icon Button 必须有可访问名称。

## 12. 动效

动效用于解释状态变化，不用于装饰。

- 页面进入：150–220ms 淡入和轻微位移；
- Inspector：180ms 横向滑入；
- Task 状态变化：局部高亮 800ms 后消退；
- Streaming：使用稳定光标，不闪烁整块内容；
- Slot STARTING / RESUMING：低频边框脉冲；
- Critical 告警：不使用持续抖动或强烈闪烁；
- Reduced Motion 下全部替换为瞬时状态变化。

## 13. 数据与 API 映射

## 13.1 当前已有能力

现有 `ui/control_plane.py` 已提供以下可复用领域能力：

| UI 数据 / 操作 | 当前来源 |
|---|---|
| Project 创建 | `ControlPlane.create_project` |
| Session 创建 | `ControlPlane.create_session` |
| Task 创建 | `ControlPlane.create_task` |
| Task transition | `ControlPlane.transition_task` |
| 项目 Snapshot | `ControlPlane.snapshot` |
| Session + Slot State | `snapshot.sessions` |
| Task State / block reason | `snapshot.tasks` |
| Open ISS | `snapshot.issues` |
| Event Timeline | `snapshot.events` |
| Permission Audit | `snapshot.permission_audit` |
| 基础 Metrics / Alerts | `snapshot.metrics` / `snapshot.alerts` |
| Trace 查询 | `ControlPlane.debug_trace` |
| Priority 修改 | `ControlPlane.change_priority` |

这些能力目前是 Python 控制面对象和 CLI 能力，尚不能直接等价为生产 Web API。

## 13.2 UI 实现前必须补充的 API

| API 能力 | 必要性 | 说明 |
|---|---|---|
| Project list / detail | 必须 | 当前主要按已知 project_id 查询 |
| Snapshot version / cursor | 必须 | 用于重连和一致性对账 |
| Event stream | 必须 | SSE 优先，必要时 WebSocket |
| Task dependency graph | 必须 | 当前 Snapshot 未暴露 dependency |
| Task detail / acceptance contract | 必须 | Review 和检查器需要 |
| Delegation relation / child tree | 必须 | Frontier 和 Child 页面需要 |
| Review queue / decision API | 必须 | ACCEPT/REWORK/REJECT/DEFER |
| ISS answer / supersede | 必须 | Decision Inbox 需要 |
| Frontier permission / invoke / cancel | 必须 | 不能由 UI 本地推断 |
| Scheduler queue / lease detail | 必须 | 当前仅返回 Session Slot State |
| Budget / Usage | 必须 | PRD G8 必需 |
| Artifact / Evidence graph | 必须 | 验收和审计需要 |
| Alert lifecycle | 必须 | acknowledge、resolved、evidence |
| Backup / Restore rehearsal | 必须 | Operations 页面需要 |
| Context Manifest | Debug 必须 | 需保持脱敏和最小披露 |
| Provider / Worker health | 必须 | 默认页只显示抽象健康，Debug 展开细节 |

## 13.3 推荐 API 形态

```text
GET  /api/v1/projects
GET  /api/v1/projects/{project_id}/snapshot
GET  /api/v1/projects/{project_id}/events?after={cursor}
GET  /api/v1/projects/{project_id}/stream

POST /api/v1/projects/{project_id}/tasks
POST /api/v1/tasks/{task_id}/transitions
POST /api/v1/tasks/{task_id}/review

POST /api/v1/issues/{issue_id}/answer
POST /api/v1/sessions/{session_id}/priority

POST /api/v1/frontier/consult
POST /api/v1/frontier/delegate
POST /api/v1/invocations/{invocation_id}/cancel

GET  /api/v1/traces/{correlation_id}
GET  /api/v1/audit
POST /api/v1/operations/backup
POST /api/v1/operations/restore-rehearsal
```

所有写接口必须：

- 使用 idempotency key；
- 支持 expected version / CAS；
- 返回 operation_id 和正式 Event 引用；
- 经过 RiskPolicy；
- 拒绝时返回结构化原因；
- 不暴露数据库写接口。

## 14. 推荐前端实现架构

本节是实现建议，不是 PRD 新真源。

### 14.1 技术栈

- React + TypeScript；
- Vite 构建；
- TanStack Router；
- TanStack Query 管理 Snapshot 和命令状态；
- Zustand 或等价轻量 Store 仅保存 UI 状态；
- CSS Variables + CSS Modules 或轻量原子样式；
- Radix Primitives 作为无样式可访问交互基础；
- ECharts 或 Visx 用于指标和 Trace；
- Playwright 做真实浏览器 E2E；
- Vitest + Testing Library 做组件和状态测试。

不建议首版采用大型全套后台模板，因为它会强化 CRUD 信息架构，并增加与 MRLC 状态模型不匹配的抽象。

### 14.2 前端目录建议

```text
ui/web/
├── app/
├── routes/
├── components/
│   ├── primitives/
│   ├── states/
│   ├── inspector/
│   ├── timeline/
│   └── graphs/
├── features/
│   ├── projects/
│   ├── tasks/
│   ├── sessions/
│   ├── scheduler/
│   ├── delegation/
│   ├── decisions/
│   ├── reviews/
│   ├── a2cm/
│   ├── evidence/
│   ├── observability/
│   └── operations/
├── api/
├── realtime/
├── policy/
├── design-system/
└── tests/
```

Dev 与 A2CM UI 扩展应通过注册机制注入 Project Workspace，不复制 Shell、权限、Trace、Scheduler 或 Evidence 组件。

## 15. 分阶段实现建议

### Phase UI-0：三端设计系统和只读 Shell

- 电脑/手机 Web Shell、TUI Shell、导航、主题和响应式；
- Project list；
- Project Snapshot；
- Task / Session 状态组件；
- Alert 和连接状态；
- 只读 Trace；
- Storybook 或等价组件目录。

验收：三端均准确渲染同一 Snapshot，Task/Slot/Session 三轴不混淆；CLI 输出不计作 TUI 验收。

### Phase UI-1：实时项目工作区

- Snapshot + Event Stream；
- Task Table / Board；
- Session 和 Scheduler；
- Inspector；
- 断线、重连、cursor 对账。

验收：三端后台任务在客户端断线后继续，重连不丢进度、不重复事件；手机后台恢复、终端退出再进入均覆盖。

### Phase UI-2：Decision、Review 与权限

- Decision Inbox；
- Review Queue；
- Risk Confirmation；
- Priority 修改；
- 审计查询和导出。

验收：三端 R3/R4 均无绕过路径；所有允许和拒绝均产生审计；并发提交同一决策不重复执行。

### Phase UI-3：Delegation、Frontier 与产品插件

- Parent/Child Map；
- CONSULT / DELEGATE；
- Dev Evidence Review；
- A2CM Candidate / Promotion Review；
- Context Manifest。

验收：CONSULT 不显示为接管，DELEGATE 必有 Child、Return Contract 和 Parent Review。

### Phase UI-4：Observability 与 Operations

- 指标、成本、告警；
- Runbook；
- Backup / Restore rehearsal；
- Recovery 证据；
- G8/G11/G12 Evidence 集成。

验收：可从统一控制面启动并观察 Dev/A2CM E2E，关键故障注入能触发和恢复告警。

## 16. 测试策略

### 16.1 组件测试

- 所有 Task / Slot / Session 状态；
- Risk R0–R4；
- Unknown / Empty / Loading / Forbidden；
- 长 ID、长标题、多语言和极端数字；
- Secret redaction；
- Reduced Motion。

### 16.2 契约测试

- 前端类型与后端 Schema 一致；
- Snapshot cursor 和 Event sequence；
- CAS conflict；
- Permission denial；
- stale version；
- redacted fields；
- cross-project deny。

### 16.3 E2E

至少覆盖：

1. 创建 Project 和 Task；
2. Task 从 READY 到 Review；
3. WAIT_USER 回答；
4. R3/R4 被拒绝和被授权；
5. Priority 调整产生审计；
6. Frontier CONSULT；
7. Frontier DELEGATE + Child + Parent Review；
8. Worker / Provider 失败和恢复；
9. UI 断线后重连；
10. Dev E2E Evidence；
11. A2CM Promotion Review；
12. Backup / Restore rehearsal。

### 16.4 视觉和可访问性

- 375、768、1024、1440 四个宽度截图；
- 深色主题对比度；
- 键盘全流程；
- 屏幕阅读器关键路径；
- Axe 自动检查；
- 200% 缩放；
- Reduced Motion。

## 17. 后续审计重点

用户审计本方案时，建议优先确认以下产品级选择：

1. 电脑 Web、手机 Web、交互式 TUI 是否均覆盖核心流程，CLI 不冒充 TUI；
2. 三栏结构是否符合日常操作习惯；
3. Command Center 是否需要同时承载跨项目视图；
4. Project Workspace 的页签是否需要合并或拆分；
5. 手机端单栏流程是否能完成完整任务与审批操作；
6. 是否接受深色优先的 Calm Operations 视觉方向；
7. A2CM Memory 是否应默认对普通项目角色隐藏；
8. Debug Mode 是否需要单独权限；
9. Operations 是否允许从 Web UI 发起恢复演练；
10. 首个实现阶段是否以只读实时控制台为目标。

## 18. 本提案的默认决定

根据已批准方案和新增三端要求，本方案采用以下实现基线：

- 正式用户入口：电脑 Web、手机 Web、交互式 TUI；
- 辅助入口：统一 CLI/API；
- 首发主题：深色；
- 默认首页：Command Center；
- 项目内默认页：Overview；
- 默认任务视图：分组列表，Board 次之，Graph 按需；
- Debug Mode：显式开启并受权限控制；
- 手机端：核心功能同等覆盖，布局和复杂可视化采用移动适配；
- 写操作：全部等待后端权威确认；
- 实时协议：Snapshot + SSE，后续按双向交互需要增加 WebSocket；
- 首个可交付切片：只读实时 Project Workspace + Inspector；Decision Inbox 在 UI-0/UI-1 只展示待办，回答与授权操作到 UI-2 才开放。

## 19. 方案验收标准

设计进入实现前，应满足：

- PRD 09 的全部显示对象在信息架构中有明确位置；
- PRD 09 的全部操作有明确入口和权限边界；
- Task State、Slot State、Session Lifecycle 不混合；
- CONSULT 与 DELEGATE 不混淆；
- WAIT_USER 和高风险授权不使用同一种弱确认；
- Dev 和 A2CM 复用 Core UI，不复制控制面；
- 默认视图不暴露底层 Provider/Harness 复杂度；
- Debug View 能追踪完整 correlation / causation 链；
- 断线恢复方案不依赖浏览器内存；
- Secret、跨项目隔离和审计规则明确；
- 每个主要页面均可映射到真实 API 或已明确标注的 API 缺口；
- 具备响应式、键盘、屏幕阅读器和 Reduced Motion 方案。

## 20. 三端一致性合同

### 20.1 交付定义

电脑浏览器、手机浏览器、终端 TUI 是三种同等正式的呈现方式，不是三个平台实例。TUI 指持续运行、可键盘导航、实时更新和交互确认的终端应用；现有 JSON CLI、日志 tail 和定时打印不满足要求。

三端共享 Infra 真源、Runtime 命令、Schema、权限与审计；客户端仅保留导航、筛选和未提交草稿，不创建独立 Task、Bank 或 Memory 存储。Web 两种布局复用前端业务组件；TUI 复用控制面 API 和契约测试，不复制调度与授权逻辑。

### 20.2 核心能力矩阵

| 能力 | 电脑 Web | 手机 Web | TUI |
|---|---|---|---|
| Project / Milestone、任务创建与状态 | 表格/检查器 | 卡片/全屏详情 | 列表/详情屏 |
| 三条状态轴、Session、Slot、Queue | 多栏资源面板 | 分组列表 | 状态表格 |
| Dependency、Parent/Child | DAG 或树 | 缩进树 | 缩进树 |
| ISS / WAIT_USER、正式 DEC 引用 | 收件箱 | 单条决策流程 | 列表+表单 |
| Review / Rework、Dev 证据 | 并排 Diff | 逐文件 Diff | 文本 Diff |
| A2CM 候选、反证、Promotion | 领域面板 | 分步证据详情 | 分页文本详情 |
| CONSULT / DELEGATE、取消 | 表单+关系图 | 分步表单 | 键盘表单 |
| 预算、Usage、Unknown | 图表+数值 | 摘要+数值明细 | 数值表+可选趋势条 |
| Trace、Context Manifest、审计 | 泳道+表格 | 时间线 | 可展开事件列表 |
| 备份/恢复演练及授权 | 操作向导 | 全屏向导 | 分步确认屏 |

覆盖要求是语义与权限一致，不是像素布局一致。大数据均按游标分页；没有权限显示明确拒绝原因，服务不支持显示“能力未提供”，不能用空数据或静态成功页替代。

### 20.3 公共 API 与命令结果

三端均经认证 API → Runtime/Policy → Infra；TUI 不直接初始化本地数据库控制器。actor、authority 从可信身份上下文解析，不信任客户端自报的管理员角色。

公共响应需携带 project_id、实体版本、snapshot cursor、schema version、capabilities 和 allowed actions。后端仍对每次写请求重新授权。候选路由见第 13 节，尚未实现的 API 不视为现有能力。

写操作使用 operation_id、idempotency key 和 expected version。请求超时表示“结果待确认”，先按 operation_id 查询，再决定是否重试；不能换新 ID 重发付费或不可逆操作。相同 ISS 在两个端同时回答时，后提交者显示版本冲突和已生效决定，不能静默覆盖。

Snapshot 和 Event cursor 必须对应一致切点；事件缺口或 cursor 过期触发重新同步。切换项目时清除上一项目订阅和敏感缓存。未提交草稿不得自动重放为命令。

## 21. 手机端细化

```text
┌──────────────────────────┐
│ MRLC / Atlas    在线  菜单 │
│ M4 · 待验收 2 · 待决 1    │
├──────────────────────────┤
│ 需要处理                  │
│ ISS-14 外发范围确认        │
│ R3 · 不会自动决定         │
│ [查看影响与选项]          │
├──────────────────────────┤
│ TSK-104 实现适配器        │
│ Task RUNNING             │
│ Session ACTIVE           │
│ Slot ACTIVE              │
│ [查看任务]                │
├──────────────────────────┤
│ 总览 项目 决策 告警 更多   │
└──────────────────────────┘
```

- 360px 起适配单栏；常用触控目标设计为至少 44×44 CSS px，不依赖 hover。
- Inspector 变全屏详情，系统返回回到原列表位置和筛选；弹出键盘时不遮挡输入或确认按钮。
- 底部导航与操作栏避开安全区；高风险确认不使用滑动、长按或手势作为唯一授权方式。
- 风险、目标、环境、金额/范围和后果必须可完整阅读，不因屏幕窄而省略。
- App 切后台或锁屏时允许连接中断；回前台先同步权威版本，再恢复按钮可用状态。
- 首版不要求离线写入、PWA 安装或原生 App；离线页面只展示带时间戳的最后快照。
- 手机访问通过同一受认证服务入口；部署阶段提供实际地址和 HTTPS 配置，不硬编码 localhost，不把 CCR Key 发给浏览器。

## 22. TUI 细化

### 22.1 布局与终端尺寸

```text
MRLC | Atlas | ONLINE | cursor 18203
[Projects] Tasks Sessions Queue Decisions Reviews More
-----------------------------------------------------
Task          Task State       Session     Slot
TSK-104       RUNNING          ACTIVE      ACTIVE
TSK-105       BLOCKED_CHILD    ACTIVE      PARKED
-----------------------------------------------------
Selected: TSK-105 | waiting for TSK-104
Owner: QA | Evidence: 3 | Risk: R1
-----------------------------------------------------
Tab focus  ↑↓ select  Enter details  / filter  ? help
```

- ≥120×32：列表+右侧详情双栏；≥80×24：单栏列表，Enter 切详情。
- 小于 80×24：显示尺寸提示和可滚动只读摘要，不裁剪授权信息后继续允许确认。
- resize 保留稳定对象 ID、滚动位置和表单；不能把焦点跳到危险按钮。
- 中文按终端显示宽度布局，长 ID 可展开/复制完整值；支持 ASCII 边框、无色模式和基础色终端，不强制真彩色。

### 22.2 键盘与退出

- Tab / Shift+Tab 移动区域，方向键选择，Enter 打开详情，Esc 返回，`/` 筛选，`?` 帮助。
- 文本输入获得焦点时暂停全局字母快捷键，避免输入内容触发命令。
- 只有非输入状态下 `q` 请求退出 UI；退出不取消后台 Task，也不停止 Infra/CCR。
- Ctrl+C 中断客户端等待并安全退出，不能被解释为取消远端调用；取消远端任务必须进入单独受审计的操作。
- R3/R4 使用完整确认屏：动作、目标、环境、预算、不可逆性、授权范围、目标复述输入和显式确认按钮；默认焦点不在执行按钮。
- 授权绑定版本和有效期；版本变化或会话过期须重新核对，不能沿用旧确认。

### 22.3 输出安全与终端恢复

来自模型、日志、Artifact 的文本在渲染前移除终端控制序列，禁止注入 OSC、光标控制或剪贴板控制。敏感内容仍由服务端脱敏，不依赖终端隐藏颜色。

正常退出、异常退出及 Ctrl+C 都恢复光标、终端输入模式和备用屏幕。非 TTY 输入给出清楚提示并推荐 CLI，不输出满屏控制字符；认证值不得出现在启动参数示例、日志或终端标题中。

TUI 框架在实现阶段根据现有依赖确认；当前设计不额外锁定框架版本。无论框架为何，都不得把 API/Policy 真源复制进客户端。

## 23. 三端验收矩阵与证据

每个 UI-0 至 UI-4 阶段同步覆盖三端；不能先宣布 Web 交付完整、把 TUI 永久列为后续优化。

| 验收项 | 客观证据 |
|---|---|
| 相同 Project、Task、三轴状态、cursor | 三端读取同一后端实体和版本的断言 |
| 手机布局 | 360/375/390/768px 浏览器截图与触控流程 |
| 电脑布局 | 1024/1440/1920px 截图与键盘流程 |
| TUI 布局 | 80×24、120×32 PTY 记录及 resize、中文、无色快照 |
| 三端核心业务 | 分别创建任务、回答 ISS、Review、取消调用的真实 API 记录 |
| 权限和一致性 | R3/R4 拒绝/批准、跨项目隔离、过期身份、多端 CAS 冲突测试 |
| 恢复与幂等 | 浏览器断网/后台恢复、TUI 断线退出重启、游标失效、未知结果对账 |
| Secret 与终端注入 | Canary 扫描、恶意 ANSI/OSC 内容渲染测试 |
| 后台独立运行 | 关闭浏览器/退出 TUI 后 Task 继续、重连可见的证据 |

手机浏览器仿真与真机验收分开记录；发布前至少一台手机完成触控、软键盘、后台恢复及授权流程。缺少真机时对应项保留未验证，不能由桌面窗口缩小代替。TUI 单元快照不能代替真实 PTY 交互。

本次新增三端交付状态为 DESIGN_APPROVED / IMPLEMENTATION_PENDING。此前 G8/G12 证据仅代表其原有受验范围，不能自动证明三端 UI 已通过；新增验收必须独立记录版本、命令、截图/PTY、API Trace 与结果。

## 5.10 Project Conversation（项目群聊）

项目群聊是项目默认入口，也是多角色协作的审计流。

- **一轮 = 一条用户请求 + 该轮系统同步 + 被选中角色的一条回复气泡**；一轮在时间线上连续显示。
- 角色气泡正文是该角色的回复本身；`content`（用户请求）不重复渲染为角色正文。
- 分派通知、委派进展、Review 结果都是**独立系统行**，不伪装成角色回复；委派 Child 的进展回帖到发起它的那一轮。
- **场景路由**：无 `@` 时由一次真实模型调用按使用场景选择负责角色（计入用量账本）；**不使用触发词**；
  分类不可用时回退到职责包含度打分并在系统行标注。`@角色` 优先且不授予任何权限。
- **可切割顺序**：时间线按 `created_at` 严格排序、一行一条；两个 turn 交织时先完整显示先开始的 turn，
  后一个 turn 延后到前者“已结束且可切割”再按原时间顺序补齐；延后不倒序；所有行恰好渲染一次。
- 三端（电脑 Web、手机 Web、TUI）共用同一排序契约与同一 API。

