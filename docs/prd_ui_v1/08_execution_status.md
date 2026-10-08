# UI v1 执行状态

日期：2026-10-08。

## 当前结论

- Overall：IN_PROGRESS；本轮完成的是 UI 设计要求的表现层与投影增强，不代表 UI-025–028 或 UI-G4/G5 全部验收通过。
- UI-G0：PASS（分册、来源审计、设计/字段映射已落盘）。
- UI-G1：PASS（认证、项目隔离、快照/游标、CAS、幂等、审计与重连合同测试通过）。
- UI-G2：PASS（电脑/手机 Web 仿真、真实 PTY、resize、中文、无色和退出恢复证据已保存；本轮新增快捷导航与资源/群聊布局回归）。
- UI-G3：PASS（项目/任务/Session/优先级/Issue/Review/高风险授权的真实事务命令与权限拒绝测试通过）。
- UI-G4：仍未通过（Frontier/Dev/A2CM 的实时执行绑定和完整跨域链路证据不足）。
- UI-G5：仍未通过（真实手机、屏幕阅读器和 G4 领域链路尚未具备验收条件）。

## 本轮已实现

- 项目总览增加待处理动作入口、按 Task State 分组的任务流、资源摘要和最近事件时间线。
- 任务/Issue/Session 等检查器改为产品语义字段；基础设施原始字段仅在显式 Debug Mode 展开，并保持敏感信息脱敏。
- Task 投影补充同项目依赖及依赖状态；`NONE` 统一显示为“资源状态未确认”，不再伪装为空闲或未分配。
- 群聊侧栏在电脑端显示角色与 Strata 资源；移动端使用可展开的角色/资源详情区域。
- 增加 `Ctrl/Cmd+K` 快速导航，仅允许安全的只读页面跳转，不绕过任何授权动作。
- TUI 资源和 Slot 显示沿用“未确认/未知”语义。

## 本轮验证

- `node --check ui/console/web/app.js`：通过。
- `python3 -m compileall -q infra ui`：通过。
- 控制面契约、操作、群聊和三端测试：`27 passed, 1 skipped`；补充回归：`13 passed, 1 skipped`。
- `git diff --check`：通过。
- 浏览器真实业务链路仍需在具备 Playwright 与测试服务的环境中运行；现有自动化证据不覆盖真实 Strata 占用、跨模块真实 Provider 回复、Frontier Child/Review、物理手机和屏幕阅读器。

## 未完成与边界

- `infra/console_resources.py` 当前只能确认模型发现，不能从 Strata 原生接口证明实时占用、队列、释放或外部请求占用；UI 必须继续显示 UNKNOWN/UNSUPPORTED，不能推断空闲。
- 群聊已有持久化入口和责任解析，但尚未形成两个真实模块的 Runtime → Session → Task → Invocation → Reply 完整证据链；跨模块 Delegation 仍未接通。
- Frontier CONSULT/DELEGATE、A2CM 候选提升、Evidence Graph、完整 Debug Trace、Command Palette 的业务动作、以及完整 Operations Runbook 仍未全部实现。
- `feat/epic-0-infra-foundation` 是当前用户批准的功能分支；本阶段变更尚未提交，需按 Git 规范先列出清单、commit message 和目标分支，等待用户确认后提交。

## 历史与外部条件

- 当前根工作区无 `dev` 分支，沿用既有用户批准的功能分支，不创建或切换新分支。
- `ui/console/__init__.py` 是既有未跟踪导出文件，保留不改。
- 物理手机与屏幕阅读器属于独立外部验收条件，不以 Chromium 仿真或静态证据伪造 PASS。
