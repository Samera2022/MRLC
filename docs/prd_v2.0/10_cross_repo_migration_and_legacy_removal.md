# 10 — 跨仓迁移、Cutover 与 Legacy Removal

## 1. 原则

- 代码考古、映射和迁移计划由执行 Agent 产生；
- 目标语义由本 PRD 决定，实际代码是迁移起点；
- 先契约与观测，后切换；
- 双读用于比较，单写保证权威；
- 临时双写必须有 operation_id、对账和删除 Gate；
- Cutover 可回滚，但不能丢弃已产生事件；
- Legacy 只读兼容也必须有期限和 Owner。

## 2. Source-to-Target Map

对 CCR、A2CM、Codex、DSH 和已建 Infra 的每个模块记录：

```yaml
source_repo: ...
source_path: ...
capability: ...
current_owner: ...
current_store: ...
callers: []
target_component: ...
action: KEEP|HARDEN|ADAPT|MOVE|FUSE|REPLACE|REMOVE
behavior_tests: []
migration: ...
flag: ...
rollback: ...
removal_condition: ...
```

不得仅列目录；必须覆盖运行入口、后台任务、数据库表、配置、脚本和隐式写路径。

## 3. 跨仓契约

- 使用版本化 Schema/SDK/OpenAPI/Proto 或等价机器可验证合同；
- CI 同时运行 Provider、Worker、A2CM Cognitive Adapter 的 Contract Tests；
- Producer 新版本先兼容旧 Consumer；
- 破坏性变化使用新版本和 Migration；
- 每个部署单元暴露 build/version/schema/profile 信息；
- E2E 记录所有组件版本，避免“本机碰巧兼容”。

## 4. Cutover 阶段

### C0 Baseline

冻结新增 Legacy Writer；建立 Golden Traces、数据快照和回滚点。

### C1 Observe

新链路 Shadow Read/Compute，不改变权威状态；记录差异。

### C2 Canary

单测试项目使用新链路；旧链路保持只读 fallback 或受控回滚。

### C3 Authority Switch

Infra 成为唯一 Writer；所有 Client 经正式 API 写入。

### C4 Full Product Traffic

Dev/A2CM 测试项目全部走新链路；监测错误、延迟、差异和资源。

### C5 Legacy Read-only

旧 Writer 物理禁用或权限撤销；只读兼容有访问告警。

### C6 Removal

删除旧代码、表写权限、任务、配置和旁路；保留经验证的历史导出。

## 5. 数据迁移

- 每个批次有 manifest、source high-water mark、hash/count 和 resumable cursor；
- 使用稳定 ID 映射；
- 时间、排序、causation、provenance 和权限不得丢失；
- 无法映射数据进入 quarantine，不静默忽略；
- 迁移重复执行无额外副作用；
- Cutover 前后运行实体、引用和语义对账；
- 回滚后产生的数据使用受控 forward-import，不长期反向同步。

## 6. Legacy 扫描

自动扫描：

- 旧数据库 Writer；
- CCR History/Memory/Task Store；
- A2CM 平行通用 Memory；
- 直接 Provider 调用绕过 CCR；
- Worker 绕过 Runtime 创建 Child；
- UI 直接改状态；
- 未版本化跨仓 payload；
- hard-coded `model/profile=role`、`provider=role`、`harness=role` 等映射；
- 关键路径 stub/fake/NotImplemented；
- 无 removal Gate 的 Feature Flag。

## 7. G9 与 G10

G9 PASS：所有仓库使用版本化真实契约，真实跨仓 Dev/A2CM 流量已切换，新旧差异为零或有明确裁决。

G10 PASS：旧 Writer、旁路和第二真源已删除或物理禁用；迁移报告、数据对账和回滚证据完整；Legacy 只读兼容项均有经批准的期限。
