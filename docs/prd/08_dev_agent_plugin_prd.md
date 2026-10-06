# 08 — Dev Agent System Plugin PRD

## 1. 产品定义

Dev Agent System 是统一平台上的软件开发产品线：

```text
Runtime + Delegation Templates + Dev Plugin
+ DSH/Codex/Git/Test Adapters
```

它不是另一套 PM–Engineer Runtime，也不复制 Infra。

## 2. 角色

### Dev PM

- 需求理解与澄清；
- Scope、Milestone、Acceptance Criteria；
- 用户交互与产品决策；
- Issue/Decision 管理；
- 功能验收；
- 不替代 Engineer 作高难度技术判断。

### Dev Engineer

- 架构、实现、调试与技术验证；
- 选择 DSH/Codex；
- 普通 Tool 调用；
- 创建 Local Child、27B Tool、Frontier CONSULT/DELEGATE；
- 技术 Review 与 Integration；
- 不改变用户需求或批准高风险外部动作。

### Functional QA

可由 PM Session 的 Mode、独立 27B Tool 或独立 Role 承载。职责是验证用户可见行为，不替代技术 Review。

### Specialist/Child

承担测试、文档、研究、局部实现、冲突分析等任务。

## 3. 默认模型映射

v1.0 推荐：

```text
PM        -> 176B persistent logical session
Engineer  -> 176B persistent logical session
Fast Tool -> 27B ephemeral/task-scoped
Frontier  -> CONSULT or DELEGATE
```

这是 Profile 默认值，不是 Core 硬编码。共享 176B Compute Pool 初始 capacity=2。

## 4. DevPlugin 组成

```text
DevPlugin
├── DevProfile
│   ├── role prompts
│   ├── permissions
│   ├── workflow rules
│   ├── context projections
│   └── model/resource policies
├── Domain Schemas
│   ├── CodingTask
│   ├── AcceptanceContract
│   ├── ChangeRecord
│   └── TestEvidence
├── Policies
│   ├── delegation
│   ├── technical review
│   ├── functional acceptance
│   └── integration
└── Adapters
    ├── DSH
    ├── Codex
    ├── Git/Worktree
    ├── Build/Test
    └── Repo/Artifact
```

## 5. CodingTask

```yaml
task_id: tsk_...
objective: ...
scope:
  include: []
  exclude: []
base_revision: ...
target_refs: []
acceptance_tests: []
related_issues: [ISS-...]
related_decisions: [DEC-...]
change_intent: ...
risk_class: ...
owner: pm_or_engineer_session
```

任务必须说明结果验收方式。只写“把它做好”不构成可委派的 CodingTask。

## 6. 工作流

```text
User Request
  → PM requirement/acceptance
  → Engineer technical plan
  → Implement in DSH/Codex
  → optional Children / Frontier
  → Engineer technical review + tests
  → PM functional acceptance
  → User result
```

技术任务可由 Engineer 直接分解，不要求 PM 审批每个子任务。需求变化、范围删除或用户可见行为变化回到 PM/用户权限域。

## 7. DSH / Codex Adapter

统一接口：

```text
start(session_spec)
resume(session_id, context_delta)
send_task(task_package)
request_park()
cancel(reason)
events(cursor)
collect_result()
```

Adapter 负责 Harness 协议转换，不应把 Harness 专有字段泄露给上层 Task Schema。

## 8. Tool 与 Runtime 边界

Worker 内部直接完成：read/search/edit/shell/git/build/test/MCP/debug loop。

必须上交 Runtime：

- 请求另一个 Role/Agent/Model；
- 创建 Child；
- 请求 Frontier；
- 等待 PM/User；
- Task Blocked；
- Ready for Review/Acceptance；
- Complete/Failed；
- 资源或权限升级。

## 9. Expert 使用

- 难点只需要判断：CONSULT；
- 有清晰、独立、可验收子任务：DELEGATE；
- Frontier DELEGATE 创建独立 Worktree/Branch；
- 返回后由 176B Engineer 做技术 Review；
- PM 只在用户功能与 Scope 层面验收。

## 10. 质量门

### Technical Acceptance

- 代码构建；
- 相关测试通过；
- 无未解释的安全/数据风险；
- 满足架构 DEC；
- Change Provenance 完整；
- 并行冲突已解决；
- 结果可回滚。

### Functional Acceptance

- 用户要求的行为存在；
- 边界行为符合 Acceptance Contract；
- 交付 Artifact 可访问；
- 未静默删减需求；
- 对用户的最终说明与实际状态一致。

## 11. User/PM 决策

Engineer 遇到产品不确定性：创建 ISS 并请求 PM。PM 能依据现有权威决定时写 DEC；不能时请求用户。

一小时无响应：只有 `auto_decidable=true` 且可逆、低风险的问题可由 PM fallback。生产写入、数据删除、付费、公开发布、不可逆 Migration 等持续 `WAIT_USER`。

## 12. Session 与上下文

PM 与 Engineer 为不同持久 Logical Session，共享 Project Bank 但使用不同 Projection。

Engineer Context 接近阈值时生成 Project Snapshot，并在新 Session 中恢复；Rollover 不能丢 DEC、Open ISS、当前 Task、Change Intent、测试状态与未整合 Child Result。

## 13. 验收标准

- Dev Plugin 卸载后 Core 不包含 Coding 专有流程；
- 更换 DSH/Codex 不修改 Dev Profile；
- PM 与 Engineer 可由同一 176B 服务并保持独立上下文；
- 并行写入使用独立 Worktree；
- Expert/Child 结果必须经过 Engineer Review；
- PM 可完成用户可见功能验收并引用客观 Test Evidence。

