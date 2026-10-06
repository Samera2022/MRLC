# 09 — A2CM Plugin PRD

## 1. 产品定义

A2CM 是统一平台上的 Persistent Cognitive Agent 产品线：

```text
Runtime + Delegation Templates + A2CM Plugin
+ Cognitive Module Adapters
```

其主体连续性由 176B Primary Cognition 承载；27B 是下游快速认知工具；Frontier 是峰值推理资源；通用 History/Memory/Retrieval/Evidence 属于 Infra。

## 2. A2CM 保留的领域模块

```text
Self Model
Other Model
Relationship Model
Social World Model
Emotion / VAD
Personality / Persona
Belief Update
Cognitive Decision Policy
Reflection Policy
Memory Need Policy
```

这些模块通过 Adapter 接入 Runtime/Infra，不在 Core 内出现 A2CM 专有分支。

## 3. 角色

### Primary Cognition

- 长期主体与主要回答者；
- 整合感知、记忆、关系、情绪与策略；
- 决定是否调用 Agent Tool 或 Frontier；
- 对 Expert 输出进行一致性与身份检查；
- 决定候选状态是否进入长期认知状态。

### Fast Cognition / Agent Tools

由 27B 等低成本模型承担：

- Memory Need Judge；
- Query decomposition；
- Intent/emotion 候选；
- Episode summary；
- 结构化抽取；
- 轻量风险筛选。

输出只是候选信号，不能直接成为长期 Belief。

### Deliberation Expert

Frontier 在 CONSULT 时给高级判断；在 DELEGATE 时承担独立研究/分析子任务。结果最终回到 Primary Cognition。

## 4. A2CMPlugin 组成

```text
A2CMPlugin
├── A2CMProfile
│   ├── role prompts
│   ├── permissions
│   ├── cognitive workflow
│   ├── context projection
│   └── model policy
├── Cognitive Schemas
│   ├── Observation
│   ├── Hypothesis
│   ├── BeliefCandidate
│   ├── RelationshipSignal
│   └── DecisionPacket
├── Policies
│   ├── memory need
│   ├── belief promotion
│   ├── reflection
│   ├── expert use
│   └── identity continuity
└── Adapters
    ├── SelfModel
    ├── OtherModel
    ├── Relationship
    ├── Emotion
    └── BeliefUpdate
```

## 5. 认知状态更新

必须区分：

```text
Observation
  → Hypothesis
  → Evidence Accumulation
  → Confidence Update
  → Belief Candidate
  → Policy/Primary Review
  → Belief Promotion
```

单次模型输出、单次情绪判断、单条 Memory 或 Frontier 建议不能直接修改长期 Self/Other/Relationship/Belief。

## 6. Infra Memory 使用

```text
27B Need Judge
  → Infra Retrieval
  → structured results + provenance
  → 176B Primary Integration
```

A2CM 不维护独立向量库或平行 History 真源。A2CM 专有状态可以由 Infra Artifact/typed state 保存，但写入必须通过 A2CM Policy。

## 7. Context Projection

Primary Context 由以下部分构成：

- 最近会话；
- 与当前意图相关的 Episodic/Semantic Memory；
- Self/Other/Relationship/Emotion 快照；
- 已确认长期 Belief 与不确定性；
- 当前目标与约束；
- 未整合 Expert/Child 结果；
- Provenance Manifest。

27B Tool 只获得最小输入；Frontier 只获得 Decision Packet 所需上下文。

## 8. Decision Packet

Frontier 请求结构：

```yaml
current_observation: ...
relevant_memory_refs: []
self_state_ref: ...
other_state_ref: ...
relationship_state_ref: ...
candidate_hypotheses: []
candidate_actions: []
known_uncertainty: []
question: ...
desired_output: ...
```

返回应包含 recommendation、alternatives、uncertainty、risks、evidence_gaps 与 recommended_observations。

## 9. CONSULT 与 DELEGATE

### CONSULT

适合复杂判断、反事实分析、关系解释。Primary 保留所有权并负责整合。

### DELEGATE

适合独立分析长记录、形成多假设报告、证据对照或长期计划草案。创建 Child Session 与 Return Contract。

两者都不能直接写长期认知状态。

## 10. 主体连续性

Primary Session 默认 persistent。Rollover 必须包含：

- identity/persona version；
- current goals；
- active relationship state；
- unresolved belief candidates；
- recent important episodes；
- expert results awaiting integration；
- relevant policy version。

Session 切换不能导致人格、关系或未决判断静默重置。

## 11. 调度

A2CM 用户交互可获得 Interactive Priority，但与 Dev 共享 176B Pool。若 A2CM 正在长反思或后台 Consolidation，应允许安全 Park；后台 Reflection/Memory 任务不得长期占用交互 Slot。

27B Agent Tools 和 Infra Retrieval 不占 176B Slot；Frontier 调用不占本地 Slot，但受 API 并发与预算限制。

## 12. 安全与隐私

- A2CM 专有状态默认敏感；
- Context Projection 采用最小披露；
- Frontier 请求必须过滤无关身份/关系信息；
- 任何对人的高影响推断保留不确定性与来源；
- 删除、导出、外发个人信息需要用户权限；
- Memory Consolidation 不得伪造确定性。

## 13. 验收标准

- A2CM 完全通过 Infra 使用通用 History/Memory/Retrieval；
- 移除 A2CM 不影响 Infra 与 Dev；
- 27B Tool 输出不会直接修改长期 Belief；
- Frontier 输出经过 Primary 的多重检查；
- Primary Session Rollover 后主体状态连续；
- A2CM Role 名称无需伪装成 PM/Engineer 即可复用 Delegation Framework。

