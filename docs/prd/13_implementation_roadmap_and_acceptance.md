# 13 — 实施路线、测试与总验收

## 1. 实施原则

1. 先真源与契约，后智能策略。
2. 先 Adapter 兼容，后内部替换。
3. 任一阶段结束都能运行、观测和回滚。
4. 迁移期间避免长期双写。
5. Core 稳定后再装配 Dev/A2CM，不允许两条线各自先造临时 Core。
6. 先 capacity=2，再依据数据评估 capacity=3。

## 2. Epic 0 — Baseline 与考古

交付：

- CCR/A2CM/DSH/Codex 模块清单；
- 调用图、数据图、所有权矩阵；
- Golden Traces；
- Memory Bake-off Dataset；
- Legacy API 清单；
- 风险登记。

退出条件：每个待迁移能力都有当前 Owner、调用者、数据与测试样例。

## 3. Epic 1 — Infra Foundation

实现：Identity、Event Envelope、Append-only Store、Session Registry、Artifact Metadata、基础权限、Snapshot/Replay。

测试：Event 幂等、顺序、Crash Recovery、Snapshot 对账、跨项目隔离。

退出条件：可在无 CCR/A2CM 业务语义下创建项目、会话、事件并恢复。

## 4. Epic 2 — CCR Extraction

实现：History/Session/MCP/Skills/Worker Registry 迁移；CCR 只保留 Model Gateway；旧 API Adapter。

测试：Golden Trace 等价、DSH/Codex 连续工作、Provider Fallback、Infra 故障显式化。

退出条件：CCR 停止写项目状态，Dev Worker 不依赖 CCR 私有 History。

## 5. Epic 3 — Unified Memory

实现：History/Memory/Retrieval/Evidence 接口、模块 Bake-off、数据迁移、Context Projection。

测试：检索质量、时间过滤、Provenance、Consolidation、角色隔离。

退出条件：CCR/A2CM 通用 Memory 写入全部切到 Infra，旧写路径关闭。

## 6. Epic 4 — Agent Runtime Core

实现：Role/Capability/Profile、Task、Logical Session、DelegationRelation、Agent Tool、Worker Adapter Contract。

测试：模型替换、Profile 版本固定、Owner/Executor 生命周期、Adapter 契约。

退出条件：用测试 Profile 跑通委派，不出现 PM/Engineer/A2CM 硬编码。

## 7. Epic 5 — Compute Pool 与 Scheduler

实现：capacity=2、双状态轴、Ready Queue、Cooperative Park、Return/Family Reservation、Watchdog。

测试：TURN_END、原子 Tool、Hard Blocking、Starvation、Thrashing、Crash/Lease Recovery。

退出条件：多个 176B Logical Session 能稳定共享 Slot 并恢复上下文。

## 8. Epic 6 — Frontier Modes

实现：全局开关、CONSULT、DELEGATE、Child Session、Budget、Return Contract、深度限制。

测试：关闭开关、Owner 不变、Cloud Child、不重复付费重试、权限拦截。

退出条件：日志与 UI 能严格区分 Advice 与 Delegated Artifact。

## 9. Epic 7 — Dev Plugin

实现：PM/Engineer Profile、CodingTask、DSH/Codex/Git/Test Adapters、Technical/Functional Acceptance。

测试：端到端需求、并行 Child、Frontier DELEGATE、Worktree、冲突、验收。

退出条件：一个真实小项目可从需求到交付，全链路可追溯。

## 10. Epic 8 — Project Bank 与 Code Coordination

实现：ISS/DEC/LES/PRG、One-hour Policy、CHG、Write Intent、Stale Target、5.1/5.2 冲突处理。

测试：不可变 DEC、安全例外、Issue unblock、Semantic Conflict、Arbiter Authority。

退出条件：能回溯 `ISS -> DEC -> CHG -> Commit -> PRG -> LES`。

## 11. Epic 9 — A2CM Plugin

实现：Primary/Fast/Expert Profile、Cognitive Adapters、Decision Packet、Belief Promotion、Rollover。

测试：长期连续性、Memory Projection、错误候选不晋升、Frontier 整合、隐私过滤。

退出条件：A2CM 不再拥有通用 Memory，Primary 连续工作且可恢复。

## 12. Epic 10 — Unified UI 与 Operations

实现：状态视图、User Decision、Frontier Toggle、Budget、Debug、Metrics、Alerts。

测试：权限、断线、故障降级、审计导出、操作可理解性。

退出条件：用户无需查看多个后台即可控制两条产品线。

## 13. Test Pyramid

### Unit

Schema、Policy、Projection、Queue、Permission、Budget、ID/Reference。

### Contract

CCR、DSH、Codex、Git、A2CM 模块、Model Provider Adapter。

### Integration

Event+Snapshot、Memory+Projection、Scheduler+Worker、Child+Review、Bank+Unblock。

### Scenario

1. PM/Engineer 双 Session 开发；
2. Engineer hard-blocked on Child；
3. Frontier CONSULT 后本地实现；
4. Frontier DELEGATE 后 Rework；
5. A2CM 交互抢占后台任务；
6. WAIT_USER 一小时 fallback；
7. 高风险操作不 fallback；
8. 并行无文本冲突但语义冲突；
9. Scheduler Crash Recovery；
10. Session Rollover 与 Context Delta。

### Soak/Chaos

长时间多项目运行、Provider 断连、Worker Crash、重复 Event、慢检索、Lease 泄漏、Context 膨胀、预算耗尽。

## 14. Rollout

1. Shadow read / compare；
2. 单项目 canary；
3. Dev MVP；
4. A2CM MVP；
5. 两线共享负载；
6. 关闭 Legacy Writes；
7. 删除兼容层。

每一步都有 Feature Flag、数据备份、回滚指令与退出指标。

## 15. Definition of Done

- 所有 MUST 验收通过；
- 无双重真源；
- 所有高风险动作经过正确 Authority；
- 关键状态可 Replay；
- 两条产品线不复制 Core；
- Frontier 模式与成本可审计；
- 2-slot 负载测试满足既定交互延迟和吞吐目标；
- 文档、Schema、事件与实现版本一致；
- Legacy Owner 与删除计划完成。

## 16. 实施计划的后续产物

本 PRD 经用户复核后，应再生成工程实施计划，至少包含：

- Repo/Package 目标结构；
- Epic -> Story -> Task 拆分；
- 每 Task 文件/接口/测试；
- 数据 Migration 脚本；
- Feature Flag 与回滚；
- 里程碑、依赖与 Critical Path；
- 首个垂直切片定义。

在 PRD 未确认前，不进入大规模实现。

