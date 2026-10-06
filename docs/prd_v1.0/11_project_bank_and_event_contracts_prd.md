# 11 — Project Bank 与 Runtime Event Contracts PRD

## 1. Project Bank 定位

Project Bank 是比普通 Memory 更“硬”的正式项目状态层：

```text
Raw History    = 当时发生了什么
Project Bank   = 项目正式承认了什么
Long-term Memory = 系统从历史中总结出了什么
```

Agent 可以说错，History 仍保留；Memory 可以重新 Consolidate；正式 DEC 只能被新 DEC supersede。

## 2. Record Families

### ISS — Issue

未决问题、阻塞、歧义、风险。

状态：

```text
OPEN → IN_ANALYSIS → WAIT_PM | WAIT_USER
→ RESOLVED | WONT_FIX | DUPLICATE
```

Resolved Issue 从 `open_issues` Materialized View 消失，但底层记录不删除。

### DEC — Decision

正式决定、理由、权威、替代方案与影响。DEC 不可原地改写；变更通过新 DEC 的 `supersedes`。

### LES — Lesson

跨任务有长期价值的经验、约束、反模式与建议。LES 需要来源，不等于一次模型感想。

### PRG — Progress

里程碑、完成内容、测试/Artifact 与当前状态。PRG 描述进展，不替代 Git/CHG。

## 3. 通用字段

```yaml
record_id: ISS-0042
project_id: prj_...
title: ...
status: ...
created_by: ...
created_at: ...
updated_at: ...
authority: pm|engineer|user|policy
source_event_refs: []
related_records: []
artifact_refs: []
```

## 4. Issue Schema

```yaml
issue_id: ISS-0042
description: ...
blocking: hard|soft|none
blocked_task_ids: []
decision_owner: pm|engineer|user
auto_decidable: true|false
reversible: true|false
risk_tags: []
status: WAIT_USER
deadline: optional
resolved_by: optional DEC-0031
```

## 5. PM-first 决策流

1. Worker/Agent 创建 ISS；
2. 技术实现问题由 Engineer/Technical Authority 处理；
3. 产品/范围问题送 PM；
4. PM 优先依据现有 Requirement、DEC、用户授权自行判断；
5. PM 无法负责决定时才请求用户；
6. 决定形成 DEC；
7. ISS 标记 RESOLVED 并引用 DEC；
8. Runtime 发送 `ISSUE_RESOLVED`，解除关联 Task 阻塞；
9. Resume 时把 DEC 作为 Context Delta 注入。

## 6. 一小时 fallback

`WAIT_USER` 后一小时无响应，只有同时满足下列条件才可 PM 自动决定：

- `auto_decidable=true`；
- 可逆；
- 不涉及用户数据破坏；
- 不付费或不突破预算；
- 不公开部署；
- 不改变用户已明确的核心需求；
- 不产生外部承诺；
- PM 具备足够现有上下文。

自动决定必须记录 timeout、替代方案、理由、风险与回滚方式。

以下始终 `WAIT_USER`：删除/覆盖数据、生产变更、付费、公网发布、敏感信息外发、不可逆 Migration、重大需求删除、法律/安全高风险动作。

## 7. 因果链

推荐完整链路：

```text
User Requirement
  → ISS
  → DEC
  → CHG
  → Git Commit
  → PRG
  → LES
```

不是每个任务都必须产生全部记录，但已有记录必须双向可追溯。

## 8. Event Envelope

```yaml
event_id: evt_...
schema_version: 1
project_id: prj_...
sequence: 12345
occurred_at: ...
recorded_at: ...
actor:
  type: user|role|worker|tool|system
  id: ...
session_id: optional
task_id: optional
event_type: ...
payload: {}
correlation_id: ...
causation_id: ...
idempotency_key: ...
```

## 9. 事件族

### Session

`SESSION_CREATED`、`SESSION_BOUND`、`SESSION_PARKED`、`SESSION_RESUMED`、`SESSION_SNAPSHOTTED`、`SESSION_ARCHIVED`。

### Scheduler/Slot

`SLOT_REQUESTED`、`SLOT_GRANTED`、`PARK_REQUESTED`、`PARK_ACCEPTED`、`PARK_DEFERRED`、`PARK_DENIED`、`LEASE_RELEASED`、`LEASE_EXPIRED`。

### Task/Delegation

`TASK_CREATED`、`TASK_STATE_CHANGED`、`DELEGATION_CREATED`、`CHILD_PROGRESS`、`CHILD_COMPLETE`、`REVIEW_ACCEPTED`、`REVIEW_REWORK`。

### Frontier

`FRONTIER_CONSULT_REQUESTED/RETURNED`、`FRONTIER_DELEGATE_REQUESTED/STARTED/RETURNED`、`FRONTIER_REJECTED_BY_POLICY`。

### Bank

`ISSUE_CREATED`、`ISSUE_WAIT_USER`、`DECISION_RECORDED`、`ISSUE_RESOLVED`、`DECISION_SUPERSEDED`、`LESSON_RECORDED`、`PROGRESS_RECORDED`。

### Code

`WRITE_INTENT_REGISTERED`、`CHANGE_STARTED`、`STALE_TARGET_DETECTED`、`CONFLICT_PACKAGE_CREATED`、`CHANGE_INTEGRATED`。

## 10. 幂等与顺序

- Producer 对可重试操作提供 idempotency key；
- Consumer 按 event_id 去重；
- Project 内 sequence 用于重建顺序；
- 跨项目不要求全局顺序；
- 晚到事件必须记录 occurred_at/recorded_at 差异；
- 不允许通过覆盖旧 Event 修正事实，修正使用补偿 Event。

## 11. Replay 与 Snapshot

Snapshot 记录 `last_applied_sequence`。恢复时加载 Snapshot，再重放后续 Event。

必须定期执行：

- Snapshot 与 Replay 结果对账；
- Materialized View 重建；
- Lease/Queue/Task 派生状态一致性；
- Project Bank 引用完整性。

## 12. Crash Semantics

- Agent ACTIVE 崩溃：Task 进入 SUSPENDED/BLOCKED_RESOURCE，保留最后 Artifact 与 Event。
- Scheduler 崩溃：Lease 到期后回收；从 Snapshot + Event 恢复。
- Child orphan：停止新增预算，等待重新归属或取消。
- DEC 写入成功但通知失败：Replay `DECISION_RECORDED` 后重新发布派生通知。
- 模型响应不确定：用 invocation id 查询，不盲目重复付费调用。

## 13. 查询 API

```text
bank.get(record_id)
bank.query(type, status, relations)
bank.open_issues(project_id)
bank.record_decision(input)
bank.supersede(old_decision, new_decision)
events.read(project_id, cursor, filters)
events.subscribe(project_id, cursor)
events.replay(project_id, from_sequence)
```

## 14. 验收标准

- Resolved ISS 不再出现在 Open View，但可由 DEC 回溯；
- DEC 无原地编辑路径；
- 一小时 fallback 的安全例外不可被 aging 绕过；
- Blocked Task 在 ISSUE_RESOLVED 后恢复为 RUNNABLE；
- Event Replay 重建出一致 Bank/Task/Session 状态；
- 所有 Frontier DELEGATE、CHG 与 Commit 可关联任务与决定。

