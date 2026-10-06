# 05 — Codex/DSH Worker Adapter

## 1. 目标

Codex 与 DSH 均作为真实 Worker Harness 接入统一 Runtime。二者保留内部工具循环和各自优势，但向上提供相同生命周期、事件和结果语义。

## 2. 标准 Worker Adapter

```text
capabilities() -> WorkerCapabilities
start(WorkerSessionSpec) -> WorkerHandle
attach(existing_handle) -> AttachResult
resume(session_id, ContextDelta) -> WorkerHandle
send_task(handle, TaskPackage) -> DispatchReceipt
request_park(handle, deadline) -> ParkResult
cancel(handle, reason) -> CancelResult
events(handle, cursor) -> WorkerEventStream
collect_result(handle) -> ReturnPackage
health(handle) -> WorkerHealth
```

Adapter 必须把 Harness 私有协议隔离在边界内；上层不得根据 Codex/DSH 私有字段编写业务分支。

## 3. WorkerSessionSpec

至少包含：

- project/session/task/role/profile；
- repo/worktree/cwd；
- model binding；
- ContextBundle ref；
- permissions；
- allowed MCP/Skills；
- environment references；
- lease/fencing token；
- event cursor；
- output/return contract。

Credential 只能以受控引用传递。

## 4. WorkerEvent

标准事件：

```text
STARTED
TOOL_CALL_STARTED / TOOL_CALL_FINISHED
PROGRESS
CHECKPOINTED
NEED_ROLE
NEED_EXPERT
NEED_USER
TASK_BLOCKED
PARK_READY / PARK_DENIED
READY_FOR_REVIEW
COMPLETED
FAILED
CANCELLED
HEARTBEAT
```

普通工具事件用于观测，不要求 Runtime 同步批准。`NEED_*`、Blocked、Review、Complete、Failed 改变工作流，必须由 Runtime 处理。

## 5. Codex Adapter

必须验证：

- 创建/复用真实 Codex Session；
- 传入任务、仓库和上下文；
- 读取结构化事件或可靠转换现有输出；
- 工具调用仍在 Codex 内执行；
- 进度、阻塞、完成可被 Runtime 识别；
- 断线后使用 cursor/handle 恢复；
- Park 时完成原子工具动作并产生 Checkpoint；
- Result 包含 patch/commit/test/log/artifact refs；
- Cancel 不把部分改动伪装成完成。

## 6. DSH Adapter

必须验证与 Codex 同样的标准合同，并额外记录 DSH 当前会话、模型、工具和恢复机制的映射。若 DSH 某项能力缺失，Adapter 可通过旁车或 Wrapper 补齐，但不得让 Runtime 出现 DSH 专属业务分支。

## 7. 工具与工作流边界

Worker 内部：

- 文件读取与搜索；
- edit/apply_patch；
- shell；
- Git 工作区操作；
- build/test/lint；
- Worker-scoped MCP；
- 调试循环。

Runtime：

- 创建/改变 Task Owner；
- 创建 Child 或 Frontier 请求；
- WAIT_USER/WAIT_ROLE；
- 权限与预算升级；
- Review/Rework/Accept；
- 资源租约和调度；
- 正式完成或失败。

## 8. 断线与重复事件

- 每个 WorkerEvent 有稳定 event_id、sequence 和 idempotency key；
- Adapter 重连从最后确认 cursor 继续；
- Runtime Inbox 去重；
- sequence 缺口触发补拉或 reconciliation；
- 乱序到达不得非法推进 Task；
- Worker handle 丢失时查询真实进程状态，不能立即重复启动同一写任务；
- 旧 Worker 的 fencing token 失效后不能提交结果。

## 9. Park/Resume

Park 只能在安全点：无未完成原子 Tool、未持有不可转移锁、Git/Artifact 状态已持久化、Checkpoint 可恢复。

`request_park` 可返回：

- `READY(checkpoint_ref)`；
- `DEFER(until_event)`；
- `DENY(reason, estimated_duration)`。

Runtime 不得在 Worker 声明 READY 前强制释放正在产生不可恢复副作用的 Slot；超时后可终止，但必须进入恢复流程。

## 10. Adapter 契约套件

同一套测试必须分别运行在 Codex 与 DSH：

- start/send/events/result；
- 工具循环；
- Need Expert；
- Need User；
- Block/Resume；
- Park/Resume；
- Cancel；
- Crash/Reattach；
- Duplicate/Out-of-order Events；
- Context Rollover；
- Permission Denial；
- Worktree isolation；
- 完整 Return Contract。

## 11. G4 验收

- Codex 与 DSH 均通过生产 Adapter 契约套件；
- 两者各自完成至少一个真实写代码任务；
- Runtime 不含 Harness 私有业务分支；
- Worker 普通工具不发生 Orchestrator round trip；
- 跨角色/模型请求确实上交 Runtime；
- 崩溃、重连、重复事件和 fencing 测试通过；
- 结果包能进入 Review，而非直接改变 Parent 完成状态。
