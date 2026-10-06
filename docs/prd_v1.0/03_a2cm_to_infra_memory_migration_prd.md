# 03 — A2CM 通用能力下沉与 Infra-Memory 融合 PRD

## 1. 决策

Infra-Memory 由 CCR 与 A2CM 的相应模块共同贡献，并对每个能力逐项比较，采用双方最优实现或重构后的融合实现。

> CCR Memory 与 A2CM Memory 是代码来源，不是最终运行时的两个 Memory Source。

迁移完成后，系统只有一个正式的 `Infra-Memory`。A2CM 继续拥有领域认知状态，但不拥有一套平行的通用 Memory Engine。A2CM位于MRLC同目录下。

## 2. 范围

### 2.1 应下沉到 Infra

- Conversation / Event History；
- Session Store；
- Episodic / Semantic / Project Memory；
- Semantic Retrieval；
- BM25、RRF、Rerank；
- Temporal Parse、Filter、Bucket；
- Graph Relation 与受控扩展；
- Consolidation、Dedup、Summary；
- Evidence、Provenance、Claim Support；
- Context Projection 基础管线；
- Memory Need Judge 的调用框架；
- Access/Utility Telemetry。

### 2.2 保留在 A2CM

- Self Model；
- Other Model；
- Relationship Model；
- Social World Model；
- Emotion / VAD；
- Personality / Persona；
- Belief Promotion Policy；
- Cognitive Decision Policy；
- 记忆对身份、关系和情绪的领域解释。

Infra 可以保存这些模块产生的有类型状态，但不理解其领域含义，也不替 A2CM 更新它们。

## 3. Best-of-breed 选优流程

每个候选模块必须建立对比卡：

| 字段 | 说明 |
|---|---|
| capability | 模块能力，如 temporal retrieval |
| ccr_impl | CCR 入口、数据结构、优点、缺陷 |
| a2cm_impl | A2CM 入口、数据结构、优点、缺陷 |
| behavior_tests | 当前行为测试与样例 |
| dependencies | 数据库、模型、服务依赖 |
| decision | CCR / A2CM / FUSE / REWRITE |
| rationale | 为什么 |
| migration_owner | 迁移责任模块 |
| removal_condition | 旧实现删除条件 |

不得预先规定“CCR 一定负责 History，A2CM 一定负责 Retrieval”。结论必须由代码考古、行为测试与性能数据决定。

## 4. 预期选优倾向

以下只是初始假设，不是实现结论：

- CCR 可能在 DSH/Codex History、Session 恢复、MCP/Skills 接入方面更成熟；
- A2CM 可能在混合检索、时间检索、Consolidation、Summary、Evidence 与图关联方面更成熟；
- Project Bank、跨角色 Context Projection 与统一 Provenance 可能需要新的共同实现。

任何倾向都必须通过测试确认。

## 5. 统一数据模型

### 5.1 RawEvent

```yaml
event_id: evt_...
project_id: prj_...
session_id: ses_...
actor_id: role_or_tool
event_type: message|tool_call|tool_result|state_change|model_call
payload: {}
occurred_at: timestamp
correlation_id: optional
causation_id: optional
```

### 5.2 MemoryItem

```yaml
memory_id: mem_...
project_id: prj_...
kind: episodic|semantic|summary|procedural
content: ...
source_event_refs: [evt_...]
source_record_refs: [DEC-..., LES-...]
valid_time: {from: ..., to: ...}
confidence: 0.0-1.0
status: active|superseded|disputed
embedding_ref: optional
relations: []
```

### 5.3 EvidenceItem

```yaml
evidence_id: evd_...
claim_id: clm_...
stance: supports|contradicts|context
source_ref: ...
observed_at: ...
confidence: ...
```

Project Bank Record 不得被降格成普通 MemoryItem。Memory 可以引用 DEC/ISS/LES/PRG，但不能通过 Consolidation 改写它们。

## 6. Retrieval Pipeline

统一检索管线：

```text
Query Intent / Need Judge
        ↓
Query Plan
        ↓
Semantic + BM25 + Structured Filter
        ↓
Temporal Filter / Bucket
        ↓
RRF Merge
        ↓
Optional Graph Expansion
        ↓
Rerank
        ↓
Evidence / Provenance Attach
        ↓
Role-specific Projection
```

每个步骤都必须可关闭、可替换、可观测。检索结果必须返回来源、时间和得分，而不是只有文本。

## 7. Context Projection

Memory API 不直接输出“整段可塞入 Prompt 的字符串”，而先返回结构化候选，再由 Projection Policy 生成角色视图。

### Dev PM

- 用户需求；
- 已确认 DEC；
- Open ISS；
- Milestone / PRG；
- Engineer 的结构化摘要；
- 验收结果。

### Dev Engineer

- 技术决策与约束；
- 相关代码与错误历史；
- 既往尝试；
- Expert/Child 返回；
- 测试与 Change Provenance。

### A2CM Primary

- 最近会话；
- Episodic Memory；
- Self/Other/Relationship/Emotion 的只读快照引用；
- 相关证据与不确定性；
- 长期摘要。

### Frontier

只接收任务包所需上下文；默认不获得完整项目历史或完整人格状态。

## 8. Consolidation

Consolidation 输入：Raw Events、已有 Memory、Project Bank 引用、访问统计。

输出必须支持：

- 新建 Memory；
- 合并重复 Memory；
- 生成阶段 Summary；
- 标记 superseded/disputed；
- 提议 LES，但无权直接创建正式 LES；
- 保留全部 source refs。

Consolidation 不能：

- 删除 Raw History；
- 修改正式 DEC；
- 把单次模型猜测升级为长期 Belief；
- 把 A2CM 的情绪判断伪装成客观事实。

## 9. 迁移步骤

### M0 — Inventory 与 Golden Dataset

- 汇总 CCR/A2CM 相关模块；
- 建立典型查询、时间查询、冲突证据、跨 Session 恢复样例；
- 记录现有效果和延迟。

### M1 — Unified Interfaces

- 定义 `HistoryStore`、`MemoryStore`、`Retriever`、`Consolidator`、`EvidenceStore`；
- 由旧实现分别接 Adapter，不先搬代码。

### M2 — Module Bake-off

- 对每项能力执行统一测试；
- 写入 Selection Matrix；
- 对胜出实现做去业务耦合。

### M3 — Unified Store

- 迁移数据；
- 统一 ID、时间语义与 Provenance；
- 建索引并执行对账。

### M4 — Client Cutover

- Dev、A2CM、CCR 全部改用 Infra-Memory API；
- 禁止新的平行写入；
- 开启差异监控。

### M5 — Legacy Removal

- 删除旧写路径；
- 保留数据导出与迁移报告；
- 清除 A2CM/CCR 对通用实现的所有权命名。

## 10. 测试与指标

- 恢复正确率：Event Replay 后得到相同 Session/Task 派生状态；
- 检索质量：固定 Query Set 的 Recall@K、MRR/NDCG 与人工相关性；
- Temporal 正确性：时间范围、相对时间与过期事实；
- Provenance 完整率：结果具有可追溯来源的比例；
- Consolidation 可逆性：可从 source refs 解释每条 Memory；
- 隔离性：角色不会获得不应可见的上下文；
- 迁移一致率：关键记录、排序、时间戳与关联无丢失。

## 11. 验收标准

- 运行时只存在一个 `Infra-Memory` 正式实现；
- A2CM 删除后，Dev 仍可使用全部通用 Memory；
- CCR Gateway 删除其旧 Memory 后，模型路由仍可独立运行；
- A2CM 通过 Adapter 读写通用 Memory，同时保留认知状态模块；
- 同一查询可按 Role 获得不同投影，底层证据一致；
- 所有合并、摘要和 Belief 候选均可追溯到来源。

