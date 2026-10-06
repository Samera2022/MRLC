# 07 — Dev Agent System 完整实现与 E2E

## 1. 装配

```text
Infra + Runtime + Delegation Templates
+ Dev Profile/Policies/Schemas
+ Codex Adapter + DSH Adapter
+ Git/Worktree/Build/Test Adapters
```

## 2. 角色与 Authority

### Dev PM

需求、Scope、Milestone、ISS/DEC、功能验收和用户交互。不能替代技术 Review 或批准用户权限域的高风险动作。

### Dev Engineer

架构、实现、调试、技术 Review、Child/Frontier 使用、集成。不能静默改变需求。

### Functional QA

验证用户可见行为和 Acceptance Contract，可由独立角色或 PM 模式承担。

### Child/Specialist

承担局部实现、测试、研究、文档和冲突分析。

## 3. 领域 Schema

### CodingTask

必须包含 objective、include/exclude scope、base revision、target refs、acceptance tests、ISS/DEC、change intent、risk、owner。

### AcceptanceContract

区分：

- Technical：build/test/static/security/architecture/provenance/rollback；
- Functional：用户行为、边界、Artifact、需求完整性；
- Operational：配置、Migration、指标、告警、Runbook。

### ChangeRecord

记录 CHG、Task、DEC、base/head、worktree、files、intent、test evidence、review 和 integration commit。

## 4. Git/Worktree

- 每个并行写 Child 使用独立 Worktree/Branch；
- 创建、提交、合并和清理通过 Saga 管理；
- Child 不直接 merge integration/main；
- Engineer 是技术 Integrator；
- 合并前检查 stale base、文本冲突、语义冲突和测试；
- Worktree/Branch 泄漏可观测并有清理 Runbook；
- 用户已有脏改动不得被覆盖。

## 5. 完整工作流

```text
User Request
→ PM 建立 Requirement + AcceptanceContract
→ Engineer 形成技术计划与 CodingTasks
→ Codex/DSH 实现
→ 可选受管理子代理 / Frontier
→ Engineer Review、集成和技术验收
→ Functional QA
→ PM 功能验收
→ 用户交付与 PRG/LES
```

任何阶段发现需求变化，回到相应 Authority；不允许 Engineer 自行删减范围以通过测试。

## 6. 必须跑通的 Dev 场景

1. PM 与 Engineer 使用两个持久 176B Logical Session 完成小型真实项目修改；
2. 同一任务分别通过 Codex 和 DSH 完成等价类型工作；
3. Engineer 调用受管理子代理筛选日志并自行整合，子代理结果必须经过 Engineer Review；
4. Frontier CONSULT 后由本地 Engineer 实现；
5. Frontier DELEGATE 在独立 Worktree 实现、测试并返回，Engineer Review；
6. Child HARD_BLOCKING，Parent Park 后恢复；
7. 两个 ASYNC Child 并行，出现文本冲突并解决；
8. 无文本冲突但存在语义冲突，由 Arbiter/Engineer 识别；
9. 用户问题进入 WAIT_USER，低风险 fallback 与高风险持续阻塞各一次；
10. Worker 在编辑、测试、Complete/ACK 阶段崩溃并恢复；
11. Session Rollover 后继续同一任务；
12. PM 拒绝功能验收并触发 Rework；
13. 最终 CHG/Commit/Test/PRG/LES 全链可追溯。

## 7. 真实 E2E 项目要求

- 使用非示例仓库或仓库中的真实测试 Fixture；
- 至少修改生产路径代码和相应测试；
- 必须真实执行 build/test；
- 使用真实 Infra 持久层、CCR、Worker Adapter 和模型；
- 不允许关键步骤由手工数据库修改完成；
- 最终从 UI/CLI 发起，从用户可见交付结束；
- 证据包含需求、计划、模型调用、工具事件、diff、测试、Review、验收和恢复记录。

## 8. G6 验收

- 以上 13 个场景全部通过；
- Codex/DSH 均进入真实 Dev E2E；
- PM/Engineer Context 和 Authority 隔离；
- Frontier/Child 结果全部经 Review；
- 主线无未经审查的 Child 写入；
- 用户可见结果与代码、测试、状态一致；
- 删除 Dev Plugin 后 Core 不含 Coding 专用逻辑。
