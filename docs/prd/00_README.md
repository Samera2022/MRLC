# 统一 Agent 平台 PRD Bundle v1.0

> 日期：2026-10-05
> 状态：已完成架构收敛，等待用户书面复核后进入实施计划
> 文档性质：总纲与规范性索引
> 覆盖范围：CCR 独立 Infra、A2CM 通用能力下沉、统一 Memory、Agent Runtime、Delegation Framework、Dev Agent System、A2CM、Frontier CONSULT/DELEGATE、Scheduler、Subagent、Project Bank、事件协议与实施路线。

## 1. 本文档包解决什么问题

现有设计经历了三次关键演化：

1. 从 CCR 中抽出 History、Session、MCP、Skills、Worker Adapter 等公共能力，建立独立 Infra；CCR 收缩为模型网关。
2. 从 A2CM 中抽出 Memory、Retrieval、Consolidation、Temporal、Evidence 等通用能力，与 CCR 既有模块逐项选优，形成唯一的 Infra-Memory。
3. 将最初的 PM–Engineer 程序继续抽象为通用 Agent Runtime 与 Delegation Framework；项目开发与 A2CM 不再各造一套运行时，而是通过 Profile、Policy 与 Adapter 形成两条产品线。

本包是上述演化的统一基线。旧 PRD 可作为历史材料，但若与本包冲突，以本包为准。

## 2. 最终架构一句话

> **Infra 保存事实并提供公共能力；Agent Runtime 管理角色、任务、会话和资源；Delegation Framework 定义 Owner–Executor、Parent–Child、CONSULT–DELEGATE 等通用协作协议；Dev Plugin 与 A2CM Plugin 分别赋予这些机制软件工程语义和长期认知语义。**

## 3. 三核、两线、一个网关

```text
Infra Core
  + Agent Runtime Core
  + Delegation Framework
              │
       ┌──────┴──────┐
       │             │
 Dev Agent System   A2CM

CCR / Model Gateway：供两条产品线共同调用
```

- 三核：Infra Core、Agent Runtime Core、Delegation Framework。
- 两线：Dev Agent System、A2CM。
- 一个网关：CCR/Model Gateway，负责 Provider、模型选择、故障切换、预算与远端高级模型连接。

## 4. 分册目录

| 编号 | 文档 | 规范性主题 |
|---|---|---|
| 01 | `01_product_vision_and_architecture.md` | 产品边界、总体架构、核心原则、系统责任矩阵 |
| 02 | `02_ccr_to_infra_migration_prd.md` | 从 CCR 独立 Infra 的考古、迁移、兼容与切换 |
| 03 | `03_a2cm_to_infra_memory_migration_prd.md` | 从 A2CM 抽取通用 Memory，并与 CCR 逐模块选优 |
| 04 | `04_infra_core_prd.md` | Infra 的模块、API、状态真源与数据边界 |
| 05 | `05_agent_runtime_and_delegation_framework_prd.md` | Role/Capability/Model/Harness 解耦与通用委派协议 |
| 06 | `06_compute_pool_and_scheduler_prd.md` | 176B 共享算力池、双状态轴、协作式 Park/Resume |
| 07 | `07_frontier_consult_delegate_prd.md` | Frontier 顾问/工程师双模式、权限开关与返回契约 |
| 08 | `08_dev_agent_plugin_prd.md` | 项目开发 PM–Engineer 产品线、DSH/Codex 与 Git 协作 |
| 09 | `09_a2cm_plugin_prd.md` | A2CM 主体连续性、认知模块、记忆与高级推理整合 |
| 10 | `10_subagent_and_code_coordination_prd.md` | 子代理、Family Review、Worktree、Provenance 与冲突仲裁 |
| 11 | `11_project_bank_and_event_contracts_prd.md` | ISS/DEC/LES/PRG、不可变决策、事件信封与 Replay |
| 12 | `12_ui_policy_security_observability_prd.md` | 统一 UI、权限、预算、安全、审计、指标与故障恢复 |
| 13 | `13_implementation_roadmap_and_acceptance.md` | 分阶段实施、迁移顺序、测试、回滚与总验收 |
| 14 | `14_decision_traceability_matrix.md` | 旧设计到 v1.0 的保留、修改、废弃与实现归属 |
| 15 | `15_reference_configuration_and_api.md` | 参考目录、Profile YAML、核心 API 与端到端调用样例 |

## 5. 规范性优先级

发生冲突时按以下顺序解释：

1. 本 `00_README.md` 的最终原则与 `14_decision_traceability_matrix.md` 的显式裁决。
2. 主题分册中的 MUST / MUST NOT 要求。
3. 主题分册中的 SHOULD / SHOULD NOT 建议。
4. 旧 PRD 与讨论记录，仅用于解释背景。

术语：

- MUST：MVP 或安全正确性所必需。
- SHOULD：默认实现，除非有记录完整的反例。
- MAY：可选能力，不得阻塞 MVP。

## 6. 已定的不可回退原则

1. Infra 是 History、Runtime State、Project Bank、Memory 与事件的唯一正式真源。
2. Infra-Memory 只有一个正式运行时实现；CCR Memory 与 A2CM Memory 只是迁移来源。
3. Role、Capability、Model、Runtime/Harness 必须解耦。
4. PM–Engineer 不是底层两个硬编码类，而是 Delegation Framework 上的一个 Workflow Template。
5. Dev 与 A2CM 通过 Profile、Policy、Adapter 实例化，不复制 Scheduler、Session、Child、Expert、Memory 等机制。
6. 176B 是主要高质量本地认知资源；27B 是廉价 Agent-as-a-Tool/快速认知资源，不是固定 PM。
7. Frontier 支持 CONSULT 与 DELEGATE；全局开关只控制 DELEGATE 权限，每次调用仍显式选择模式。
8. Frontier DELEGATE 必须创建受管理的 Child Session、任务所有权与 Return Contract，不得伪装成长回答。
9. Frontier Engineer、Child Agent、并行写 Agent 均不得直接合并主线。
10. 普通 Shell/Git/Edit/Test/MCP 调用留在 Worker；跨角色、跨模型或改变工作流的事件上交 Runtime。
11. `TURN_END != YIELD_POINT != TASK_COMPLETE`。
12. Task State 与 Slot State 正交；被阻塞的 Session 可 Park 并释放算力。
13. Project Bank 中的正式决策不可静默改写，只能被新 DEC supersede。
14. 一小时 PM fallback 只适用于可逆、可自动决定的项目决策；危险或不可逆操作必须持续等待用户。

## 7. 明确不做

- 不从零重写 DSH、Codex、CCR 或 A2CM 全部代码。
- 不把全部 Agent 消息复制成正式 Project Bank 事实。
- 不建设无约束的 Agent 群聊。
- 不让 Orchestrator 代理每次工具调用。
- 不在 v1.0 实现 Frontier TAKEOVER 或无限递归云端委派。
- 不要求一开始就增加第三个本地 176B Active Slot。
- 不把 A2CM 的 Self/Other/Relationship/Emotion/Persona 下沉为通用 Infra 语义。

## 8. 交付完成定义

本 PRD 包完成的最低条件：

- 每个已定决策有唯一落点；
- 每个模块说明 owner、接口、输入、输出、持久化与失败语义；
- 两条产品线可以在不修改 Core 的前提下装配；
- 迁移可分阶段进行并可回滚；
- MVP、后续阶段和非目标清晰分离；
- 验收标准可以转化为测试与实施任务。
