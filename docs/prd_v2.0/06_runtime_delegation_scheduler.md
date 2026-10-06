# 06 — Agent Runtime、Delegation 与 Scheduler

## 1. Core 对象

- RoleDefinition；
- CapabilityDefinition；
- ProfileVersion；
- LogicalSession；
- Task；
- Dependency；
- DelegationRelation；
- ContextBundle；
- ReturnContract/ReturnPackage；
- ReviewDecision；
- ResourcePool/Lease；
- Invocation/Usage；
- PolicyDecision。

Core 禁止出现 Dev/A2CM 特有条件分支。

## 2. Task 状态

```text
DRAFT → READY → RUNNING
RUNNING → BLOCKED_CHILD | BLOCKED_ROLE | BLOCKED_USER | BLOCKED_RESOURCE
BLOCKED_* → READY
RUNNING → READY_FOR_REVIEW
READY_FOR_REVIEW → ACCEPTED | REWORK | REJECTED
ACCEPTED → COMPLETED
* → CANCELLED | FAILED
```

状态转换使用 CAS、operation_id 和 Domain Event。`Worker COMPLETED` 只能触发 `READY_FOR_REVIEW` 或 ReturnPackage，不得绕过验收。

## 3. Slot 状态

```text
UNBOUND | STARTING | ACTIVE | PARK_REQUESTED | PARKED
| RESUMING | DRAINING | FAILED
```

Task State 与 Slot State 正交。BLOCKED Task 可以 Park；ACTIVE Task 也可能暂时等待原子 Tool 完成而不能 Park。

## 4. Delegation

```text
delegate(owner, executor_spec, subtask, dependency, return_contract)
```

必须原子创建或通过 Saga 收敛创建：Child Task、Child Session、Relation、ContextBundle、权限、预算和必要 Worktree。

Dependency：

- HARD_BLOCKING；
- SOFT_BLOCKING；
- ASYNC；
- SPECULATIVE。

Relation 生命周期：REQUESTED、ACTIVE、RETURNED、IN_REVIEW、ACCEPTED、REWORK、REJECTED、CANCELLED、FAILED。

## 5. Owner–Executor Template

- Owner 定义目标、边界和验收；
- Executor 获得子任务执行权，不自动继承 Owner 的全部 Authority；
- Executor 返回 Artifact 与证据；
- Owner Review 后接受、返工或拒绝；
- 嵌套时原 Executor 可成为局部 Owner，但权限不自动升级。

## 6. Fast Cognition Agent-as-a-Tool

Fast Cognition 是能力与路由 Profile，不绑定具体模型参数规模。当前可由 176B Backend 代替；未来可以切换到满足低成本、低延迟要求的其他模型，而不改变 Runtime Contract。

- task-scoped/ephemeral；
- 输入最小化；
- 适合分类、摘要、日志筛选、Query decomposition、候选生成；
- 输出默认是不可信候选；
- 不直接写 DEC、完成 Task 或修改 A2CM 长期 Belief；
- 失败不应破坏 Parent Session。

## 7. Frontier

### CONSULT

- Requester 保留 Owner；
- 返回 AdvicePackage；
- 不创建可写主线 Worker；
- Requester 记录 ACCEPT/MODIFY/REJECT/DEFER。

### DELEGATE

- 必须开启项目权限；
- 创建 Child、Session、Relation、Return Contract；
- Dev 场景创建独立 Worktree/Branch；
- Frontier COMPLETE 必须经 Parent Review；
- 默认最大递归深度 1；
- 不直接写主线、DEC 或长期认知状态。

## 8. Scheduler

初始资源策略：

- 本地 176B Pool `active_capacity=2`；
- PM/Engineer/A2CM 是 Logical Session，不固定占 Slot；
- Fast Cognition 的资源占用由实际 Backend 决定；路由到 176B 时占用 176B Slot，路由到独立 Backend 时使用对应资源域；
- Frontier 不占本地 Slot，但受 API 并发与预算限制。

调度输入：priority、weight、age、dependency、interactive、deadline、estimated cost、family relation、return credit、park safety。

必须实现：

- Ready Queue；
- aging/anti-starvation；
- Family Review reservation；
- Return credit；
- Cooperative Park；
- Watchdog；
- Lease/fencing；
- restart recovery；
- thrashing 限制；
- 可审计手工优先级调整。

## 9. WAIT_USER 与一小时 fallback

- ISS 记录问题、选项、影响、Authority、风险、可逆性和默认；
- 只有 `auto_decidable=true`、R0/R1、可逆且有确定 Policy 的问题允许一小时 fallback；
- R3/R4、付费、生产、公开、删除、不可逆 Migration 永不 fallback；
- fallback 产生正式 DEC 与 causation；
- 用户之后可 supersede，但不能静默改写历史。

## 10. Context Rollover

Persistent Session 接近阈值时：

1. 生成 Snapshot；
2. 保存当前 Task/DEC/ISS/Artifact/Child/测试/未整合结果；
3. 构建 ContextDelta；
4. 新 Session 固定 Profile/Policy 版本或执行显式迁移；
5. 运行连续性检查；
6. 原 Session 归档但不丢历史。

## 11. G5 验收

- 使用测试 Profile 跑通 Owner–Executor、Parent–Child、Review/Rework；
- Fast Cognition Tool 与 176B Session 真实运行；Fast Cognition 路由到 176B 时必须正确计入 Slot；
- CONSULT/DELEGATE 真实运行；
- capacity=2 下多 Logical Session 可 Park/Resume；
- starvation、thrashing、crash/lease recovery 测试通过；
- WAIT_USER 安全边界通过；
- Rollover 后任务与主体上下文连续；
- Core 无 PM/Engineer/A2CM 硬编码。
