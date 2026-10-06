# 07 — Frontier CONSULT / DELEGATE PRD

## 1. 决策

Frontier Model 不再固定为顾问。系统支持两种明确模式：

```text
CONSULT  = 请给意见，Requester 仍拥有任务
DELEGATE = 请完整完成子任务，Frontier 成为 Child Executor
```

本版不实现 `TAKEOVER`。

## 2. 两层开关

### 全局/项目权限

```yaml
allow_frontier_delegation: false|true
```

关闭时只允许 CONSULT；任何 DELEGATE 请求由 Runtime 拒绝或要求降级为 CONSULT。

### 单次调用模式

```yaml
mode: CONSULT|DELEGATE
```

开关开启不代表所有请求自动变成 DELEGATE。176B/Policy 必须逐次选择。

## 3. CONSULT

### 所有权

- 原 Session 保留 Task Owner；
- Frontier 不创建可写主线的 Worker；
- 返回值是 Advice/Proposal，不是完成状态。

### 默认权限

- 读取 Task-scoped Context；
- 分析、给方案、给 Patch Proposal；
- 不直接写 Integration Worktree；
- 不创建正式 DEC；
- 不调用高风险外部工具。

### 请求

```yaml
event: FRONTIER_CONSULT_REQUESTED
requester_session_id: ...
capability: ...
question: ...
context_bundle_ref: ...
desired_output: ...
budget_policy: ...
```

### 返回

```yaml
analysis: ...
recommendation: ...
alternatives: []
risks: []
uncertainty: ...
evidence_gaps: []
patch_proposal_ref: optional
```

Requester 必须显式记录 ACCEPT/MODIFY/REJECT/DEFER 的整合结果。

## 4. DELEGATE

### 所有权

Requester 保留 Parent Task，Frontier 获得 Delegated Subtask 所有权。Requester 在该子树中成为 Local Owner/Lead。

### Runtime 资源

DELEGATE 必须创建：

- child task；
- child session；
- DelegationRelation；
- task-scoped ContextBundle；
- Return Contract；
- 权限/预算/超时；
- Dev 场景所需独立 Worktree/Branch；
- 审计与 usage record。

### 生命周期

```text
176B Owner
  → FRONTIER_DELEGATE_REQUESTED
  → policy/permission/budget check
  → Frontier Child ACTIVE
  → progress/artifacts/tests
  → CHILD_COMPLETE
  → 176B REVIEW
  → ACCEPT | REWORK | REJECT
```

Frontier COMPLETE 不得直接合并主线或更新正式业务状态。

## 5. 选择策略

### 自己做

- 能力足够；
- 上下文连续性很重要；
- 调用 Frontier 的管理成本高于收益。

### CONSULT

- 需要第二意见、诊断或方案比较；
- Requester 能完成实现；
- 不希望转移任务所有权；
- 问题短而难。

### DELEGATE

- 子任务边界清晰；
- Frontier 可以独立产出可验收 Artifact；
- 实现/研究成本高；
- 并行带来的收益大；
- 已开启权限且预算允许。

### 27B Tool / Local Child

- 大量但相对简单的结构化工作；
- 低成本分类、摘要、日志筛选；
- 不需要 Frontier 质量。

## 6. Dependency 与 Slot

Frontier DELEGATE 可使用 HARD_BLOCKING、SOFT_BLOCKING、ASYNC、SPECULATIVE。

- 云端 Frontier 不占本地 176B Slot；
- 若 Parent hard-blocked，应 Park 并释放 176B Slot；
- Child 完成后使用 Family Review 让 Parent 尽快审查；
- API 调用本身受 CCR Gateway 的并发与预算限制。

## 7. Dev 场景

Frontier Engineer 获得独立 Worktree、Branch、允许的 DSH/Codex Tools、测试与 Return Contract。

它不得：

- 直接 merge integration/main；
- 覆盖未审查的并行改动；
- 隐式改变需求；
- 代表用户批准高风险操作。

176B Engineer 是 Frontier Child 的 Integrator/Reviewer。

## 8. A2CM 场景

Frontier 可：

- CONSULT：评估假设、关系解释、长期策略；
- DELEGATE：独立分析一组长期记录、构造假设与证据报告。

Frontier 输出不得直接写 Self/Other/Relationship/Long-term Belief。必须回到 176B Primary 进行 Consistency、Memory、Identity、Relationship 与 Evidence 检查。

## 9. 预算与递归

- DELEGATE 默认成本上限高于 CONSULT；
- Child 无权再次 Frontier DELEGATE，除非 Project Policy 显式授予；
- MVP 将递归深度限制为 1 个 Frontier 层级；
- 预算达到软阈值时降级 CONSULT/本地处理；
- 达到硬阈值时阻塞并请求有权限者处理；
- 重试必须区分传输失败与模型已执行但响应丢失。

## 10. 安全边界

即使 `allow_frontier_delegation=true`，以下仍需用户明确授权：

- 付费超预算；
- 删除或覆盖用户数据；
- 生产/公网部署；
- 不可逆 Migration；
- 外发敏感信息；
- 代表用户发送消息或建立承诺。

## 11. 审计与指标

记录：mode、requester、owner、child、model/provider、context manifest、permission decision、budget、latency、token/price、artifacts、review outcome、rework count。

核心指标：CONSULT 采纳率、DELEGATE Accept 率、Rework 率、节省本地墙钟时间、每个 Accepted Artifact 成本、上下文泄露事件数。

## 12. 验收标准

- 开关关闭时无法创建 Frontier Child；
- CONSULT 不改变 Task Owner；
- DELEGATE 总会生成 Child Session 与 Return Contract；
- Frontier COMPLETE 必须经 Parent Review；
- Dev 与 A2CM 能用相同底层模式、不同整合策略；
- 日志可明确回答“这是顾问意见，还是委派工程产物”。

