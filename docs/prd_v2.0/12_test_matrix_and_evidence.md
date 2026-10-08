# 12 — 测试矩阵与完成证据

## 1. 测试层级

### Unit

Schema、状态机、Policy、Projection、Queue、Budget、Permission、错误分类。

### Contract

Infra API、CCR Provider、Codex、DSH、Git/Test、A2CM Cognitive Adapter。

### Integration

真实数据库和进程边界：Event+Outbox、Inbox+State、Scheduler+Worker、Memory+Projection、Child+Review。

### Scenario

单产品多步骤行为，包含失败和恢复。

### Cross-repo E2E

从统一入口到真实交付，所有关键依赖真实运行。

### Soak/Chaos/DR

长时负载、进程终止、网络故障、重复、延迟、备份恢复。

## 2. 环境矩阵

| 环境 | 数据库 | Provider | Worker | 用途 |
|---|---|---|---|---|
| unit | fake 可用 | fake | fake | 纯逻辑 |
| contract | ephemeral real | record/fake+real smoke | real adapter process | 协议 |
| integration | real isolated | controlled | real | 跨进程 |
| e2e | real persistent isolated | real | real Codex/DSH | 最终验收 |
| chaos | real isolated cluster/processes | real+fault proxy | real | 恢复 |

最终验收不得把 unit 环境证据冒充 E2E。

## 3. 强制 E2E 矩阵

| ID | 链路 | 成功条件 |
|---|---|---|
| E2E-01 | UI → PM → Engineer → Codex → Git/Test → PM | 真代码修改并验收 |
| E2E-02 | UI → PM → Engineer → DSH → Git/Test → PM | 真代码修改并验收 |
| E2E-03 | Engineer → CCR → Frontier CONSULT → Engineer | Advice 被显式整合 |
| E2E-04 | Engineer → Runtime Child → CCR Frontier DELEGATE → Worktree → Review | Artifact 经 Review 集成 |
| E2E-05 | A2CM Primary → Fast Cognition Need Judge → Infra Retrieval → Primary | 真实 Profile 路由、检索和整合；当前 Backend 可为 176B |
| E2E-06 | A2CM Primary → Frontier DELEGATE → Primary | 报告不直接写长期状态 |
| E2E-07 | Dev+A2CM → Scheduler capacity=2 | 共享负载、公平和交互优先 |
| E2E-08 | Runtime crash → restart → Worker reattach | 任务继续且不重复副作用 |
| E2E-09 | DB backup → new instance restore → replay | 状态一致并继续任务 |
| E2E-10 | Legacy writer attempt | 被禁止并告警 |

## 4. 失败场景矩阵

- DB commit/Outbox 发布间崩溃；
- 重复 Event/Inbox；
- 乱序 WorkerEvent；
- Lease 过期后旧 Worker 恢复；
- Provider timeout before/after accept；
- Stream 中断；
- Cancel 未确认；
- Artifact 写成功但引用提交失败；
- Child Complete ACK 丢失；
- Parent 在 Review 前重启；
- Git commit 后 CHG 更新失败；
- Worktree 冲突；
- Memory index 损坏；
- Snapshot 损坏；
- Context 越权；
- Budget 耗尽；
- UI 断线；
- Migration 中断与重跑。

## 5. 证据要求

每个测试记录：

- test/scenario id；
- Git commit 与各组件版本；
- Profile/Policy/Schema 版本；
- 环境与非敏感配置摘要；
- 开始/结束时间；
- 命令或自动化入口；
- 输入 Fixture；
- trace/correlation id；
- 预期与实际；
- 日志、指标、Artifact refs；
- PASS/FAIL/BLOCKED；
- Reviewer 或自动验收签名。

截图不能代替机器可验证日志；日志不能代替用户可见功能验收。

## 6. Evidence 目录

```text
completion-evidence/
├── manifest.json
├── versions.json
├── gates/
├── contracts/
├── integration/
├── e2e/
├── chaos/
├── recovery/
├── migration/
├── security/
├── performance/
└── final_acceptance.md
```

`manifest.json` 包含所有 MUST 需求到证据的映射和哈希。

## 7. Final Acceptance Script

必须提供单一入口，例如：

```text
./scripts/verify-completion --environment acceptance
```

具体语言和路径按仓库习惯调整，但行为必须：

- 检查组件版本和服务健康；
- 验证真实依赖而非 Fake；
- 运行/汇总强制测试；
- 检查 G0–G12；
- 检查未解决 MUST 缺口；
- 扫描 stub、Legacy Writer 和 Secret；
- 验证 Evidence Manifest 完整；
- 任一缺失返回非零；
- 只有全部满足输出 `COMPLETE`。

## 8. 性能与稳定性

在 G0 测量基线后固定目标。至少报告：

- Event append p50/p95/p99；
- Task dispatch-to-start；
- interactive Session wait；
- Park/Resume；
- Provider first token/total；
- Memory retrieval/context assembly；
- E2E wall time；
- 连续 30 分钟 Soak 的错误、泄漏、队列和资源趋势。

本版本将 30 分钟定义为 G11 的强制稳定性窗口。该窗口证明当前验收负载下的短期稳定性，不替代生产发布前可选的跨昼夜观察。

若无既有目标，使用“不较基线退化超过 20%，无无界增长”作为临时门，并记录后续正式 SLO，但不得省略稳定性验证。
