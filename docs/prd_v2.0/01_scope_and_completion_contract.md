# 01 — 范围与完成合同

## 1. 产品目标

在现有 Infra 基础上完成统一 Agent 平台，使其能够长期运行两条真实产品线：

```text
Infra Core + Agent Runtime + Delegation Framework
                       │
           ┌───────────┴───────────┐
           │                       │
    Dev Agent System             A2CM
           │                       │
 Codex/DSH/Git/Test      Cognitive Modules/Memory
           └───────────┬───────────┘
                       │
              CCR / Provider Gateway
```

目标不是完成一套框架骨架，而是交付可运行、可恢复、可审计、能通过真实端到端任务的系统。

## 2. 强制范围

### 2.1 Infra 验证与补全

- Event、History、Session、Task、Bank、Memory、Artifact、Lease；
- MCP/Skills Registry 与权限；
- Snapshot、Replay、Migration、Backup/Restore；
- 唯一真源与旧写路径清理；
- 持久化实现，不以仅内存实现通过发布门。

### 2.2 分布式一致性

- 本地事务边界；
- Transactional Outbox/Inbox；
- 幂等消费；
- 乐观并发；
- Saga/补偿；
- Provider 未知结果处理；
- Worker/Lease/Child 恢复；
- 跨进程崩溃点测试。

### 2.3 CCR 与 Provider

- 真实 Provider Adapter；
- resolve/invoke/stream/cancel/status/usage；
- timeout/retry/circuit breaker/fallback；
- usage 与费用审计；
- CONSULT/DELEGATE；
- 调用完成但响应丢失的未知状态处理。

### 2.4 Worker

- Codex Adapter；
- DSH Adapter；
- 启动、恢复、发送任务、事件流、Park、Cancel、结果收集；
- Worker 内普通工具循环；
- 标准 WorkerEvent；
- Crash、重复事件和断线恢复。

### 2.5 Runtime

- Role/Capability/Profile/Policy；
- Task/Session/Delegation；
- Owner–Executor 与 Parent–Child；
- Scheduler 与资源租约；
- Fast Cognition Agent Tool；
- Frontier CONSULT/DELEGATE；
- Review/Rework/Accept；
- WAIT_USER 与安全 fallback。

### 2.6 Dev 产品线

- PM 与 Engineer 持久逻辑会话；
- CodingTask、AcceptanceContract、CHG/TestEvidence；
- Git/Worktree/Build/Test；
- Child、Frontier、冲突和集成；
- 从自然语言需求到实际代码交付的真实 E2E。

### 2.7 A2CM 产品线

- Primary/Fast/Expert；
- Self/Other/Relationship/Emotion/Belief Adapter；
- Infra Memory 与 Context Projection；
- 候选到长期状态的提升门；
- Session Rollover 与主体连续性；
- 使用真实历史、Memory 与模型链路的 E2E。

### 2.8 UI 与 Operations

- 统一控制面；
- Task/Session/Slot/Child/ISS/DEC/预算状态；
- 权限和用户确认；
- 日志、指标、Trace、审计；
- 备份、恢复、告警和运维手册。

## 3. 非目标

- 不实现 Frontier TAKEOVER；
- 不允许无限递归 Frontier 委派；
- 不要求本轮公开发布或写入真实生产环境；
- 不从零替换已通过验收的成熟实现；
- 不让 Runtime 代理 Worker 的每一次工具调用；
- 不强制立即把所有仓库物理合并为 Monorepo；
- 不以增加第三个本地 176B Slot 作为完成条件。

## 4. 完成层级

### Implemented

存在生产代码，非空壳、非测试专用 fake。

### Integrated

真实上游和下游通过版本化协议连接，错误能传播，状态可观测。

### Verified

单元、契约和集成测试通过，包含负面路径。

### Operational

有指标、告警、备份、恢复、Runbook，并通过演练。

### Complete

上述四层全部满足，并通过真实跨仓产品 E2E、迁移与 Legacy Removal。

任何组件只达到前三层之一都不能让总项目完成。

## 5. 全局 Definition of Done

1. G0–G12 全部 PASS；
2. Dev 和 A2CM 共用同一 Infra/Runtime 机制，不复制核心；
3. CCR 不保存项目正式状态；
4. Codex 与 DSH 均通过标准 Adapter 跑通真实任务；
5. 至少一个合法配置的真实 Provider 完成非 Mock 调用；
6. Frontier CONSULT 与 DELEGATE 均有真实成功与失败路径证据；
7. 所有强状态变更具有幂等、并发和崩溃语义；
8. Event/Task/Session/Bank/Artifact 间不存在不可解释的悬挂引用；
9. 通过进程 kill、网络断开、重复投递、延迟和磁盘/数据库故障演练；
10. 备份恢复到新实例后可继续既有任务；
11. 旧写路径关闭，Legacy 删除或存在经批准的、有期限只读兼容层；
12. 文档、Schema、Migration、实现和运行配置版本一致；
13. 最终证据包能在干净环境复现；
14. 未留 `TODO/TBD/NotImplemented` 于发布范围关键路径；
15. 未把未完成项改名为“后续优化”以绕过验收。

## 6. 质量阈值

- 所有必须测试通过率：100%；
- Event/Inbox 幂等重放：无重复业务副作用；
- Snapshot/Replay 派生状态对账：100%；
- Migration 关键实体和引用对账：100%；
- Secret 明文出现在 Prompt/Event/日志：0；
- 未授权 R3/R4 动作：0；
- 孤儿 Child、未过期孤儿 Lease、无 Parent Delegation：0；
- 最终 E2E 中 Mock 关键依赖：0；
- 恢复演练的数据丢失不得超过已声明且获批准的 RPO。

## 7. 交付物

- 可运行代码与版本化配置；
- 数据库 Schema 与 Migration；
- Adapter 与 SDK；
- 自动化测试；
- E2E Fixture 与非敏感测试项目；
- 运维 Runbook；
- 迁移与回滚脚本；
- Architecture/Decision/Traceability 更新；
- `completion-evidence/` 最终证据包。
