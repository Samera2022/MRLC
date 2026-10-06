# 02 — CCR 独立 Infra 迁移 PRD

## 1. 目标

将当前 CCR 后端中已经承担公共基础设施职责的部分迁移为独立 Infra，使 CCR 从“大型控制中心”收缩为 `Model Gateway / Router`。迁移以保留现有行为为优先，不从零重写。

## 2. 当前问题

CCR 同时承担：

- Provider 与模型路由；
- History / Session；
- MCP / Skills；
- DSH / Codex 接入；
- 部分 Worker 控制与配置；
- 高级模型请求。

这导致：

1. A2CM 或新 Orchestrator 想复用 History/MCP 时必须依赖 CCR 的业务边界。
2. 模型路由故障可能影响项目状态读取。
3. CCR 成为单体，无法独立演进 Memory、Scheduler 与 Gateway。
4. “模型调用”和“项目正式状态”被错误地绑定在同一所有权域。

## 3. 目标所有权

| 能力 | 迁移后 Owner |
|---|---|
| Raw History / Event Log | Infra |
| Session Registry / Snapshot | Infra |
| Project Bank / Memory / Retrieval | Infra |
| MCP Registry / Broker / ACL | Infra |
| Skills Registry / Versioning / Injection | Infra |
| Worker Adapter Contract | Agent Runtime + Infra Registry |
| Provider Credential / Model Endpoint / Fallback | CCR Model Gateway |
| Role Workflow / Expert approval | Agent Runtime / Application Policy |
| Shell / Git / Edit / Test loop | DSH / Codex |

## 4. 迁移原则

1. 先建立契约与观测，再迁移数据与调用。
2. 先双读校验，再单写切换；不得长期双写两套真源。
3. 每个模块都要记录：现有入口、依赖、持久化、异常语义、迁移映射、回滚点。
4. CCR 迁移结束后只能通过 Infra API 读取项目状态。
5. 任何兼容层必须有删除条件与期限，不能永久成为第二套架构。
6. 迁移不得要求 DSH/Codex 失去现有普通工具能力。

## 5. CCR 考古清单

### 5.1 History / Session

- 数据库与表结构；
- 会话 ID、项目 ID、对话 ID 的关系；
- 消息写入与排序；
- Resume / Fork / Archive 行为；
- 缓存、上下文 token、模型会话绑定；
- 崩溃后的恢复路径。

### 5.2 MCP / Skills

- MCP Server 与 Tool 注册方式；
- Credential 与 ACL；
- Tool 日志与失败重试；
- Skill 搜索、版本与注入；
- DSH/Codex 的调用协议。

### 5.3 Model Router

- Provider 配置；
- 模型别名与能力映射；
- Fallback 顺序；
- 超时、重试、熔断；
- 成本与速率限制；
- Streaming 与中止。

### 5.4 Worker 接入

- DSH/Codex 启动、恢复、事件、结果接口；
- 当前是否存在隐式全局状态；
- Tool Event 与 Workflow Event 的混用点；
- Harness 专有字段。

## 6. 目标 API

Infra 面向 CCR、Runtime 与 Worker 提供稳定接口：

```text
history.append(event)
history.query(filter)
sessions.create(spec)
sessions.snapshot(session_id)
sessions.resume(session_id)
mcp.resolve(tool, role, project)
skills.resolve(requirement, role, project)
artifacts.put/get
events.subscribe(cursor)
```

CCR Gateway 提供：

```text
models.resolve(capability, policy)
models.invoke(request)
models.cancel(invocation_id)
models.status(invocation_id)
models.usage(project_id)
```

`models.invoke` 不得直接写 Project Bank，也不得决定 Task 已完成。

## 7. Worker 调用边界

以下调用保留在 DSH/Codex 内部：

```text
read / search / shell / edit / apply_patch
git / build / test / local MCP / debug loop
```

以下事件上交 Runtime：

```text
REQUEST_ROLE
REQUEST_EXPERT
REQUEST_USER
TASK_BLOCKED
READY_FOR_REVIEW
COMPLETE
FAILED
```

判断标准不是调用是否昂贵，而是它是否改变角色、任务所有权或工作流阶段。

## 8. 分阶段迁移

### Phase C0 — Inventory

- 冻结隐式依赖增长；
- 建立调用图、数据表图与契约测试；
- 为 CCR 现有行为建立 Golden Trace。

### Phase C1 — Infra Skeleton

- 创建独立进程/包边界；
- 实现 Event Envelope、Session ID 与 Project ID；
- 引入 Adapter 兼容 CCR 旧接口。

### Phase C2 — History/Session 切换

- Infra 成为新写入 Owner；
- CCR 旧读路径与 Infra 双读对比；
- 对比通过后停止 CCR 自有写入。

### Phase C3 — MCP/Skills 切换

- Registry 与权限迁入 Infra；
- Worker 仍直接执行工具；
- Runtime 只接收跨角色事件与审计摘要。

### Phase C4 — Worker Contract

- DSH/Codex 使用标准 Adapter；
- 移除 CCR 对 Harness 内部循环的控制；
- 统一进度、阻塞、完成与失败事件。

### Phase C5 — CCR 收缩

- CCR 仅保留 Provider、Model Route、Fallback、Retry、Budget Telemetry；
- 删除已迁移模块的写接口；
- 保留只读兼容期后删除旧数据访问。

## 9. 回滚策略

- 每阶段必须存在 Feature Flag；
- 回滚只能切换 API 路由，不能把新事件丢弃；
- 双读不等于双写；若必须短时双写，Infra 为权威并记录对账结果；
- Schema Migration 必须向前兼容至少一个版本；
- 回滚后产生的新 CCR 数据必须通过单次受控 Import 回填，而非无限同步。

## 10. 验收标准

- 关闭 CCR 后，History/Session/MCP/Skills/Project Bank 仍可使用；
- 关闭 Infra 时，CCR Gateway 可以明确失败，但不得返回伪造的项目状态；
- DSH 与 Codex 使用同一 Worker Contract；
- 普通工具调用不会经过 Orchestrator round trip；
- 模型 Fallback 不会改变 Task Owner；
- 所有旧 CCR 状态可被迁移校验，关键字段无丢失；
- 迁移后代码中不存在新的 `CCRHistoryStore`、`CCRProjectMemory` 等正式实现。

