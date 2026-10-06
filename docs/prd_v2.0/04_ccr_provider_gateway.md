# 04 — CCR 与真实 Provider Gateway

## 1. 边界

CCR 只负责：

- Provider Credential Reference 与 Endpoint；
- Model Catalog/Capability；
- 路由、Fallback、Retry、Circuit Breaker；
- Streaming、Cancel、Status；
- Usage、Token、费用和速率限制；
- 本地 Fast Cognition/高质量认知 Profile 与远端 Frontier 的调用适配。

CCR 不负责 Task Owner、Project Bank、Memory、Session 生命周期、Child Review 或完成判定。

Fast Cognition 表示低成本、低延迟、质量较低的模型能力档位，不绑定具体参数规模、模型名称或 Provider。CCR 根据 Profile、可用性和预算选择实际 Backend；当前没有独立 Fast Cognition Backend 时，可以显式回退到 176B，并记录候选、最终选择和回退原因。

## 2. 标准接口

```text
resolve(ModelRequirement, RoutingPolicy) -> ModelRoute
invoke(InvocationRequest) -> InvocationHandle
stream(handle, cursor) -> InvocationEventStream
cancel(handle, reason) -> CancelResult
status(handle) -> InvocationStatus
usage(UsageQuery) -> UsageReport
reconcile(invocation_id) -> ReconciliationResult
```

每个请求包含：`invocation_id`、`idempotency_key`、project/task/session、capability、mode、context/artifact refs、output contract、timeout、budget、sensitivity 和调用者权限证明。

## 3. Provider Adapter 合同

每个真实 Provider Adapter 必须实现：

- 请求构造与模型映射；
- Secret 安全读取；
- 流式事件归一化；
- tool/structured output 能力声明；
- timeout/cancel；
- Provider request id；
- usage/finish reason；
- 错误分类；
- 重试安全性声明；
- 可用性健康检查。

不得把 API Key、完整敏感 Prompt 或 Credential 内容写入日志、Event 或 Artifact。

## 4. 错误模型

至少区分：

- `INVALID_REQUEST`：永久失败；
- `AUTHENTICATION_FAILED`：外部配置阻塞；
- `PERMISSION_DENIED`：永久失败或需 Authority；
- `RATE_LIMITED`：按 Retry-After；
- `PROVIDER_UNAVAILABLE`：可 Fallback；
- `TIMEOUT_BEFORE_ACCEPT`：可按 Policy 重试；
- `TIMEOUT_AFTER_ACCEPT`：进入 UNKNOWN/reconcile；
- `STREAM_INTERRUPTED`：保留部分输出并 reconcile；
- `BUDGET_REJECTED`：不发起调用；
- `OUTPUT_CONTRACT_VIOLATION`：可进行受限修复或返回失败；
- `CANCELLED`、`CANCEL_UNKNOWN`。

## 5. 路由与 Fallback

- Route 决策输入包括 capability、Profile、模式、上下文长度、质量、延迟、预算、敏感性和可用性；
- Fallback 不改变 Task Owner 或 CONSULT/DELEGATE 模式；
- 不允许在不兼容模型间静默降级结构化合同；
- Frontier DELEGATE 不得静默退化为 CONSULT；
- 本地模型切换也必须保留 invocation、usage 和 finish reason；
- 每次路由记录候选、选择理由和被排除原因。

## 6. 真实调用验证

最终验收至少需要：

1. 一个真实 Fast Cognition Profile 调用；实际 Backend 可以是 176B，但必须记录 Profile、最终 Backend 和路由原因；
2. 一个真实本地 176B 高质量认知 Profile 调用；
3. 一个已配置 Frontier 的真实 CONSULT；
4. 开启权限后，一个真实 Frontier DELEGATE；
5. Streaming 正常结束；
6. 用户取消；
7. Provider 超时；
8. 速率限制或受控模拟的同类错误；
9. Fallback；
10. 调用已执行但响应丢失的对账测试；
11. usage 与 Provider 返回对账；
12. 硬预算在请求发出前阻止调用。

受控故障可由代理/测试 Provider 注入，但成功路径必须使用真实 Provider，不能全部由 Fake 代替。

## 7. CONSULT 与 DELEGATE

CONSULT 返回 AdvicePackage，Requester 保留所有权。

DELEGATE 调用必须绑定已有 Child Task/Session/DelegationRelation/Return Contract；CCR 仅执行模型调用，不负责创建这些对象。模型 COMPLETE 只产生 Child Return 候选，最终状态由 Runtime 事务提交。

## 8. 预算

- 预估与实际 usage 分开记录；
- 支持 Project/Task/Role/Mode/Provider/日预算；
- 软阈值通知或降级；
- 硬阈值阻止新调用；
- 已发起且不可安全中断的调用继续收尾并记账；
- 未知结果不得自动无限重试；
- 重试和修复调用分别计费并建立 causation。

## 9. G3 验收

- CCR 中无项目状态正式 Writer；
- 标准接口全部由生产 Adapter 实现；
- 本地与远端真实调用证据完整；
- 错误、取消、Fallback、Unknown 和对账路径通过；
- usage/预算/权限可审计；
- Secret 泄露测试通过；
- Provider 不可用时 Runtime 得到明确失败而非伪成功。
