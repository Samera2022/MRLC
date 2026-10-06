# 08 — A2CM 完整实现与 E2E

## 1. 装配

```text
Infra + Runtime + Delegation Templates
+ A2CM Profile/Policies/Schemas
+ Self/Other/Relationship/Emotion/Belief Adapters
+ Infra Memory/Context
```

A2CM 不拥有第二套通用 History、Memory、Retrieval、Session 或 Scheduler。

## 2. 角色

### Primary Cognition

长期主体、主要回答、状态整合、Expert 使用与长期状态提升。

### Fast Cognition

Fast Cognition task-scoped 工具：Need Judge、结构化抽取、候选情绪/意图、摘要、Query decomposition。输出只是候选。Fast Cognition 是模型能力 Profile，不绑定具体参数规模；当前可以由 176B Backend 承载，未来可以切换到满足低成本、低延迟要求的其他模型。

### Deliberation Expert

Frontier CONSULT 提供高级判断；DELEGATE 完成独立分析报告。结果回到 Primary。

## 3. 领域状态边界

A2CM 保留：Self、Other、Relationship、Social World、Emotion/VAD、Persona、Belief、Reflection 和认知决策 Policy。

Infra 可以持久化 typed state 与 Artifact，但不得解释或自动更新其领域含义。

## 4. 状态提升管线

```text
Observation
→ Hypothesis
→ Evidence Accumulation
→ Confidence Update
→ Candidate
→ Policy + Primary Review
→ Promotion / Rejection / Deferred
```

单次模型输出、单条 Memory、Fast Tool 或 Frontier 建议不能直接修改长期 Self/Other/Relationship/Belief。

每次 Promotion 必须记录来源、反证、不确定性、Policy 版本和 Reviewer。

## 5. Memory 与 Context

- Raw History 与通用 Memory 写入 Infra；
- Need Judge 产生 Query Plan，不直接返回假事实；
- Retrieval 返回结构化结果、时间、分数和 provenance；
- Primary Context 包含最近会话、相关 Memory、领域状态快照、目标、候选、未整合 Expert 结果；
- Fast Tool 只获得最小输入；
- Frontier 只获得 Decision Packet 必需上下文；
- 敏感身份和关系信息默认过滤。

## 6. 主体连续性与 Rollover

Snapshot 至少包含：persona/version、goals、relationship state、unresolved candidates、important episodes、pending expert results、policy version、last integrated event cursor。

Rollover 验证：

- 对同一身份、关系、目标和未决判断保持连续；
- 不重复提升已处理 Candidate；
- 不丢 Frontier/Child 待整合结果；
- 可追溯到原 Event/Memory；
- Profile/Policy 版本变化必须显式 Migration。

## 7. 必须跑通的 A2CM 场景

1. 新会话写入 Infra History，跨 Session 正确检索；
2. Fast Need Judge 决定无需检索与需要检索的两类请求；
3. 时间范围查询过滤过期事实；
4. 互相矛盾证据保持 disputed，而非静默覆盖；
5. Emotion/Relationship 候选不直接变长期状态；
6. 达到证据门槛后 Promotion，并记录完整 provenance；
7. Frontier CONSULT 被 Primary 修改或拒绝；
8. Frontier DELEGATE 分析长期记录，Primary 整合而非直接写入；
9. 隐私过滤阻止无关敏感 Context 外发；
10. Primary 被 Park/Resume 后继续；
11. Session Rollover 保持主体连续；
12. Retrieval/Fast Cognition/Frontier 分别故障时安全降级；
13. A2CM 与 Dev 同时竞争两个 176B Slot，不饿死且交互优先可控；
14. 删除 A2CM Plugin 后 Infra/Dev 保持可用。

## 8. 真实 E2E

使用受控非敏感长会话 Fixture，通过真实模型、真实 Infra Memory、真实领域 Adapter 和真实 Scheduler 完成：多轮交互 → Memory 写入 → 跨 Session 检索 → Candidate → Expert → Promotion/拒绝 → Rollover → 恢复。

不允许用预置最终状态、直接数据库写入或 Mock Expert 代替最终成功路径。

## 9. G7 验收

- 14 个场景全部通过；
- 通用 Memory 只有 Infra 一套正式实现；
- A2CM 领域状态必须经过提升门；
- Primary 连续性和 Rollover 证据完整；
- Frontier/Fast Cognition 不能越权写长期状态；
- 隐私和最小披露测试通过；
- Dev/A2CM 共享负载测试通过；
- A2CM 专用语义未渗入 Core。
