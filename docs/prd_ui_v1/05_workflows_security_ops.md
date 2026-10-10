# 05 — 领域流程、安全和运维

## UI-019 Runtime / Dev

UI 请求经 Runtime 和 EventedInfra，不能按任意 target_state 写数据库。依赖阻塞需说明；结果展示 CHG/Worktree/Branch/Test/Commit/ReturnPackage；Review 校验 Owner、状态和合同，不允许用户界面冒充 Child/Parent 身份。

## UI-020 Frontier

CONSULT 保留 Owner、Advice 可修改/拒绝；DELEGATE 显式权限、Child、隔离 Worktree、预算、披露清单、Return Contract 和 Parent Review。关闭开关阻止新调用，不无条件终止已有工作；取消显示请求中/成功/未知，不假设 HTTP 返回即执行完成。

## UI-021 A2CM

Observation→Candidate→Policy/Primary Review→Promotion。支持反证、争议、延期、不确定性与版本；敏感个人信息默认遮蔽。领域状态只有领域服务提升，UI 不能直接写 Belief。

## UI-022 预算与观测

费用缺报价标未知，不能把 Token 当金额；按 Project/Task/Mode 区分。展示警戒/硬阈值、重试、UNKNOWN、Slot/Lease、调用时延、恢复 RPO/RTO。历史失败计数不冒充当前告警。

## UI-023 运维

Runbook：检测→诊断→计划→授权→执行→验证→证据。备份目标限定配置目录；恢复到新实例演练，绝不覆盖活动库。高风险授权绑定 actor、动作、目标、版本、有效期；不接受随意非空字符串作为已授权凭证。

## UI-024 管理

显示身份范围、Profile/Policy 版本、Worker/Provider 能力与真实连接状态；Credential 只引用。服务端能力注册决定可执行动作，未知/缺失接口禁用并明确列入未完成项，不能当完成。
