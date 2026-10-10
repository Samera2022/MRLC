# 02 — API、身份与一致性

## UI-006 认证

后端从服务端配置解析 actor、项目 allowlist、authority。客户端不能自报授权。凭据只存忽略配置/环境，不用 CCR Key 作为 UI Key、不进 URL、日志或构建产物。所有 API 必须认证，匿名仅可取静态资源和最小 liveness。

Web 使用短期 HttpOnly SameSite Cookie，写入要求同源及 CSRF；TUI 使用受控 Bearer。远程入口要求 TLS；默认 loopback。登录过期/撤销应终止读流和写权限。不同项目默认 deny，列表按身份过滤。

## UI-007 读协议

Snapshot 在一个数据库读事务中读取，cursor 对应该快照切点。返回 schema_version、project_id、cursor、实体版本、能力、服务端时间。事件按序、分页、带 after cursor；SSE 支持断线重连。游标超前、缺口、快照/库切换触发重同步，不能静默忽略。

## UI-008 写协议

命令含 operation_id、expected cursor/version、类型和参数。服务端验证项目、权限、风险、状态机；同一事务保存业务结果、事件和 operation receipt。重复 operation 返回原结果；同 ID 不同参数冲突。CAS 冲突保留草稿，重新加载后再确认。

未知响应先按 operation_id 对账，不生成新 ID 自动重试。外部副作用不能假设与 SQLite 原子；必须走既有 Runtime Saga/Invocation，无法接通时禁用并记缺口。

## UI-009 安全读/写

拒绝与批准留审计。敏感投影、Event、Artifact 都需脱敏；跨项目引用逐个检查。事件和日志按文本渲染，避免 XSS/终端注入。写成功必须有正式 event_id，不能前端乐观改权威状态。

## 路由组

`/api/v1/me`、`projects`、`projects/{id}/snapshot`、`events`、`stream`、`commands`、`operations/{id}`。领域详情与命令按 capabilities 注册；Health 不可宣称依赖全部健康。API v1 内采用加法字段，未知命令/版本必须明确拒绝。

配置 Owner：MRLC 控制面；版本 console.config.v1；默认 loopback:8790、会话 8 小时、只显式项目授权；回滚停止 UI 服务，不删除 Infra 数据或已有审计。
