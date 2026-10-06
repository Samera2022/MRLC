# 10 — Structured Subagent 与多 Agent 代码协调 PRD

## 1. 目标

支持受控并行与上下文隔离，同时避免并行 Agent 相互覆盖、语义冲突、任务完成无人验收以及 Child 掉到队尾。

## 2. Spawn Contract

```yaml
parent_session_id: ...
parent_task_id: ...
child_role: ...
task_spec: ...
dependency: HARD_BLOCKING|SOFT_BLOCKING|ASYNC|SPECULATIVE
context_policy: task_scoped
return_contract: ...
resource_policy: ...
write_scope: optional
```

Parent 必须说明为什么生成 Child、期待什么 Artifact、如何验收。Child 不默认继承完整历史。

## 3. Child Lifecycle

```text
CREATED
→ QUEUED
→ ACTIVE
→ COMPLETE_CLAIMED
→ WAIT_PARENT_REVIEW
→ ACCEPTED | REWORK | REJECTED | CANCELLED
```

`COMPLETE_CLAIMED` 绝不等于 `ACCEPTED`。

## 4. Context 分层

### Mainline Context

经确认的需求、DEC、Open ISS、当前架构、必要代码状态。

### Scratch Context

Child 的推理、日志、临时假设、失败尝试。默认不注入主 Session。

### Artifact Store

Patch、报告、测试、数据、ReturnPackage。只有被引用或接受的内容进入主线 Context。

Child 结束后可压缩/清理 Scratch，但不能删除审计所需 Event 与 Artifact。

## 5. ReturnPackage

```yaml
summary: ...
result: ...
artifact_refs: []
tests: []
assumptions: []
unresolved: []
risks: []
source_refs: []
suggested_next_action: ...
```

Parent Review 只能基于可验证结果，不接受“已完成”空声明。

## 6. Family Review

Child Complete 后触发短 Family Reservation。Parent 审查并选择 ACCEPT/REWORK/REJECT。若 Parent 暂不可用，结果保持 WAIT_PARENT_REVIEW，Slot Reservation 到期后释放，但不丢 ReturnPackage。

## 7. 并行代码写入隔离

每个并行写 Agent 必须使用：

- 独立 Git Worktree；
- 独立 Branch；
- 固定 Base Revision；
- Write Intent；
- Change Record；
- 独立测试结果。

不得让多个 Writer 在同一工作目录直接修改。

## 8. Change Provenance

```yaml
change_id: CHG-0192
task_id: ...
actor_session_id: ...
worktree: ...
branch: ...
base_revision: ...
intent: ...
target_refs: []
implements: [DEC-0031]
resolves: [ISS-0042]
assumptions: []
tests: []
status: planned|active|complete|integrated|rejected
```

Change Record 解释“为什么改”，Git Commit 解释“改了什么”。二者必须关联。

## 9. Write Intent Registry

Agent 在实质写入前声明预计修改的组件/文件/符号与意图。Registry 用于提示潜在重叠，不默认建立硬文件锁。

硬锁只用于：

- 不可安全并行的 Migration；
- 生成器输出；
- 单一配置真源；
- 已证明高冲突的资源。

锁必须有 TTL 与 owner，崩溃后可回收。

## 10. Stale Target

写入前检查 Base Revision、目标符号/文件 Hash 与已集成 CHG。发现变化时：

- 自动安全 Rebase；或
- 请求原 Agent 意图；或
- 生成 Conflict Package；
- 不得盲目覆盖。

## 11. 渐进式历史展开

为减少上下文成本，冲突处理按层展开：

1. 目标存在变更；
2. Change Provenance 摘要；
3. 相关一轮事件；
4. 更宽 Session 范围；
5. 原 Session 对质或重建咨询。

只有前一层无法解决时才加载下一层。

## 12. 冲突策略 5.1：原 Agent 会商

若原 Session 仍 LIVE/PARKED，应优先询问其意图、不可破坏约束与可接受替代。若已 ARCHIVED，可用 Snapshot + Provenance 恢复一个受限咨询上下文。

原 Agent 没有绝对否决权；其价值是提供第一手意图。

## 13. 冲突策略 5.2：独立 Arbiter

原 Agent 不可用、答案冲突或无法决断时，创建 Arbiter Task，并提供：

- 用户需求与 Acceptance；
- 相关 DEC/ISS；
- 两侧 Change Intent；
- Diff/测试/错误；
- Base/Target Revision；
- 原 Agent 意见；
- 权限边界。

Arbiter 负责技术冲突可给决议；涉及需求/产品权威时只能升级 PM/用户。

## 14. Integration Ownership

- Child/Frontier/Arbiter 不直接 merge main；
- Parent Engineer 或指定 Integrator 执行整合；
- 整合前验证 Base、Tests、Decision Link 与 Conflict Resolution；
- 整合后写 CHG 状态与 PRG；
- 被拒绝的 Branch 保留必要审计后按 Retention 清理。

## 15. 取消与孤儿

- Parent 取消时按关系策略传播；
- ASYNC Child 可被重新归属；
- HARD_BLOCKING Child 默认随 Parent 取消；
- 已产生的有价值 Artifact 可保留但标记未接受；
- Orphan Child 不得继续无限消耗预算。

## 16. 验收标准

- 并行 Writer 不共享 Worktree；
- 每个实质改动有 Change Intent/Provenance；
- Stale Target 在写入或整合前被发现；
- Child Complete 后一定进入 Parent Review；
- 5.1 优先于 5.2，且两者均有完整 Context；
- 语义冲突不会因 Git 无文本冲突而漏过；
- 只有 Integrator 能进入主线。

