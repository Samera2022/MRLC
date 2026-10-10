# MRLC UI Completion PRD v1

状态：用户批准设计，执行中。2026-10-08。

规范来源：`docs/design/mrlc-unified-ui.md`、PRD v2.0 第 06/09 分册。本文拆分实施合同，不缩减已批准的三端范围。冲突时最新用户要求优先，其次本包安全/一致性要求，再次设计细节。原 G12 PASS 不能证明新增 UI 完成。

## 交付

电脑 Web、手机 Web、真实交互式 TUI 共用一个 API/Infra 真源；CLI 继续用于自动化。每端完成项目/任务、决策、Review、调度、Frontier、A2CM、审计/运维操作，不以其他端链接代替自身核心操作。

## 阅读顺序

1. `01_scope_and_information_architecture.md`
2. `02_api_identity_consistency.md`
3. `03_desktop_mobile_web.md`
4. `04_terminal_ui.md`
5. `05_workflows_security_ops.md`
6. `06_phases_and_acceptance.md`
7. `07_traceability.md`
8. `09_project_conversation_and_resources.md`：项目群聊、负责角色回复与 Strata 资源，主交互定位以此修正为准。

## 执行纪律

- 每阶段先测试失败路径，再实现、回归、记录证据。所有默认技术决定记入 ISS/DEC；ISS 只记问题。
- 不清理用户未提交改动、不操作来源仓服务、不安装第二套正式数据库。测试必须使用临时库。
- 不将静态页面、HTTP 200、组件截图当真实工作流通过；依赖不可用明确 BLOCKED/UNAVAILABLE。
- 提交遵循 `docs/instructions/git-workflow.md`：列明路径/分支/英文消息后等确认，不因自主开发而绕过。
- 可继续的本地工作必须推进；只有实际必须用户决定、必要外部资源缺失或未授权危险操作才暂停。

## 完成定义

UI-G0–UI-G5 全部 PASS；真实三端核心路径、权限、幂等、重连、可访问性有证据；手机仿真和真机分开；新增代码中无关键 Stub；测试与运行使用同一构建版本。任何未满足项都使总体保持 IN_PROGRESS 或具体 BLOCKED。
