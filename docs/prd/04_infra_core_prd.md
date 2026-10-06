# 04 — Infra Core PRD

## 1. 定位

Infra 是应用无关的公共基础设施层。它知道 Project、Session、Task、Event、Record、Capability、Resource 和 Access Policy，但不知道“PM 应该怎么做产品”或“A2CM 应该如何维持人格”。

## 2. 模块清单

```text
infra/
├── identity/          # project/session/task/role/resource ids
├── events/            # append-only log, subscription, replay
├── history/           # message/tool/model/runtime history
├── sessions/          # registry, snapshot, restore, retention
├── memory/            # episodic/semantic/summary/consolidation
├── retrieval/         # semantic/BM25/RRF/temporal/graph/rerank
├── evidence/          # claim/evidence/provenance
├── project_bank/      # ISS/DEC/LES/PRG
├── artifacts/         # files, reports, snapshots, result packages
├── mcp/               # registry, broker, ACL, audit
├── skills/            # registry, version, resolution, injection
├── capabilities/      # capability metadata and candidates
├── resources/         # model/slot/lease/budget telemetry
├── model_gateway/     # CCR adapter boundary
├── workers/           # DSH/Codex/native adapter registry
├── context/           # projection and context bundle assembly
└── policy_hooks/      # auth, approval, budget, retention hooks
```

## 3. 数据真源与一致性

### 3.1 强真源

- Raw Event Log；
- Project Bank；
- Session Registry；
- Task/Dependency Registry；
- Resource Lease；
- Artifact metadata；
- Change Provenance。

### 3.2 可重建派生数据

- Ready Queue；
- Materialized `open_issues.md`；
- Project Summary；
- 检索索引；
- Dashboard 指标；
- Role Context View。

派生数据损坏时应从强真源重建，不能反过来作为覆盖依据。

## 4. ID 与引用

所有跨模块对象使用稳定 ID，不把路径、模型名或显示名作为主键。

```text
prj_   project
ses_   logical session
tsk_   task
rel_   delegation relation
evt_   event
inv_   model/tool invocation
art_   artifact
chg_   change record
lease_ resource lease
```

Project Bank 保留人类可读编号：`ISS-0042`、`DEC-0031`、`LES-0017`、`PRG-0088`。

## 5. Event Store

Event Store 必须：

- append-only；
- 支持项目内单调序号；
- 支持 idempotency key；
- 记录 causation/correlation；
- 支持按 Project/Session/Task/Actor/Type 查询；
- 支持从 cursor 订阅；
- 支持 Replay 与 Snapshot 对账。

Event Store 不保证每个模型输出正确，只保证当时发生的事实不被静默改写。

## 6. Session Registry

```yaml
session_id: ses_...
project_id: prj_...
application_id: dev|a2cm
role_id: ...
profile_version: ...
runtime_adapter: dsh|codex|native|remote
model_binding: ...
lifecycle: live|parked|archived|purged
task_state: ...
slot_state: ...
snapshot_ref: ...
context_tokens: ...
last_active_at: ...
```

逻辑 Session 与物理 Slot 分离。Session 即使 Parked 也必须保持身份、任务与恢复指针。

## 7. Capability Registry

Capability 记录候选 Backend，不直接决定最终路由。

```yaml
capability_id: deep_reasoning
candidates:
  - backend: local_176b
    quality_class: high
    cost_class: local_expensive
  - backend: frontier
    quality_class: frontier
    cost_class: api_high
constraints: [supports_structured_output]
```

Routing Policy 结合 Profile、权限、预算、可用性、上下文长度与延迟目标做选择。

## 8. MCP 与 Skills

Infra-MCP 负责 Registry、Credential Reference、ACL、审计与 Session Binding。实际 Tool 调用由 Worker 发起并执行。

Infra-Skills 负责：

- Skill 元数据与版本；
- 角色/任务匹配；
- 权限与依赖检查；
- 注入引用；
- 使用审计。

Skill 内容不得自动获得高于调用 Role 的权限。

## 9. Artifact Store

Artifact 包括：代码补丁、报告、测试日志、快照、Decision Packet、Conflict Package、Child Result。

每个 Artifact 必须记录：

- creator；
- project/task/session；
- content hash；
- MIME/type；
- source refs；
- retention；
- sensitivity；
- immutable version。

## 10. Context Service

Context Service 输入：

```text
project + role + task + profile + token_budget + purpose
```

输出：

```text
ContextBundle
├─ required facts
├─ bank records
├─ retrieved memories
├─ recent events
├─ artifacts
├─ unresolved conflicts
├─ permissions
└─ provenance manifest
```

Context Service 必须支持 token 预算、敏感字段过滤、去重、时效标记与来源引用。

## 11. Model Gateway Boundary

Infra 可保存模型资源与调用审计，但具体 Provider/Fallback 由 CCR Adapter 完成。

调用请求至少包含：

```yaml
capability: ...
mode: tool|consult|delegate
context_bundle_ref: ...
output_contract: ...
budget_policy: ...
timeout_policy: ...
idempotency_key: ...
```

## 12. 权限模型

权限判断至少包含：

- actor role；
- application profile；
- project policy；
- action；
- target resource；
- reversibility/risk；
- user-granted authority；
- budget。

默认拒绝跨项目读取、生产写入、数据删除、付费、公开发布与不可逆迁移。

## 13. 可用性与恢复

- Event append 成功后才能确认状态迁移；
- Snapshot 失败不应丢失 Event；
- Scheduler 可从 Event + Snapshot 恢复；
- Model Gateway 暂时不可用时，任务进入明确 BLOCKED 状态；
- MCP/Worker 崩溃必须释放过期 Lease；
- 所有重试必须使用 idempotency key。

## 14. API 版本

- 所有持久化 Schema 与跨进程 API 明确版本；
- 新字段优先可选；
- 消费者必须忽略未知非关键字段；
- 破坏性变更通过新版本与迁移工具发布；
- Event 类型只能新增，不能改变历史语义。

## 15. 验收标准

- Dev/A2CM 使用同一 Infra 实例并保持项目隔离；
- 关闭任一应用不会损坏另一应用的状态；
- Event Replay 可恢复 Task/Session/Lease 的一致状态；
- Context Bundle 有完整 provenance manifest；
- MCP/Skills/Model 调用均有 actor、policy 与结果记录；
- Project Bank 与 Memory 的权威级别不会混淆；
- Infra 核心代码不包含 `PM`、`Engineer`、`Companion` 的业务分支。

