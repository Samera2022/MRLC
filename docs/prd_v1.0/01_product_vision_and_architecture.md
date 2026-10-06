# 01 — 产品愿景与总体架构 PRD

## 1. 背景

现有系统并非空白项目，而是由多套已经工作的能力逐步长成：

- CCR 已经承担模型选择、Fallback、History、Session、MCP、Skills 以及 DSH/Codex 接入。
- DSH 与 Codex 是成熟的代码执行 Harness，拥有 Shell、文件、Git、测试、MCP 和循环执行能力。
- A2CM 已经积累长期记忆、混合检索、时间检索、Consolidation、认知状态与高级模型求助设计。
- Strata/176B 提供高质量本地推理，但属于有限、昂贵且具有上下文亲和性的共享资源。
- 27B 可以承担廉价、短上下文、结构化的下游认知工作。
- 云端 Frontier Model 可以提供峰值推理，并在开启权限时承担完整子任务。

问题不在于缺少能力，而在于职责、状态所有权和调用语义混在一起：CCR 像 Infra 又像 Orchestrator；A2CM 自带 Memory；Coding 与 A2CM 各自可能重新实现调度；“高级模型请求”既可能是问意见，也可能是交付任务，却没有结构化区分。

## 2. 产品目标

建设一个本地优先、可审计、可扩展的异构 Agent 平台，使同一套基础设施稳定支持：

1. 项目开发：176B PM 与 176B Engineer 协作，DSH/Codex 执行，27B 提供低成本 Agent Tool，Frontier 提供顾问或委派工程师。
2. A2CM：176B 承载长期 Primary Cognition，27B 提供快速认知工具，Frontier 提供深度咨询或独立分析，Infra 维护通用历史、记忆与证据。
3. 未来产品线：科研 Agent、数据分析 Agent 等，只需新增 Profile、Policy 和 Adapter。

## 3. 架构分层

```text
┌─────────────────────────────────────────────┐
│ Applications                                │
│ Dev Agent System | A2CM | Future Plugins    │
├─────────────────────────────────────────────┤
│ Delegation Framework                        │
│ Owner–Executor | Parent–Child | Consult     │
│ Complete–Review–Accept/Rework                │
├─────────────────────────────────────────────┤
│ Agent Runtime Core                          │
│ Role | Task | Session | Scheduler | Events  │
│ Capability Routing | Context Projection     │
├─────────────────────────────────────────────┤
│ Infra Core                                  │
│ History | Memory | Bank | MCP | Skills      │
│ Model Gateway | Artifacts | Provenance      │
├─────────────────────────────────────────────┤
│ Execution and Model Resources               │
│ DSH | Codex | Strata 176B | 27B | Frontier │
└─────────────────────────────────────────────┘
```

## 4. 责任边界

| 层 | 负责 | 不负责 |
|---|---|---|
| Infra | 数据真源、持久化、检索、权限、连接器、资源记录 | PM/Engineer/人格语义、具体业务完成标准 |
| Agent Runtime | Role/Task/Session 生命周期、调度、路由、工作流事件 | Shell/Edit/Test 的细粒度执行 |
| Delegation Framework | 所有权转移、父子关系、返回/评审契约 | “什么任务值得委派”的业务判断 |
| Dev Plugin | 软件工程角色、CodingTask、Git/测试/验收策略 | 复制 Scheduler、Memory、Event Store |
| A2CM Plugin | Self/Other/Relationship/Emotion、认知策略、Belief 更新 | 自建通用 History/Memory/Retrieval |
| DSH/Codex | 代码工具循环与专业执行 | 全局任务状态、跨角色调度、最终项目真相 |
| CCR Gateway | Provider、模型选择、Fallback、远端调用 | Project Memory、全局工作流、产品决策 |

## 5. 核心抽象

### 5.1 Role

逻辑身份与责任集合。Role 不绑定某个模型。

```yaml
role_id: dev.engineer
capabilities: [coding, debugging, review]
permissions: [repo_write, test_run, delegate]
context_projection: dev_engineer_v1
session_policy: persistent
```

### 5.2 Capability

可路由的能力请求，例如 `deep_reasoning`、`memory_judge`、`coding`、`emotion_analysis`。Capability Registry 决定候选模型与 Runtime。

### 5.3 Runtime/Harness

实际承载 Agent 或 Tool 的执行环境，例如 DSH、Codex、Native、Remote API。

### 5.4 Model Resource

176B、27B、Frontier 等模型只是一种资源。配置可以将同一 Role 映射到不同模型，也可以让同一模型承载多个独立 Logical Session。

### 5.5 Profile

一组声明式角色、权限、Prompt、上下文投影与策略配置。Profile 不直接集成外部系统。

### 5.6 Adapter

对 DSH、Codex、Git、Self Model、Emotion Engine 等具体系统的边界适配器。

### 5.7 Plugin

`Plugin = Profile + Policy + Adapters + Domain Schemas + UI Extensions`。

## 6. 机制下沉，策略上浮

Core 必须实现：

- Session 创建、恢复、Park、Archive；
- Task 与 Dependency Graph；
- Child Spawn、Complete、Review、Rework；
- CONSULT/DELEGATE 调用语义；
- Resource Lease 与 Compute Slot；
- Event Log、幂等、Replay；
- Context Projection 管线；
- 权限、预算与审计钩子。

Plugin 必须决定：

- 什么时候委派；
- 什么叫完成；
- 谁拥有验收权；
- 哪些上下文可见；
- 何时需要用户；
- 哪些业务状态需要写入正式 Bank；
- Frontier 调用的价值阈值与返回整合方法。

## 7. 两条产品线的装配

```text
Dev Agent System
= Infra
+ Agent Runtime
+ Delegation Templates
+ Dev Profile/Policy
+ DSH/Codex/Git/Test Adapters

A2CM
= Infra
+ Agent Runtime
+ Delegation Templates
+ A2CM Profile/Policy
+ Cognitive Module Adapters
```

任何产品线不得 fork Core 后再私有维护。若出现通用需求，应先以 Core 扩展点实现；只有真正的领域语义留在 Plugin。

## 8. 数据流

1. 用户输入进入应用 UI。
2. 应用 Profile 将输入转换为 Domain Task。
3. Runtime 创建或恢复 Logical Session，加载 Role 与 Context Projection。
4. Scheduler 分配模型/算力资源。
5. Agent 在 Worker 内执行普通工具；跨角色请求发出 Runtime Event。
6. Infra 追加 Raw Event，并更新派生 Runtime State。
7. 正式项目事实经权限校验后进入 Project Bank；长期摘要经 Consolidation 写入 Memory。
8. 完成结果按 Return Contract 回到 Owner，由 Owner ACCEPT、REWORK 或 ESCALATE。

## 9. Source of Truth

系统必须区分三层事实：

- Raw History：发生过什么，追加式保存，不以“正确”作为写入条件。
- Project Bank：项目正式承认什么，强一致、有编号、可 supersede、不可静默改写。
- Long-term Memory：从历史中总结出的可检索知识，允许随着新证据重新 Consolidate。

Runtime 派生状态可以通过 Snapshot + Event Replay 恢复，但不得反向覆盖 Raw History。

## 10. 成功指标

- 新增第三产品线时不修改 Scheduler、Session Store、Memory Store 或 Event Envelope。
- Dev 与 A2CM 不再各维护一套通用记忆。
- 模型替换不要求修改 Role Workflow。
- Frontier CONSULT 与 DELEGATE 的成本、权限和任务所有权可审计。
- 176B Slot 竞争情况下不丢 Session、不误判任务完成、不发生无限饥饿。
- 任意正式决策可沿 `ISS -> DEC -> CHG -> Commit -> PRG -> LES` 回溯。

## 11. MVP 边界

MVP 包含：Infra 最小真源、统一 Memory API、Role/Capability Registry、2-slot Scheduler、Owner–Executor、Parent–Child、CONSULT/DELEGATE、Dev Plugin、A2CM 最小 Plugin、Project Bank 与核心事件。

MVP 不包含：Frontier TAKEOVER、自主 Agent 社会、动态生成任意 Role 类型、跨项目全局记忆融合、自动公网部署、无上限递归委派。

