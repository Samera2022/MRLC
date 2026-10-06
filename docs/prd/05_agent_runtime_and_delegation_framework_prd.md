# 05 — Agent Runtime 与 Delegation Framework PRD

## 1. 定位

最初称为“通用 PM–Engineer”的部分，正式命名为：

```text
Agent Runtime Core
        +
Delegation Framework
```

PM–Engineer 只是 Delegation Framework 的第一个 Workflow Template，不是底层对象模型。

## 2. 为什么不是“后端 + 两个前端”

Dev 与 A2CM 的差异不只在 UI。它们会改变 Role、Prompt、Context、Task Schema、权限、验收、Memory Projection、Expert Policy 与 Domain State。因此应采用 Plugin/Profile，而不是把它们叫作前端。

真正的前端只是 TUI/Web UI；应用插件属于业务层。

## 3. Runtime 核心对象

### 3.1 RoleDefinition

```yaml
role_id: ...
display_name: ...
capabilities: []
permissions: []
context_projection: ...
session_policy: persistent|task_scoped|ephemeral
default_model_policy: ...
```

### 3.2 Task

```yaml
task_id: tsk_...
project_id: prj_...
kind: domain-defined
owner_session_id: ses_...
state: ...
priority_class: ...
weight: ...
acceptance_contract: ...
artifact_refs: []
```

### 3.3 DelegationRelation

```yaml
relation_id: rel_...
parent_task_id: ...
owner_session_id: ...
executor_session_id: ...
relation_type: implement|consult|review|research|analyze
dependency: hard_blocking|soft_blocking|async|speculative
authority: ...
return_contract: ...
review_policy: ...
```

### 3.4 LogicalSession

持久身份和上下文连续性，不等于模型进程、KV Cache 或 Slot。

### 3.5 Invocation

一次模型、Tool、Agent Tool 或 Frontier 请求。Invocation 是执行记录，不自动获得 Task 所有权。

## 4. 角色与资源解耦

Runtime 必须允许：

- `dev.pm` 与 `dev.engineer` 都由 176B 承载，但属于不同 Logical Session；
- 同一 `dev.engineer` 在不同项目绑定 DSH 或 Codex；
- `a2cm.memory_judge` 由 27B 承载，以 Agent Tool 方式调用；
- `deep_reasoning` 根据策略路由到 176B 或 Frontier；
- Frontier 在 CONSULT 时不是 Executor，在 DELEGATE 时成为 Child Executor。

不得出现：

```text
class PM(Model176B)
class Engineer(Model176B)
```

应采用 `RoleDefinition + Session + BindingPolicy`。

## 5. 通用委派协议

```text
Owner creates Delegation
        ↓
Runtime validates authority / budget / dependency
        ↓
Executor receives task-scoped ContextBundle
        ↓
Executor works and emits progress
        ↓
Executor COMPLETE + ReturnPackage
        ↓
Owner REVIEW
   ├─ ACCEPT
   ├─ REWORK
   ├─ PARTIAL_ACCEPT
   └─ ESCALATE
```

`COMPLETE` 只表示 Executor 声称已完成；只有 Owner/Acceptance Authority 才能 `ACCEPT`。

## 6. Workflow Templates

### 6.1 Owner–Executor

最小通用模板，定义任务所有权和验收权。

### 6.2 PM–Engineer

Dev 语义模板：PM 拥有需求与功能验收权，Engineer 拥有技术实现权。

### 6.3 Parent–Child

任意 Agent 将子任务委派给 Child；支持 Blocking/Async/Speculative。

### 6.4 Consult–Integrate

Requester 保留 Task 所有权，Consultant 返回 Advice，Requester 负责整合。

### 6.5 Delegate–Review

Owner 将 Subtask 所有权交给 Executor；Executor 返回可验收产物，Owner Review。

## 7. Profile 与 Plugin 契约

### Profile 声明

- 角色；
- Prompt；
- Capability 候选；
- 权限；
- Context Projection；
- Session Policy；
- 默认 Workflow；
- UI Label。

### Policy 实现

- Delegate decision；
- Completion/Acceptance；
- Expert escalation；
- User escalation；
- Budget；
- Retention；
- Domain state promotion。

### Adapter 实现

- 外部 Harness；
- Domain Engine；
- Tool/Model Provider；
- Git/Test；
- Self/Other/Emotion 等认知模块。

## 8. Agent-as-a-Tool

Agent Tool 是一次受限、结构化、无独立长期任务所有权的认知调用。

```text
invoke(capability, input, context_refs, output_schema)
→ output + confidence + evidence_refs + warnings + usage
```

默认特性：

- ephemeral 或短 Task-scoped Session；
- 无 Project Bank 写权限；
- 无自主子委派权；
- 只能返回结构化结果；
- 调用方负责解释、验证与采取行动。

27B 的主要位置是 Agent Tool/Fast Cognition，但该绑定由 Profile 决定，不写死在 Core。

## 9. Runtime 事件

核心事件包括：

```text
TASK_CREATED / TASK_STATE_CHANGED
SESSION_CREATED / PARKED / RESUMED / ARCHIVED
DELEGATION_CREATED / ACCEPTED / REJECTED
CHILD_PROGRESS / CHILD_COMPLETE
REVIEW_ACCEPTED / REVIEW_REWORK
CONSULT_REQUESTED / CONSULT_RETURNED
DELEGATE_REQUESTED / DELEGATE_RETURNED
USER_INPUT_REQUIRED
```

每个状态变化必须先写 Event，再更新投影视图。

## 10. 错误语义

- Executor 启动失败：Delegation `FAILED_TO_START`，Task 仍归 Owner。
- Executor 中途崩溃：可恢复则 `SUSPENDED`，不可恢复则 `FAILED` 并返回部分 Artifact。
- Return Contract 不满足：不得标记 ACCEPT，进入 REWORK 或 FAILED_VALIDATION。
- Owner 消失：Child 完成后进入 `WAIT_OWNER_REVIEW`，Family Reservation 超时后释放 Slot，但保留结果。
- Profile 卸载：已有 Session 固定到创建时的 Profile Version，除非执行显式 Migration。

## 11. 扩展点

Core 允许注册：

- RoleProvider；
- TaskSchema；
- ProjectionPolicy；
- DelegationPolicy；
- AcceptancePolicy；
- ResourcePolicy；
- UI Renderer；
- Domain State Adapter。

扩展点不得绕过 Event、权限与审计。

## 12. 验收标准

- PM–Engineer 可以作为模板加载而非硬编码类；
- A2CM 使用不同 Role 名称复用同一 Delegate/Review 生命周期；
- 新 Plugin 不修改 Core 即可定义新 Task 与 Projection；
- Agent Tool 与 Child Agent 在所有权、Session、权限上可明确区分；
- 同一 176B 可同时承载多个独立 Logical Session；
- 每次委派有 Return Contract 与 Review 结果。

