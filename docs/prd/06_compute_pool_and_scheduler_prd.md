# 06 — 共享 Compute Pool 与 Cooperative Scheduler PRD

## 1. 默认资源模型

生产基线为：

```text
one shared 176B model service
active_capacity = 2
```

这是两个同时活跃的逻辑计算槽，不是加载两份 176B 权重，也不是 PM/Engineer 各自永久占一个物理槽。

PM、Engineer、A2CM Primary、176B Child、Reviewer 等都可竞争该池。27B 与云端 Frontier 使用各自资源域，不占本地 176B Slot。

## 2. Logical Session 不绑定 Slot

Session 保存角色身份、任务、上下文、Snapshot 与 Cache Affinity；Slot 只表示当前可进行推理的执行能力。

```text
Session: persistent identity
Slot: leased compute capacity
```

Scheduler 应尽量保持 Cache Affinity，但不得以此永久饿死更重要任务。

## 3. 两个正交状态轴

### Task State

```text
NEW
RUNNABLE
RUNNING
BLOCKED_CHILD
BLOCKED_ISSUE
BLOCKED_USER
BLOCKED_RESOURCE
WAIT_REVIEW
COMPLETED
FAILED
CANCELLED
```

### Slot State

```text
NONE
QUEUED
ACTIVE
DRAINING
PARKED
RESERVED_RETURN
RESERVED_FAMILY
```

一个 `BLOCKED_CHILD` Task 可以是 `PARKED`；一个 `RUNNABLE` Task 可以是 `QUEUED`。不得用单一 `status` 混合两者。

## 4. 三个容易混淆的事件

- `TURN_END`：模型一次输出结束，只是调度检查点。
- `YIELD_POINT`：Agent 声明可安全保存并释放 Slot。
- `TASK_COMPLETE`：任务满足完成条件，等待验收或关闭。

不得在 TURN_END 时自动把 Session 视为任务完成，也不得在原子 Tool 动作中强制 Park。

## 5. Scheduling Metadata

Active Session 周期性暴露粗粒度元数据：

```yaml
yieldability: now|after_turn|after_tool|not_safe
stage: planning|implementing|testing|reviewing|waiting
continuation_required: true|false
atomic_action: optional
next_yield_hint: optional
blocking_refs: []
```

不要要求模型给出虚假的精确 `park_cost=17.3`。Scheduler 使用类别、上下文与观测指标决策。

## 6. Cooperative Park

当高优先级任务需要 Slot 时，Scheduler 只向选定候选 Session 发送：

```text
PARK_REQUEST(reason, urgency, requested_by)
```

候选可返回：

- `PARK_ACCEPT`：在当前安全点保存并释放；
- `PARK_DEFER(until)`：完成当前 Turn/Tool/短临界段后释放；
- `PARK_DENY(reason)`：当前不可安全释放。

默认不向所有 Slot 广播。超时不能直接杀死持有不可恢复状态的 Session；由 Watchdog 按风险策略升级。

## 7. Dependency Classes

| 类型 | Owner 行为 | Child 优先级 |
|---|---|---|
| HARD_BLOCKING | Owner 进入 BLOCKED_CHILD 并通常 Park | 可继承受限优先级 |
| SOFT_BLOCKING | Owner 可继续其它工作 | 可部分提升 |
| ASYNC | 双方独立推进 | 正常队列 |
| SPECULATIVE | 结果可能丢弃 | 低优先级、预算可取消 |

Blocking strength 与业务重要性分开。一个低价值任务也可能技术上 hard-blocking，但不应自动压过用户交互或高优先级项目。

## 8. Ready Eligibility

Session 进入 Ready Queue 必须同时满足：

- Task 可运行；
- 前置依赖已满足或策略允许；
- 无必须等待的用户/Issue；
- Role/Model/Harness 可用；
- 权限与预算有效；
- 不持有冲突 Exclusive Lease。

## 9. 调度因子

实现不要求唯一公式，但必须综合：

1. Priority Class；
2. Project/User Weight；
3. Dependency inheritance；
4. Waiting Age；
5. Interactive latency；
6. Cache Affinity；
7. Resume/Prefill cost；
8. Yieldability；
9. Deadline；
10. Fairness 与 anti-starvation。

硬规则优先于软打分。高风险操作等待用户时不得因 aging 自动执行。

## 10. Return Reservation

若 Session 为高优先级工作合作让出 Slot，可获得有限时长 Return Credit。释放原因结束后，它优先恢复，但仍可被更高 Priority Class 覆盖。

Return Reservation 必须有 TTL、使用次数与反滥用限制。

## 11. Family Reservation

Child COMPLETE 后，当前 Slot 在短事务窗口内保留给 Parent–Child Family：

1. Child 提交 ReturnPackage；
2. Parent 获得 Review Turn；
3. Parent ACCEPT 或 REWORK；
4. 若 REWORK，Child 可立即继续；
5. 事务结束后 Slot 回全局池。

此设计避免 Child 刚完成便掉到队尾，导致一次简单 Review 产生长时间上下文切换。

Family Reservation 超时后必须释放，不得被 Parent 无限占用。

## 12. 防饥饿与防抖动

- Aging 只在 Priority Class 内或受限跨级提升；
- 最小运行量子与最小 Park 间隔；
- 同一 Session 频繁被 Park 时增加保护；
- 重复抢占需要更高阈值；
- Interactive A2CM 可有延迟目标，但不能永久独占；
- Speculative Child 在压力下优先取消。

## 13. Watchdog

Watchdog 检测：

- ACTIVE 无心跳；
- DRAINING 超时；
- Lease 过期；
- Parent/Child orphan；
- 重复 Event；
- Slot 泄漏；
- Session 自迭代但无进展；
- Context 接近 rollover 阈值。

Watchdog 先保存/标记/通知，再根据可恢复性决定取消；不得默认杀进程并丢状态。

## 14. 指标

- slot utilization；
- queue wait p50/p95；
- interactive latency；
- park accept/defer/deny rate；
- resume prefill tokens/time；
- cache hit/affinity；
- starvation incidents；
- family review latency；
- context switch frequency；
- useful tokens / wall-clock；
- task completion throughput。

只有在 capacity=2 的队列等待和吞吐数据证明必要时，才评估 capacity=3；必须同时评估速度、模型质量、内存与稳定性损失。

## 15. 验收标准

- TURN_END 不会误触发 Task Complete；
- Hard-blocked Parent 默认释放 Slot；
- Park 只发生在安全点；
- Crash 后 Lease 可回收，Session 可恢复；
- Family Review 可在同一事务中完成 ACCEPT/REWORK；
- 长等待 Session 最终得到服务；
- 2-slot 下 PM/Engineer/A2CM/Child 可动态复用而非静态绑定。

