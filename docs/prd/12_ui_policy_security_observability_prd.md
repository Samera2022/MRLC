# 12 — UI、Policy、安全与可观测性 PRD

## 1. 统一 UI

用户只面对一个统一 TUI/Web UI。默认展示产品语义，不展示底层 Provider、Harness 或传输细节。

主视图包含：

- 当前 Project/Milestone；
- PM、Engineer、A2CM 等 Logical Session 状态；
- 正在运行/排队/阻塞的 Task；
- Open ISS 与等待用户的问题；
- Child/Frontier 进度；
- 验收与近期 PRG；
- 预算概览。

Debug View 才展开：Model、Slot、Cache、Provider、Harness、Event、Context Manifest 与调用成本。

## 2. 关键交互

### Frontier 模式控制

- 项目级 `allow_frontier_delegation` 开关；
- 单次调用清晰标记 CONSULT/DELEGATE；
- 显示预算、权限与 Parent Owner；
- 可取消未完成 Child；
- 不把 CONSULT 渲染成“高级模型已接管任务”。

### Pending User Decisions

- 显示 ISS、影响、可逆性、默认/fallback；
- 明确一小时倒计时只适用于 auto-decidable；
- 危险操作显示“不会自动决定”。

### Scheduler

- 展示 Session Task State 与 Slot State；
- 区分 Waiting、Blocked、Parked；
- 提供手动 Priority/Weight 调整但记录审计。

## 3. Authority Model

| Authority | 典型权力 |
|---|---|
| User | 高风险、不可逆、外部承诺、预算上限、核心需求 |
| PM/Product | Scope、功能优先级、Acceptance、可逆产品决策 |
| Engineer/Technical | 架构实现、技术方案、测试、Expert 使用 |
| Runtime/Resource | Slot、并发、预算执行、重试、熔断 |
| Plugin Policy | 领域状态提升与上下文投影 |

任何 Role 只能在其 Authority 内创建正式 DEC。

## 4. Risk Classes

```text
R0 read-only / analysis
R1 reversible local change
R2 significant but recoverable project change
R3 external side effect or sensitive access
R4 destructive / irreversible / financial / public
```

R0/R1 可按 Policy 自动执行；R2 需要明确 Authority；R3/R4 默认用户确认。风险分级不能仅由模型自报，必须结合 Action/Target Policy。

## 5. Context 与数据安全

- 默认最小披露；
- Cross-project deny by default；
- Frontier 请求包含 Context Manifest；
- Credential 只以引用形式传递，不进入 Prompt/History；
- 敏感 Artifact 有 Retention 与导出策略；
- Debug View 仍应遮蔽 Secret；
- Child 只能访问声明的 Project/Task Scope。

## 6. Budget Policy

预算维度：

- API 金额；
- Token；
- 并发；
- 每 Task/Project/日；
- Frontier CONSULT/DELEGATE；
- 本地 176B Slot 时间；
- Speculative 工作比例。

软阈值触发降级、通知或延迟；硬阈值阻止新调用，但不应中断正在执行的不可安全中断事务。

## 7. 审计

必须审计：

- 权限检查输入与结果；
- 用户批准/拒绝；
- PM fallback；
- Frontier mode 与预算；
- Context Manifest；
- Project Bank 写入；
- Worktree/CHG/Commit；
- 生产/公网/数据动作；
- 手工 Scheduler 干预。

审计记录只追加，支持导出与查询。

## 8. 可观测性

### Platform

- Event append latency/error；
- Snapshot/replay duration；
- Queue wait/slot utilization；
- Worker/Model availability；
- Lease leak；
- Context assembly latency；
- Retrieval quality/latency。

### Product

- Task completion/acceptance/rework；
- Open ISS age；
- User wait time；
- Frontier adoption/acceptance；
- Conflict/rebase rate；
- Memory retrieval usefulness；
- A2CM interactive latency。

### Cost

- per project/task/model/mode；
- accepted artifact cost；
- wasted speculative cost；
- retry duplication；
- local vs cloud resource utilization。

## 9. 告警

- WAIT_USER 超过阈值；
- R3/R4 动作未见用户授权；
- Event/Bank 引用断裂；
- Slot/Lease 泄漏；
- Child 无 Parent；
- Frontier 预算异常；
- Context 大幅膨胀；
- 同一文件反复冲突；
- Snapshot 对账失败；
- Memory/Bank 权威冲突。

## 10. 故障降级

- Frontier 不可用：回本地 176B 或保持 BLOCKED，不伪装成功；
- 27B 不可用：Primary 可直接完成必要判断，但记录降级；
- 176B Pool 不可用：保留 Queue/Session，UI 仍可查看项目状态；
- Retrieval 不可用：只使用明确的 Recent/Bank Context，并提示证据不完整；
- Worker 不可用：Task Blocked Resource，可切换 Adapter 时保留 Task/Artifact；
- UI 断开不影响后台任务，但高风险确认保持阻塞。

## 11. 验收标准

- 普通用户可理解当前谁在做什么、为什么等待；
- Debug 信息足以重放一次 Frontier/Child/Scheduler 决策；
- Secret 不出现在 Prompt/Event 明文；
- R3/R4 无自动越权路径；
- 预算可以按 CONSULT/DELEGATE 分别限制；
- 故障降级不会造成假完成或双重调用。

