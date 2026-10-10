# 01 — 信息架构与真源

## UI-001 三端

Desktop Web、Mobile Web、TUI 是正式用户入口。Web 共享响应式组件，TUI 共享 API 而不共享 DOM。禁用功能必须说明原因；缺权限、无数据、服务不可用与加载中不能混淆。

## UI-002 工作空间

全局：Command、Projects、Scheduler、Frontier、Decisions、Budget、Observe、Operations、Admin。
项目：Overview、Tasks、Sessions、Delegation、Decisions、Reviews、Artifacts、Memory、Evidence、Debug。

Project 为当前访问边界；详情通过稳定 ID 定位。项目默认入口是群聊、消息输入和负责角色回复；总览和任务表为辅助视图。Strata 与 Slot 有正式资源入口，不隐藏于 Debug；Harness、Context、Trace 按需展开。不硬编码模型与角色绑定，不展示移除的 27B 组件入口。详见第 09 分册。

## UI-003 状态

Task State、Session Lifecycle、Slot State 三轴分列；保留后端枚举原值并给出中文标签。NONE、UNKNOWN、未取得数据不可映射为空闲。Worker 完成不能映射为最终验收通过。

## UI-004 读模型

数据来自 Infra：Project、Task、Dependency、Session、Bank、Event、Artifact、Memory、Delegation、Scheduler、Usage、Audit。投影须注明来源、时间、能力可用性和分页信息；不能合成健康指标、费用或里程碑。实时健康与历史证据分开。

## UI-005 决策与 Review

统一 Inbox 展示 ISS、影响、风险、可逆性、fallback 条件。R3/R4 永不自动倒计时批准。Review 显示验收合同、返回物、测试、反证和审查者；Dev 与 A2CM 通过领域视图扩展，不复制通用控制面。
