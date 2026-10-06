# 统一 Agent 平台 Completion PRD v2.0

> 状态：APPROVED FOR AUTONOMOUS EXECUTION
> 起点：已有一套 Infra 基础实现，但其真实性、完整性和可恢复性尚未被信任
> 终点：CCR/Provider、Codex/DSH、Runtime、Dev、A2CM、UI、跨进程一致性与故障恢复全部以真实链路通过验收
> 本文件是执行 Agent 的唯一入口和最高优先级执行合同。

## 1. 立即执行

读取本目录全部文档，然后直接执行。不要等待用户再次批准，不要要求用户补旧 PRD，不要把代码考古、映射、计划或测试清单退还给用户准备。

执行者必须自行完成：

1. 定位 Infra、CCR、Codex、DSH、A2CM 及相关仓库和配置；
2. 验证现有 Infra，而不是默认其已正确完成；
3. 生成当前实现清单、源到目标映射和差距报告；
4. 修复 Infra 缺口；
5. 实现真实跨进程与跨仓集成；
6. 接通真实 Provider；
7. 完成 Runtime、Delegation、Scheduler 与 Frontier 模式；
8. 完成 Dev 与 A2CM 两条产品线；
9. 完成统一 UI、权限、预算、观测与运维；
10. 执行迁移、关闭旧写路径并清除第二真源；
11. 通过单元、契约、集成、场景、E2E、混沌和恢复验收；
12. 生成最终证据包，满足本 PRD 的全局 Definition of Done。

## 2. 规范优先级

1. 本 v2.0 Completion PRD；
2. 仓库中用户明确写下且未被本包取代的约束；
3. v1.0 架构 PRD，仅用于解释目标架构；
4. 更早 PRD 和讨论，只是历史材料。

冲突时不得让旧文档覆盖 v2.0。若冲突属于产品需求且无法通过上述优先级裁决，才请求用户。

## 3. 已批准的架构基线

- Infra 是 Event、History、Session、Task、Project Bank、Memory、Artifact、Lease 与审计的唯一正式真源。
- CCR 收缩为 Model Gateway/Provider Router；不拥有项目状态、通用 Memory 或 Workflow。
- Codex/DSH 是 Worker Harness；普通 read/search/edit/shell/git/build/test/MCP 循环留在 Worker 内部。
- 跨角色、跨模型、Child、Frontier、等待用户、Review、Complete、Failed 等工作流事件上交 Runtime。
- Role、Capability、Model、Provider 与 Harness 解耦。
- PM–Engineer 是 Delegation Framework 上的 Workflow Template，不是 Core 中的两个硬编码类。
- Dev 与 A2CM 是 `Profile + Policy + Schema + Adapter` 产品插件，不复制 Core。
- 176B 是默认高质量本地认知资源；Fast Cognition 是低成本、低延迟、质量较低的模型能力档位，不绑定具体参数规模或 Backend，当前可回退到 176B；Frontier 支持 CONSULT 和 DELEGATE。
- Frontier DELEGATE 创建受管理 Child；Child 不直接合并主线或写正式长期认知状态。
- Project Bank 正式事实不可静默改写；新决定通过 superseding DEC 表达。

## 4. 不得提前结束

以下均不是完成：

- Infra 单元测试通过；
- 只提供接口、抽象类、stub、mock 或 in-memory demo；
- 单仓测试通过；
- 只接通 Codex 或只接通 DSH；
- 只完成 Dev 或只完成 A2CM；
- Provider 使用 fake response；
- 只实现 happy path；
- 生成实施计划但未编码；
- 完成某个 Phase、Epic、Milestone 或垂直切片；
- 将未完成项写进“后续工作”；
- 因上下文、时间或单次会话限制而宣布项目完成。

中间阶段可以提交、汇报和保留检查点，但总任务状态必须保持 `IN_PROGRESS` 或具体 `BLOCKED_*`。

## 5. 唯一允许暂停的阻塞

只有以下情况可以暂停并请求用户：

1. 必要仓库、源码、二进制或权限确实不存在；
2. 必须使用的 Provider 凭据缺失，且无法使用已经配置的合法凭据；
3. 操作会产生未获授权的付费、生产写入、公开发布或不可逆数据变更；
4. 两项同级 MUST 真实冲突，且不能通过兼容实现同时满足；
5. 需要用户作产品决定，而不是普通技术选择；
6. 外部系统持续不可用，且已完成有界重试、诊断和本地可完成工作。

阻塞报告必须包含：精确阻塞对象、已验证证据、影响的 Gate、仍可继续的工作、解除阻塞所需最小动作。一个阻塞不得停止无依赖的其他工作。

## 6. Mock 与真实链路规则

- Mock/Fake 可用于单元测试和故障注入。
- Contract Test 可使用记录回放，但必须另有真实适配器测试。
- 最终 E2E 不允许用 Mock 替代 CCR、Provider、Codex、DSH、Infra 持久层或 A2CM 领域模块。
- 若外部凭据缺失，对应 Gate 必须保持 `BLOCKED_EXTERNAL`，不能改写验收标准或宣称完成。
- 示例配置、空 Adapter、`NotImplemented`、始终成功的健康检查都算未实现。

## 7. 执行纪律

- 先验证再信任；先失败测试再修复；每个 Gate 保存客观证据。
- 采用小步可回滚变更；不得为了赶进度长期双写。
- 发现当前实现与目标不符时，记录 DEC 并修复，不把可自行决定的技术问题抛给用户。
- 可使用临时兼容层，但必须记录删除 Gate、Owner 和截止阶段。
- 不进行未经授权的生产部署、公开发布、真实用户数据删除或超预算调用。

## 8. 文档地图

| 文件 | 主题 |
|---|---|
| `01_scope_and_completion_contract.md` | 完整范围、非目标、全局完成合同 |
| `02_infra_verification_and_gap_closure.md` | 从已有 Infra 开始的审计和修复 |
| `03_distributed_consistency_and_recovery.md` | Outbox/Inbox、Saga、幂等、崩溃恢复 |
| `04_ccr_provider_gateway.md` | CCR 与真实 Provider 调用 |
| `05_worker_adapters_codex_dsh.md` | Codex/DSH 真实 Worker Adapter |
| `06_runtime_delegation_scheduler.md` | Runtime、Scheduler、Child、Frontier |
| `07_dev_product_line_e2e.md` | Dev 产品线完整实现与 E2E |
| `08_a2cm_product_line_e2e.md` | A2CM 产品线完整实现与 E2E |
| `09_ui_security_observability_ops.md` | UI、权限、预算、审计、运维 |
| `10_cross_repo_migration_and_legacy_removal.md` | 跨仓迁移、切换与旧路径删除 |
| `11_master_execution_plan_and_gates.md` | 不可跳跃的执行顺序和发布门 |
| `12_test_matrix_and_evidence.md` | 测试矩阵、真实链路与证据包 |
| `13_reference_contracts_and_schemas.md` | 核心协议、状态与错误模型 |
| `14_requirements_traceability.md` | 需求到 Gate/测试/证据的追溯矩阵 |

## 9. COMPLETE 的唯一含义

只有当 G0–G12 全部为 PASS、无未解释的 MUST 缺口、无第二真源、无关键 stub、真实跨仓 E2E 与恢复演练通过、最终证据包可复现时，才允许输出 `COMPLETE`。

若任何一项未通过，必须输出 `INCOMPLETE` 或明确的 `BLOCKED_*`，并继续工作或说明最小外部阻塞。
