# 15 — 参考目录、配置与 API

## 1. 目的

本文给出实现导向的参考形态，用于消除命名与边界歧义。字段可随实现语言调整，但所有权、调用方向与安全语义不得改变。

## 2. 推荐 Monorepo 结构

```text
platform/
├── infra/
│   ├── identity/
│   ├── events/
│   ├── history/
│   ├── sessions/
│   ├── memory/
│   ├── retrieval/
│   ├── evidence/
│   ├── project_bank/
│   ├── artifacts/
│   ├── mcp/
│   ├── skills/
│   ├── resources/
│   └── gateways/
├── runtime/
│   ├── roles/
│   ├── capabilities/
│   ├── tasks/
│   ├── sessions/
│   ├── delegation/
│   ├── scheduler/
│   ├── context/
│   └── policies/
├── templates/
│   ├── owner_executor/
│   ├── pm_engineer/
│   ├── parent_child/
│   ├── consult_integrate/
│   └── delegate_review/
├── plugins/
│   ├── dev/
│   │   ├── profile/
│   │   ├── policies/
│   │   ├── schemas/
│   │   ├── adapters/
│   │   └── ui/
│   └── a2cm/
│       ├── profile/
│       ├── policies/
│       ├── schemas/
│       ├── adapters/
│       └── ui/
├── adapters/
│   ├── ccr/
│   ├── dsh/
│   ├── codex/
│   ├── strata/
│   └── frontier/
├── ui/
├── migrations/
└── tests/
```

若现有 CCR/A2CM 位于独立 Repo，可先以版本化 API/SDK 连接，不要求第一阶段立即合并 Monorepo。

## 3. Runtime 配置

```yaml
runtime:
  event_schema_version: 1
  default_profile: dev.v1
  scheduler:
    pools:
      local_176b:
        active_capacity: 2
        cooperative_park: true
        family_reservation_seconds: 90
        return_credit_seconds: 120
    anti_starvation:
      aging_enabled: true
      priority_ceiling: true
  frontier:
    allow_frontier_delegation: false
    max_delegate_depth: 1
    max_concurrent_delegates: 2
  project_bank:
    user_fallback_after: 1h
    dangerous_actions_never_fallback: true
```

时间值是默认建议，应可配置，但安全语义不可关闭。

## 4. Dev Profile 示例

```yaml
profile_id: dev.v1
plugin: dev
roles:
  pm:
    role_id: dev.pm
    session_policy: persistent
    capabilities: [requirements, planning, functional_acceptance]
    model_policy: local_176b
    context_projection: dev_pm_v1
  engineer:
    role_id: dev.engineer
    session_policy: persistent
    capabilities: [architecture, coding, debugging, technical_review]
    model_policy: local_176b
    runtime_candidates: [dsh, codex]
    context_projection: dev_engineer_v1
  fast_tool:
    role_id: dev.fast_tool
    session_policy: ephemeral
    model_policy: local_27b
permissions:
  dev.pm: [bank_decide_product, accept_functional, request_user]
  dev.engineer: [repo_write, run_tests, delegate, frontier_consult]
policies:
  technical_acceptance: dev_technical_v1
  functional_acceptance: dev_functional_v1
```

项目级配置可打开：

```yaml
overrides:
  frontier:
    allow_frontier_delegation: true
  roles:
    engineer:
      permissions: [repo_write, run_tests, delegate, frontier_consult, frontier_delegate]
```

## 5. A2CM Profile 示例

```yaml
profile_id: a2cm.v1
plugin: a2cm
roles:
  primary:
    role_id: a2cm.primary_cognition
    session_policy: persistent
    model_policy: local_176b
    context_projection: a2cm_primary_v1
  fast_tool:
    role_id: a2cm.fast_cognition
    session_policy: ephemeral
    model_policy: local_27b
  expert:
    role_id: a2cm.deliberation_expert
    session_policy: task_scoped
    model_policy: frontier
policies:
  belief_promotion: a2cm_belief_v1
  memory_need: a2cm_memory_need_v1
  expert_integration: a2cm_expert_integration_v1
adapters:
  self_model: a2cm_self_v1
  other_model: a2cm_other_v1
  relationship: a2cm_relationship_v1
  emotion: a2cm_vad_v1
```

## 6. 核心服务接口

### EventService

```text
append(event, idempotency_key) -> AppendReceipt
read(project_id, cursor, filters) -> EventPage
subscribe(project_id, cursor) -> EventStream
```

### SessionService

```text
create(SessionSpec) -> Session
bind_runtime(session_id, RuntimeBinding) -> Binding
snapshot(session_id) -> ArtifactRef
park(session_id, reason) -> ParkResult
resume(session_id, ContextDelta) -> ResumeResult
archive(session_id) -> ArchiveResult
```

### TaskService

```text
create(TaskSpec) -> Task
transition(task_id, expected_state, target_state, reason) -> Task
add_dependency(parent, child, dependency_type) -> Relation
```

### DelegationService

```text
delegate(DelegationSpec) -> DelegationRelation
report_progress(relation_id, Progress)
complete(relation_id, ReturnPackage) -> ReviewRequest
review(relation_id, ReviewDecision) -> RelationState
```

### ContextService

```text
build(project_id, role_id, task_id, purpose, token_budget)
  -> ContextBundle
```

### FrontierService

```text
consult(ConsultRequest) -> AdvicePackage
delegate(DelegateRequest) -> ChildHandle
status(child_handle) -> ChildStatus
cancel(child_handle, reason) -> CancelResult
```

## 7. CONSULT 请求样例

```yaml
request_id: inv_1001
mode: CONSULT
requester_session_id: ses_engineer_01
task_id: tsk_cuda_bug
capability: cuda_debugging
question: explain the likely race and compare two fixes
context_bundle_ref: art_ctx_91
output_contract: technical_advice_v1
budget_policy: frontier_normal
```

返回只产生 `AdvicePackage`，Task Owner 不变。

## 8. DELEGATE 请求样例

```yaml
request_id: inv_1002
mode: DELEGATE
owner_session_id: ses_engineer_01
parent_task_id: tsk_cuda_bug
subtask:
  objective: implement and test the synchronization fix
  scope: [src/cuda/scheduler.cu, tests/test_scheduler.py]
dependency: HARD_BLOCKING
return_contract:
  required: [patch, test_results, risk_notes]
runtime:
  adapter: codex
  isolated_worktree: true
budget_policy: frontier_delegate_high
```

Runtime 必须生成 `child_task_id`、`child_session_id`、`relation_id`、Worktree 与 Branch。

## 9. Worker Event 样例

```yaml
event_type: READY_FOR_REVIEW
session_id: ses_frontier_child_03
task_id: tsk_cuda_fix_child
payload:
  return_package_ref: art_ret_300
  change_id: CHG-0192
  branch: agent/CHG-0192
  tests:
    - name: test_scheduler
      status: passed
```

这不会直接变更 Parent Task 为 COMPLETED。

## 10. Issue Unblock 样例

```text
Engineer → ISS-0042 (BLOCKED_ISSUE)
PM → WAIT_USER
User or safe timeout fallback → DEC-0031
ISS-0042 → RESOLVED
Event: ISSUE_RESOLVED(ISS-0042, DEC-0031)
Task: BLOCKED_ISSUE → RUNNABLE
Session resume delta includes DEC-0031
```

## 11. 版本与兼容

- Profile、Policy、Adapter、Event Schema 独立版本；
- Session 固定创建时版本；
- 新任务使用当前版本；
- Session 迁移必须显式、可审计、可回滚；
- Adapter 可兼容旧 CCR/DSH/Codex，但 Domain 代码不得读取旧专有格式。

## 12. 最小垂直切片

首个可运行切片建议只实现：

1. 单项目；
2. Dev PM + Engineer 两个 176B Logical Session；
3. capacity=2；
4. Event/Session/Task 真源；
5. 一个 DSH 或 Codex Adapter；
6. Frontier CONSULT；
7. ISS/DEC；
8. 简单 UI 状态页。

第二切片再加入 DELEGATE + Child + Worktree；第三切片加入统一 Memory 与 A2CM。该顺序不改变最终架构，但降低一次性迁移风险。

