# 11 — 主执行计划与不可跳跃发布门

## 1. 执行方式

执行按 Gate 推进。Gate 是质量门，不是停工点。通过一个 Gate 后立即推进下一 Gate；失败则修复并重验。

可以并行处理无依赖工作，但不得用并行掩盖顺序约束：真实 E2E 必须建立在已验证 Infra、一致性和 Adapter 上；Legacy Removal 必须在 Cutover 和恢复证据之后。

## 2. Gate 总览

| Gate | 目标 | 关键输出 | 通过后 |
|---|---|---|---|
| G0 | 仓库与基线 | inventory/map/risks | 继续 G1/G2 |
| G1 | Infra 验证 | verification report | 继续 G2/G3 |
| G2 | 一致性基础 | outbox/inbox/CAS/saga | 继续 G3–G5 |
| G3 | CCR/Provider | 真实模型调用 | 继续 G4/G5 |
| G4 | Codex/DSH | 双 Adapter 真实任务 | 继续 G5/G6 |
| G5 | Runtime | delegation/scheduler/frontier | 继续 G6/G7 |
| G6 | Dev | 真实 Dev E2E | 继续 G7/G8 |
| G7 | A2CM | 真实 A2CM E2E | 继续 G8/G9 |
| G8 | UI/Security/Ops | 统一控制面与运维 | 继续 G9 |
| G9 | Cross-repo Cutover | 全链新路径 | 继续 G10 |
| G10 | Legacy Removal | 单一真源 | 继续 G11 |
| G11 | Chaos/Recovery | RPO/RTO/Runbook | 继续 G12 |
| G12 | Final Acceptance | 可复现证据包 | 才可 COMPLETE |

## 3. Gate 执行合同

每个 Gate 必须：

1. 创建失败测试或基线证据；
2. 实现最小但生产语义正确的变更；
3. 运行 Gate 测试；
4. 运行回归测试；
5. 保存命令、版本、日志、报告和 Artifact；
6. 更新追溯矩阵；
7. 提交可审查变更；
8. 通过才标记 PASS。

不得仅用口头说明标记 PASS。

## 4. G0 — Discovery

- 读取仓库级 AGENTS/README/配置；
- 不破坏用户现有修改；
- 建立启动和测试基线；
- 产出 inventory、source-target map、dependency graph、risk register；
- 确认真实 Provider/Worker/数据库可用性。

## 5. G1 — Verify Existing Infra

- 跑功能矩阵；
- 发现空壳、内存实现、弱幂等、第二真源；
- 修复 P0/P1；
- 通过 Replay、并发、隔离和真实持久层测试。

## 6. G2 — Consistency Foundation

- 实现/验证事务 Outbox/Inbox；
- CAS、operation_id、fencing；
- 核心 Saga；
- Crash Matrix 自动化。

## 7. G3 — Real Provider

- 考古并收缩 CCR；
- 实现真实 Provider Adapter；
- 本地 Fast Cognition/高质量认知 Profile 与 Frontier；
- Streaming/Cancel/Fallback/Unknown/Usage/Budget。

## 8. G4 — Real Workers

- Codex 与 DSH 标准 Adapter；
- 同一 Contract Suite；
- 双方真实写任务；
- Crash/Reattach/Park/Resume。

## 9. G5 — Runtime

- Role/Profile/Task/Session/Delegation；
- Scheduler/Lease；
- Fast Cognition Agent Tool；
- Frontier CONSULT/DELEGATE；
- Review、WAIT_USER、Rollover。

## 10. G6/G7 — Product Lines

- 完成 Dev 全场景；
- 完成 A2CM 全场景；
- 两条线真实共享 Infra/Runtime/Compute；
- 不允许以“插件后续实现”跳过。

## 11. G8 — Control Plane

- 统一 UI/CLI/API；
- 权限、预算、审计、指标和告警；
- Runbook 初版并纳入测试。

## 12. G9/G10 — Cutover

- Shadow/Canary/Authority Switch；
- 跨仓合同 CI；
- 关闭 Legacy Writes；
- 删除第二真源和旁路。

## 13. G11 — Production-grade Recovery

- 连续 30 分钟 Soak，期间无错误且无无界资源增长；
- 多进程 kill；
- 网络分区/延迟/重复；
- Provider/Worker/DB/Artifact 故障；
- 备份到新实例恢复；
- 实测 RPO/RTO；
- Runbook 演练。

## 14. G12 — Final Acceptance

从干净环境：

1. 安装/启动全部服务；
2. 应用 Schema/Migration；
3. 运行 Contract/Integration Tests；
4. 运行真实 Provider smoke；
5. 运行 Codex Dev E2E；
6. 运行 DSH Dev E2E；
7. 运行 A2CM E2E；
8. 运行 Dev+A2CM 共享负载；
9. 运行 Crash/Restore 场景；
10. 扫描 Legacy/stub/Secret；
11. 生成最终 Evidence Manifest；
12. 由验收脚本根据证据决定 PASS/FAIL。

## 15. 进度汇报

每次汇报必须使用：

```yaml
overall: IN_PROGRESS|BLOCKED_*|COMPLETE
current_gate: Gx
passed_gates: []
failed_checks: []
completed_since_last: []
next_actions: []
external_blockers: []
evidence_refs: []
```

在 G12 前 `overall` 不得为 COMPLETE。
