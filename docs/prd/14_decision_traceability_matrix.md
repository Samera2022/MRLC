# 14 — 决策追溯与旧 PRD 兼容矩阵

## 1. 目的

本表明确早期设计在 v1.0 中的状态，防止实现者把历史方案和最终方案同时当成规范。

| 早期设计/说法 | v1.0 状态 | 最终裁决 | 落点 |
|---|---|---|---|
| CCR 是模型、History、MCP、Skills、工作流中心 | 修改 | 公共能力迁入 Infra；CCR 收缩为 Model Gateway | 02, 04 |
| Infra 主要来自 CCR | 扩展 | Infra 同时吸收 CCR 与 A2CM 的通用模块 | 02, 03 |
| A2CM 自带通用 Memory | 废弃 | 只有唯一 Infra-Memory；A2CM 是客户端 | 03, 09 |
| CCR Memory 与 A2CM Memory 并存 | 明确否决 | 二者只是迁移来源，按模块选优 | 03 |
| 27B 固定为 PM | 废弃 | 27B 默认 Agent Tool/Fast Cognition；Role/Model 解耦 | 01, 05 |
| 176B 固定为 Engineer | 修改 | 176B 是共享高质量资源，可承载 PM、Engineer、A2CM 等独立 Session | 05, 06, 08 |
| PM–Engineer 是两个固定 Agent | 废弃 | 是 Owner–Executor Delegation 的领域模板 | 05 |
| 通用 P-E 是后端，Dev/A2CM 是前端 | 废弃 | Core 是 Runtime/Framework；Dev/A2CM 是 Plugin；UI 才是前端 | 01, 05 |
| Dev 与 A2CM 各写适配层 | 保留并精确化 | 各自使用 Profile+Policy+Adapters，但不复制 Core | 08, 09 |
| 高级模型永远是顾问 | 修改 | 支持 CONSULT 与 DELEGATE | 07 |
| 开关一开，高级模型总是 Engineer | 否决 | 开关只授权 DELEGATE；每次仍选择 mode | 07 |
| 高级模型可直接提交最终结果 | 否决 | DELEGATE 是 Child；必须 Parent Review；不可直接 merge/write belief | 07-10 |
| TAKEOVER | 延后 | v1.0 非目标 | 00, 07 |
| Worker 的所有 Tool Call 经过 Orchestrator | 否决 | 普通 Tool 留在 Worker；跨角色/工作流事件上交 | 02, 08 |
| 两个 176B 实例分别给 PM/Engineer | 修改 | 一个共享服务，初始 active capacity=2 | 06 |
| Logical Session 固定 Slot | 否决 | Session 与 Slot 分离，保留 affinity | 06 |
| TURN_END 表示可以释放 | 否决 | 必须区分 TURN_END/YIELD_POINT/TASK_COMPLETE | 06 |
| 阻塞 Parent 保持 Slot 等 Child | 默认否决 | Hard-blocking Parent 通常 Park 并释放 | 06 |
| Child Complete 后回全局队尾 | 修改 | 先进入 Family Review Reservation | 06, 10 |
| 并行写 Agent 共用工作目录 | 否决 | 独立 Worktree+Branch | 10 |
| Git 无文本冲突即安全 | 否决 | 必须检测 Semantic Conflict 与 Change Intent | 10 |
| 冲突直接交第三 Agent | 修改 | 优先 5.1 原 Session 会商；失败再 5.2 Arbiter | 10 |
| open_issues 中删除 resolved 条目即删除记录 | 否决 | 只从 View 消失，底层 ISS 保留并关联 DEC | 11 |
| 决策可直接编辑 | 否决 | 新 DEC supersedes 旧 DEC | 11 |
| 用户一小时未回复后 PM 总能决定 | 否决 | 仅 auto-decidable、可逆、低风险；危险动作持续等待 | 11, 12 |
| Memory 等于正式项目事实 | 否决 | Raw History、Project Bank、Long-term Memory 三层分离 | 03, 11 |
| A2CM Frontier 输出可直接写 Belief | 否决 | 必须回到 176B Primary 做多重检查与 Promotion | 09 |
| 初始就需要第三 Slot | 延后 | 先测 capacity=2，数据证明后再评估 | 06, 13 |

## 2. v0.3 内容继承映射

| v0.3 分册 | v1.0 继承位置 | 变化 |
|---|---|---|
| Orchestrator Compute Pool | 05, 06, 08, 09 | 增加通用 Runtime/Plugin 抽象与 Frontier 双模式 |
| Cooperative Scheduler | 06 | 保留双状态、Park、Reservation、反饥饿；统一进平台 |
| Structured Subagent Runtime | 05, 10 | 保留生命周期；与 Frontier DELEGATE 复用 |
| Multi-Agent Code Coordination | 10 | 保留 Worktree、Provenance、5.1/5.2 |
| Infra Project Bank | 11 | 保留 ISS/DEC/LES/PRG；强化真源层级 |
| Runtime Event Contracts | 04, 11 | 扩展 Frontier mode 与统一 Plugin 事件 |

## 3. 规范术语替换

| 不再推荐 | 推荐术语 |
|---|---|
| Generic PM–Engineer backend | Agent Runtime + Delegation Framework |
| Dev/A2CM frontend | Dev Plugin / A2CM Plugin |
| CCR Expert Center | CCR Model Gateway |
| Expert Request（含义不明） | Frontier CONSULT 或 Frontier DELEGATE |
| Agent finished | COMPLETE_CLAIMED 或 ACCEPTED，必须明确 |
| Session status（混合） | Task State + Slot State + Session Lifecycle |
| Memory fact | Raw Event / Bank Record / Memory Item，必须明确 |

## 4. 实现审查问题

代码审查时必须能回答：

1. 这段逻辑是通用机制还是领域策略？
2. 若删除 Dev Plugin，Core 是否仍可运行？
3. 若删除 A2CM Plugin，Infra-Memory 是否仍完整？
4. Role 是否被模型名或 Harness 写死？
5. 这是 Tool Call、Agent Tool、CONSULT 还是 DELEGATE？
6. Task Owner 在调用前后是谁？
7. 状态属于 Raw History、Project Bank、Memory 还是 Runtime Projection？
8. Crash 后能否由 Event/Snapshot 恢复？
9. 高风险动作是否需要用户？
10. 是否引入第二个真源或永久兼容层？

任一问题答不清，说明实现偏离 v1.0。

