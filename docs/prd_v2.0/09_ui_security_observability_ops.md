# 09 — 统一 UI、安全、可观测性与运维

## 1. 统一控制面

用户面对一个统一控制面，必须同时提供电脑 Web、手机 Web 和交互式 TUI 三种呈现方式，共享 Infra 真源与 Runtime/Policy API。CLI 保留用于自动化，不能代替交互式 TUI。三端核心功能语义、权限和审计一致，布局可按设备适配；设计基线见 `docs/design/mrlc-unified-ui.md`。必须显示：

- Project/Milestone；
- PM、Engineer、A2CM 等 Logical Session；
- Task 与依赖；
- Task State 和 Slot State；
- Child/Frontier 模式与进度；
- ISS/DEC/WAIT_USER；
- Worktree/CHG/Test/Review；
- Provider、预算和 Usage；
- 告警、恢复和降级状态。

默认视图使用产品语义；Debug View 展示 Provider/Harness/Event/Trace/Context Manifest。

## 2. 操作

- 发起项目/任务；
- 回答 ISS；
- 修改可授权优先级；
- 打开/关闭 Frontier DELEGATE；
- 查看/取消调用或 Child；
- 查看 Review/Rework；
- 导出审计和证据；
- 触发经授权的备份/恢复演练；
- 不允许 UI 绕过 Runtime 直接改数据库状态。

## 3. 权限与风险

风险：R0 read-only、R1 reversible local、R2 significant recoverable、R3 external/sensitive、R4 destructive/irreversible/financial/public。

- R0/R1 可按 Policy 自动；
- R2 需要相应 Role Authority；
- R3/R4 默认用户明确授权；
- 风险由 action+target+environment Policy 判定，不只靠模型自报；
- 权限决策包含 actor/profile/project/action/target/risk/budget/authority；
- 所有拒绝和批准进入审计。

## 4. Secret 与隐私

- Secret 仅通过引用注入执行环境；
- Prompt、Event、Artifact、日志和错误中进行脱敏；
- Cross-project deny by default；
- ContextBundle 有 sensitivity 与 disclosure manifest；
- Frontier 最小披露；
- A2CM 个人状态默认敏感；
- 导出、删除、外发需权限；
- 自动化测试包含 canary secret 泄露扫描。

## 5. Observability

每次跨服务链路使用统一 trace/correlation/causation：

- Event append/consume；
- Task transition；
- Scheduler/Lease；
- Worker dispatch/tool/result；
- Provider invocation/stream/usage；
- Memory retrieval/projection；
- Artifact/CHG/Commit；
- Review/Acceptance。

指标至少包括：延迟、错误、队列、Slot、Lease、Context、检索、调用成本、重试、Unknown、Task accept/rework、ISS age、冲突、RPO/RTO。

## 6. 告警

- Outbox/Inbox 堆积；
- Event sequence 缺口；
- Snapshot/Replay 对账失败；
- Lease/Worker/Child 孤儿；
- Provider UNKNOWN 超时；
- 预算异常；
- R3/R4 无授权尝试；
- Secret canary 泄露；
- Context 异常膨胀；
- Worktree 泄漏；
- Migration 差异；
- 备份失败或超过 RPO；
- 恢复演练超 RTO。

## 7. Runbook

必须有并实际演练：

- Infra/数据库不可用；
- Event Publisher/Consumer 停止；
- Scheduler 重启；
- Worker 失联/孤儿；
- CCR/Provider 不可用；
- Provider UNKNOWN；
- Artifact Store 不可用；
- Memory 索引损坏重建；
- Snapshot 损坏；
- 数据库从备份恢复；
- Migration 回滚；
- Secret 轮换；
- 预算误配置；
- Worktree/Branch 清理。

每份 Runbook 包含检测信号、影响、禁止动作、诊断、恢复、验证、回滚、升级和证据保存。

## 8. G8 验收

- 电脑 Web、手机 Web、交互式 TUI 分别通过核心业务、断线恢复、权限及状态一致性验收；三端新增要求不能由既有 CLI 验收证据自动覆盖。
- 用户能从统一控制面启动并观察 Dev/A2CM E2E；
- UI 状态与权威状态一致，断线重连不丢进度；
- Debug View 可追踪一次完整请求；
- 权限、Secret、跨项目隔离和预算测试通过；
- 告警可由故障注入触发并恢复；
- Runbook 不只是文档，关键项有演练记录；
- UI 不包含绕过 Policy 的隐藏写路径。
