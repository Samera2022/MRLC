# 14 — 需求追溯矩阵

## 1. 核心矩阵

| ID | MUST 需求 | Gate | 最低证据 |
|---|---|---|---|
| R-001 | Infra 是唯一正式真源 | G1/G10 | Writer 清单、拒绝 Legacy 写测试 |
| R-002 | 现有 Infra 必须先验证 | G1 | 功能矩阵与真实持久层报告 |
| R-003 | Event/State 本地事务含 Outbox | G2 | 崩溃点测试、DB 记录 |
| R-004 | Consumer Inbox 幂等 | G2 | 重复投递无副作用 |
| R-005 | Lease 使用 fencing | G2/G5 | 旧 Worker 写入被拒绝 |
| R-006 | 跨系统流程使用 Saga | G2 | Saga 状态与补偿测试 |
| R-007 | CCR 只做 Provider Gateway | G3/G10 | Writer 扫描、架构测试 |
| R-008 | 至少一个真实 Provider | G3 | request id、usage、trace |
| R-009 | Fast Cognition 与本地 176B 高质量认知 Profile 真实调用 | G3/G5 | Profile、候选 Backend、最终 Backend、回退原因、调用与结果证据 |
| R-010 | Frontier CONSULT 真实运行 | G3/G5 | Advice+整合决定 |
| R-011 | Frontier DELEGATE 真实运行 | G3/G5/G6 | Child/Worktree/Review |
| R-012 | Provider UNKNOWN 可对账 | G2/G3 | 故障注入和 reconciliation |
| R-013 | Codex 生产 Adapter | G4 | Contract Suite+E2E-01 |
| R-014 | DSH 生产 Adapter | G4 | Contract Suite+E2E-02 |
| R-015 | Worker 工具循环不上交 Runtime | G4 | Trace 与延迟证据 |
| R-016 | 跨角色/模型事件上交 Runtime | G4/G5 | NEED_* 场景 |
| R-017 | Role/Model/Harness 解耦 | G5 | 替换与架构测试 |
| R-018 | Task/Slot 状态正交 | G5 | Park/Resume 场景 |
| R-019 | Child Complete 必须 Review | G5 | Rework/Accept 测试 |
| R-020 | Fast Cognition 输出只是候选 | G5/G7 | 越权写入拒绝 |
| R-021 | Dev 完整真实 E2E | G6 | 13 场景与 E2E-01–04 |
| R-022 | A2CM 完整真实 E2E | G7 | 14 场景与 E2E-05–06 |
| R-023 | A2CM 无平行通用 Memory | G7/G10 | Writer/Store 扫描 |
| R-024 | A2CM 长期状态有提升门 | G7 | Candidate/Promotion 证据 |
| R-025 | Dev/A2CM 共享两 Slot | G7 | E2E-07 负载报告 |
| R-026 | 统一 UI/控制面 | G8 | UI/CLI E2E |
| R-027 | R3/R4 需用户授权 | G8 | Permission negative tests |
| R-028 | Secret 不进入 Prompt/Event/日志 | G8 | canary scan |
| R-029 | 跨仓合同版本化 | G9 | Contract CI 与版本清单 |
| R-030 | Legacy Writer 被删除/禁用 | G10 | 扫描、权限拒绝、E2E-10 |
| R-031 | 备份恢复到新实例 | G11 | E2E-09、RPO/RTO |
| R-032 | 进程/网络/重复/延迟混沌 | G11 | Chaos 报告 |
| R-033 | Runbook 实际演练 | G11 | 演练记录 |
| R-034 | 最终 E2E 不使用关键 Mock | G12 | 环境证明与依赖清单 |
| R-035 | 单一验收入口 | G12 | verify-completion 输出 |
| R-036 | G12 前不得 COMPLETE | 全程 | 状态报告历史 |

## 2. 完成审计

最终验收程序必须逐条解析 R-001–R-036，验证：

- 对应 Gate 已 PASS；
- Evidence 引用存在且哈希匹配；
- 证据来自正确环境；
- 没有 `waived`、`manual later`、`planned` 等绕过状态；
- 外部阻塞若仍存在，总状态只能是 `BLOCKED_EXTERNAL`，不能 COMPLETE。

## 3. 变更规则

新增 MUST 必须获得新 ID、Gate 和证据类型。删除或降低 MUST 必须由用户批准的 superseding DEC 完成；执行 Agent 不得自行把 MUST 改为 SHOULD。

## 4. 最终声明模板

```yaml
overall: COMPLETE
prd_version: 2.0
commit: ...
component_versions: {}
gates:
  G0: PASS
  G1: PASS
  G2: PASS
  G3: PASS
  G4: PASS
  G5: PASS
  G6: PASS
  G7: PASS
  G8: PASS
  G9: PASS
  G10: PASS
  G11: PASS
  G12: PASS
requirements_passed: 36
requirements_failed: 0
external_blockers: []
legacy_writers: []
critical_stubs: []
evidence_manifest: completion-evidence/manifest.json
```

只有验收程序和事实同时支持该声明时，才允许使用此模板。
