# 06 — 阶段门与验收

| Gate | 实施 | 退出证据 |
|---|---|---|
| UI-G0 | 分册、来源审计、设计/字段映射 | 文档链接、状态一致性、风险登记 |
| UI-G1 | 认证 API、只读投影、事务命令 | 身份隔离、快照、CAS、幂等、故障测试 |
| UI-G2 | Web 电脑/手机、TUI Shell 与实时读 | 构建、浏览器、PTY、断线/resize |
| UI-G3 | 三端核心写、决策/Review/授权 | 真实 API、并发、拒绝/批准、审计 |
| UI-G4 | Frontier/Dev/A2CM、预算/运维 | 真实领域链路与模型/Worker 证据 |
| UI-G5 | 全回归与三端最终验收 | 干净构建、真机/无障碍、版本化 manifest |

逐步验收，失败不能跳过。页面可先展示真实只读状态，不因此把后续写路径 Gate 标 PASS。

## 最低测试矩阵

- Python 单元/HTTP 集成：无凭据、过期会话、跨项目 ID、CSRF、恶意文本、CAS 多端冲突、幂等参数冲突、DB 重启/回滚、SSE 游标。
- Web：360/375/390/768/1024/1440/1920px、键盘、缩放、touch、offline/online、后台返回；console error 为零。
- TUI：80×24、120×32、过小终端、中文、ASCII/NO_COLOR、Ctrl+C/异常、日志控制字符；真实 PTY。
- 领域：双 Worker Dev、A2CM Promotion、两种 Frontier、未知调用对账、审计导出和新实例恢复。
- 真机：至少一台手机实际浏览器触控、软键盘、后台恢复、授权；仿真不得替代。

## 证据

`completion-evidence/ui-v1/` 存测试日志、截图、PTY、非敏感报告；正式摘要为本目录 `08_execution_status.md`。不得包含 Key、Cookie、个人记忆内容。总体只有全部 mandatory PASS 才 COMPLETE；必要凭据/真实服务/真机缺失时记录阻塞对象与本地可完成工作。
