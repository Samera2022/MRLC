# 02 — Infra 验证与缺口闭合

## 1. 原则

Infra 已存在只代表拥有待验收实现，不代表 G1 已通过。执行必须先建立事实基线，再决定保留、修复、替换或删除。

## 2. G0：仓库与运行基线

执行者必须产出：

- 仓库/包/服务/进程清单；
- 版本、分支、工作区脏状态；
- 启动入口与依赖图；
- 数据库、消息机制、文件存储和配置来源；
- 当前测试命令与结果；
- CCR/Codex/DSH/A2CM 调用图；
- 当前 Legacy Owner 与写路径；
- 当前可用 Provider、凭据引用和网络限制；
- `baseline_report.md`、`source_target_map.md`、`risk_register.md`。

G0 PASS 条件：每个发布范围组件都有实际位置、Owner、启动方式、数据依赖和验证方式；未知项必须被解析或形成精确外部阻塞。

## 3. G1：Infra 功能矩阵

| 能力 | 必须验证的行为 |
|---|---|
| Identity | ID 全局稳定、不可用显示名代替主键、跨进程不碰撞 |
| Event Store | append-only、项目内序号、幂等键、causation/correlation、订阅、重放 |
| History | 消息/工具/模型/状态历史排序、分页、保留策略、项目隔离 |
| Session | create/bind/snapshot/park/resume/archive、版本固定、崩溃恢复 |
| Task | 合法状态机、CAS transition、依赖、阻塞与解除 |
| Project Bank | ISS/DEC/LES/PRG、不可变 DEC、supersede、引用完整性 |
| Memory | 写入、检索、时间语义、provenance、consolidation、角色投影 |
| Artifact | 内容哈希、不可变版本、敏感性、引用、GC 保护 |
| Lease | acquire/renew/release/expire/fence、防双持有 |
| MCP/Skills | 注册、版本、ACL、Credential Reference、审计 |
| Context | token budget、去重、权限过滤、来源清单、确定性重建 |
| Audit | 只追加、actor/action/decision/result、可导出 |

## 4. 测试方法

每项能力至少包含：

1. 正常路径；
2. 非法输入；
3. 重复请求；
4. 并发写入；
5. 进程在提交前后被终止；
6. 重启与 Replay；
7. 跨项目越权；
8. Schema 升级和降级兼容；
9. 真实持久层测试；
10. 可观测证据。

只运行 mock repository 或 in-memory store 不构成 G1 验证。

## 5. 唯一真源审计

对每一类正式状态列出所有 Writer：

```yaml
state_kind: task
authoritative_store: infra.task_registry
writers:
  - runtime.task_service
legacy_writers:
  - ccr.task_cache
readers: []
cutover_flag: ...
removal_gate: G10
```

任何状态存在两个无明确主从关系的 Writer，G1 不得 PASS。迁移期间临时双写必须满足：Infra 权威、写入带同一 operation_id、持续对账、有硬删除 Gate。

## 6. Replay 与不变量

从空派生库重放 Raw Event + Snapshot，验证：

- Task/Session/Delegation/Lease 状态相同；
- Open ISS 与生效 DEC 相同；
- Artifact/CHG 引用完整；
- Ready Queue 可重建；
- Memory 索引可重建且不改变权威记录；
- 重放两次结果相同；
- 旧 Schema Event 仍可读取。

关键不变量至少包括：

- 已接受 Delegation 必有 Parent、Child、Task 和 Return Contract；
- COMPLETED Task 必有完成事件与证据引用；
- ACTIVE Slot 必有未过期 fenced Lease；
- 生效 DEC 不能被普通 Memory/Consolidation 覆盖；
- Child COMPLETE 不自动让 Parent COMPLETE；
- Project A 的 Context 不含 Project B 私有内容。

## 7. Memory 验证

- 建立固定查询集、时间查询、冲突证据、跨 Session 样例；
- 比较 semantic/BM25/RRF/temporal/rerank 管线；
- 验证 source refs、valid time、confidence、superseded/disputed；
- Consolidation 不删除 Raw History、不修改 DEC、不提升 A2CM 长期 Belief；
- Dev PM、Dev Engineer、A2CM Primary、Frontier 得到不同投影但共享底层证据。

## 8. 缺口分类与动作

每项检查只能落入：

- `KEEP`：实现和测试均满足；
- `HARDEN`：功能存在但缺少并发、持久化、安全或恢复；
- `ADAPT`：行为可复用但接口不符；
- `REPLACE`：核心语义错误或无法可靠修复；
- `REMOVE`：重复真源、空壳或不再需要。

不得使用“基本完成”“暂时够用”等不可验收分类。

## 9. G1 退出条件

- 功能矩阵全部有自动化证据；
- 所有 P0/P1 缺口已关闭；
- 无第二正式真源；
- Replay、不变量、真实数据库并发与恢复测试通过；
- Infra API/Schema 版本固定；
- 后续组件可依赖明确的 SLO 和失败语义；
- 形成 `infra_verification_report.md`，列出测试命令、结果和 Artifact 引用。

G1 PASS 后继续 G2；不得将 Infra 验证当作总项目终点。
