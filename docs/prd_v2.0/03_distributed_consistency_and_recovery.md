# 03 — 跨进程一致性与故障恢复

## 1. 一致性模型

系统不声称跨数据库、Provider、Git 和 Worker 具有物理全局事务。目标是：

> 单服务内使用真实数据库事务；跨进程使用 Transactional Outbox/Inbox、幂等状态机、fencing token 与 Saga，使系统在 at-least-once 投递和任意进程崩溃下最终收敛且不重复产生业务副作用。

## 2. 本地原子边界

以下内容必须在同一数据库事务提交：

- 权威记录变化；
- 对应 Domain Event 的 Outbox 记录；
- operation/idempotency key；
- 版本号或 sequence；
- 必要审计记录。

禁止先改状态再“尽力发送事件”，或先发事件再单独更新权威状态。

## 3. Outbox

最小字段：

```yaml
outbox_id: out_...
project_id: prj_...
aggregate_type: task|session|delegation|lease|bank|artifact|invocation
aggregate_id: ...
aggregate_version: integer
event_type: ...
payload: {}
idempotency_key: ...
created_at: ...
published_at: optional
attempt_count: integer
next_attempt_at: ...
last_error: optional
```

Publisher 必须支持批量 claim、租约、指数退避、死信告警和崩溃后重领。`published_at` 不是消费者完成证明。

## 4. Inbox 与消费幂等

每个消费者在同一事务中：

1. 检查 `(consumer_id, message_id)`；
2. 若已处理，返回既有结果；
3. 应用业务状态变更；
4. 写 Inbox receipt；
5. 写后续 Outbox Event；
6. 提交。

不得仅靠内存缓存去重。保留期不得短于上游最大重试窗口和灾难恢复窗口。

## 5. 乐观并发与状态机

所有强状态聚合使用 `version` 或等价 CAS：

```text
transition(id, expected_version, expected_state, target_state, operation_id)
```

- 冲突返回可分类错误，不得 last-write-wins；
- 重复 operation 返回原结果；
- 非法状态转移永久失败，不重试；
- 可重试冲突重新读取后由 Policy 决定。

## 6. Lease 与 fencing

资源 Lease 必须包含单调递增 fencing token。Worker、Scheduler 和 Publisher 在写副作用时携带 token；旧持有者即使恢复也不能覆盖新持有者结果。

验证：暂停旧 Worker 至 Lease 过期，让新 Worker 获取 Lease，再恢复旧 Worker；旧 Worker 的写入必须被拒绝。

## 7. Saga

跨系统流程以显式 Saga 表达：

```text
REQUESTED → PREPARED → DISPATCHED → RUNNING
→ SUCCEEDED | FAILED | UNKNOWN
→ INTEGRATED | COMPENSATED | MANUAL_RECONCILIATION
```

每步定义：前置条件、幂等键、成功证据、可重试错误、永久错误、补偿动作、人工对账入口。

适用流程：

- Frontier DELEGATE；
- Worker 启动与任务发送；
- Worktree/Branch 创建和清理；
- Artifact 上传与引用；
- Provider 调用；
- 数据 Migration/Cutover。

## 8. Provider 未知结果

调用超时或连接断开不能直接判定 Provider 未执行：

- 若 Provider 支持幂等键/请求查询，先查询；
- 若可安全重试，复用同一 invocation_id；
- 若无法判断，进入 `UNKNOWN`，冻结自动重复付费调用；
- 通过 usage、Provider request id、流终止标志和审计对账；
- 只有 Policy 明确允许时才能重新调用；
- UI 必须展示未知状态，不能伪装失败或成功。

## 9. Worker 与 Child 恢复

- Runtime 重启后从 Infra 恢复任务、Session、Lease、Child 和 Review Queue；
- Worker 活着但 Runtime 重启：重新握手并根据 fencing token 续接；
- Worker 崩溃：Task 进入明确状态并按 Policy 重启或等待；
- COMPLETE 已发送但 ACK 丢失：重复 COMPLETE 返回同一 ReviewRequest；
- Return Package 必须先持久化，随后才能提交 CHILD_COMPLETE；
- Parent 重启后仍能发现未 Review 的 Child Result。

## 10. Snapshot、Backup 与 Restore

定义并实现：

- Snapshot cursor 与 event high-water mark；
- 一致性备份方法；
- 数据库、Artifact 和配置的联合备份清单；
- 加密与 Secret 排除；
- 校验和；
- 恢复到新实例；
- 恢复后 Replay 与全局不变量检查；
- 恢复后 Provider/Worker 重连策略。

默认目标，除非现有部署给出更严格值：

- 权威数据库 RPO ≤ 1 分钟；
- Artifact RPO ≤ 5 分钟；
- 单节点故障 RTO ≤ 15 分钟；
- 从最近合格备份完整恢复 RTO ≤ 60 分钟。

若环境无法达到，必须测量实际值、记录差距并保持 G11 未通过，不能静默降低目标。

## 11. Crash Matrix

至少注入以下崩溃点：

1. 写业务记录前；
2. 业务记录与 Outbox 同一事务提交后、发布前；
3. 发布后、标记 published 前；
4. 消费后、Inbox 提交前；
5. Inbox 提交后、ACK 前；
6. Provider 接受请求后、首 token 前；
7. Streaming 中途；
8. Worker 写文件后、测试前；
9. Child Return Package 持久化前后；
10. Git commit 后、CHG 更新前；
11. Snapshot 写入中；
12. Migration batch 中途。

每项验证：无丢失权威事实、无重复不可逆副作用、状态最终收敛、告警可见、可按 Runbook 恢复。

## 12. G2 与 G11 验收

G2 通过：一致性协议、Outbox/Inbox、CAS、fencing、核心 Saga 和 Crash Matrix 自动化测试完成。

G11 通过：备份、恢复、进程级混沌、Provider/Worker 断连、连续 30 分钟 Soak 和人工 Runbook 演练完成，并保存实际 RPO/RTO。Soak 期间必须无错误且无无界资源增长。
