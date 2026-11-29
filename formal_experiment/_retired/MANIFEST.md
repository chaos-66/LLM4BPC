# 退役迁移清单

**迁移日期**：2026-07-15  
**迁移原则**：只迁移已被替代、仅供历史追溯或不应继续出现在活动目录的文件；
不删除数据，不触碰根 `references/`、根 `archive/`、Gold、正式结果或活动审核面。

| 原路径 | 归档路径 | 理由 / 活动替代物 |
|---|---|---|
| `docs/history/2026-07/CCF_C_POSITIONING_AND_SUPERVISOR_FIGURE.md` | `_retired/docs/2026-07/CCF_C_POSITIONING_AND_SUPERVISOR_FIGURE.md` | 日期版导师材料；当前路线见 `docs/MASTER_PIPELINE.md` |
| `docs/history/2026-07/CURRENT_HANDOFF_2026-07-12.md` | `_retired/docs/2026-07/CURRENT_HANDOFF_2026-07-12.md` | 旧交接；当前状态见 `docs/PROJECT_AUDIT.md` |
| `docs/history/2026-07/DATA_TRANSLATION_PROTOCOL.md` | `_retired/docs/2026-07/DATA_TRANSLATION_PROTOCOL.md` | 旧翻译协议；仅保留数据来源追溯 |
| `docs/history/2026-07/EStG_150_SAMPLING_PROTOCOL.md` | `_retired/docs/2026-07/EStG_150_SAMPLING_PROTOCOL.md` | 旧抽样协议；当前成员锁见 `docs/ESTG150_DATA_MAP.md` |
| `docs/history/2026-07/EXPERIMENT_FOR_BEGINNER.md` | `_retired/docs/2026-07/EXPERIMENT_FOR_BEGINNER.md` | 已被中文目录地图和主 Pipeline 取代 |
| `docs/history/2026-07/REORGANIZATION_PLAN.md` | `_retired/docs/2026-07/REORGANIZATION_PLAN.md` | 已执行的旧整理计划 |
| `docs/history/2026-07/STATUS_REPORT.md` | `_retired/docs/2026-07/STATUS_REPORT.md` | 日期版旧状态 |
| `docs/history/2026-07/STATUS_SNAPSHOT_2026-07-12.md` | `_retired/docs/2026-07/STATUS_SNAPSHOT_2026-07-12.md` | 日期版旧快照 |
| `docs/history/2026-07/SUN2024_FINAL_GAP_AND_ROADMAP.md` | `_retired/docs/2026-07/SUN2024_FINAL_GAP_AND_ROADMAP.md` | 旧路线；当前路线见主 Pipeline |
| `docs/changes/ESTG150_HUMAN_REVIEW_START_GATE_SPLIT_CHANGESET_2026-07-13.json` | `_retired/changes/2026-07/ESTG150_HUMAN_REVIEW_START_GATE_SPLIT_CHANGESET_2026-07-13.json` | 已记录的历史变更集 |
| `docs/changes/ESTG150_LLM_ASSISTED_V2_CHANGESET_2026-07-13.json` | `_retired/changes/2026-07/ESTG150_LLM_ASSISTED_V2_CHANGESET_2026-07-13.json` | 已记录的历史变更集 |
| `docs/changes/ESTG150_REVIEW_GATE_GOVERNANCE_ALIGNMENT_CHANGESET_2026-07-13.json` | `_retired/changes/2026-07/ESTG150_REVIEW_GATE_GOVERNANCE_ALIGNMENT_CHANGESET_2026-07-13.json` | 已记录的历史变更集 |
| `docs/changes/ESTG150_REVIEW_TOOL_READY_CHANGESET_2026-07-13.json` | `_retired/changes/2026-07/ESTG150_REVIEW_TOOL_READY_CHANGESET_2026-07-13.json` | 已记录的历史变更集 |
| `outputs/reports/experiment_design_overview.svg` | `_retired/outputs/reports/2026-07/experiment_design_overview.svg` | 旧设计图，不是冻结结果生成物 |
| `outputs/reports/experiment_overview_for_supervisor_2026-07-12.html` | `_retired/outputs/reports/2026-07/experiment_overview_for_supervisor_2026-07-12.html` | 日期版旧导师概览 |
| `data/development/legacy_r15_0/sun_rule_only_manifest.json` | `_retired/data/legacy_r15_0/sun_rule_only_manifest.json` | R15.0 历史输出，不得混入当前 development/formal 结果 |
| `data/development/legacy_r15_0/sun_rule_only_predictions.jsonl` | `_retired/data/legacy_r15_0/sun_rule_only_predictions.jsonl` | R15.0 历史输出，只保留回归证据 |
| `data/development/human_review/convert_jsonl_to_json.py` | `_retired/data/human_review_user_audit/convert_jsonl_to_json.py` | 只服务于已退役熟悉用副本 |
| `data/development/human_review/estg150_review_pack_user_audit_v1.json` | `_retired/data/human_review_user_audit/estg150_review_pack_user_audit_v1.json` | 被五层 Layer E 审核面取代 |
| `data/development/human_review/estg150_review_pack_user_audit_v1.jsonl` | `_retired/data/human_review_user_audit/estg150_review_pack_user_audit_v1.jsonl` | 被五层 Layer E 审核面取代 |
| `scripts/build_user_override_review_pack.py` | `_retired/scripts/build_user_override_review_pack.py` | 只生成已退役熟悉用副本 |
| `docs/AUDIT_LOG.md` | `_retired/logs/AUDIT_LOG_legacy_through_event_29.md` | 迁移前旧人类日志；新入口为 `docs/EXPERIMENT_LOG.md` |

机器事件日志没有归档或重写：`docs/AUDIT_EVENTS.jsonl` 原样迁移为
`docs/EXPERIMENT_EVENTS.jsonl`，其中事件 1—29 保持原始 JSONL 内容。


## 2026-09-23：已完成人工审核的 Stage 3 binding v1

- 归档包：`_retired/review_batches/stage3_binding_v1_20260922.zip`。
- 用户于 2026-09-22 完成 30/30 项确认并要求归档；包内保存 50 个原文件：
  blank/proposal/AI 初审与 checklist、旧验证与 blocked 报告、临时审核工具及其
  测试说明、原人工决定及 31 份备份。原路径和每个文件哈希见包内
  `ARCHIVE_MANIFEST.json`；内容逐字节核验后才从活动区移除。
- ZIP SHA-256：`dafb4f98090e8dd1c21008b2ef3a4f11a8fdbd8984d091297c4f822a21860db4`。
- 唯一活动结果：`data/development/stage3_synth/stage3_binding_human_decisions_v1.json`，
  与原人工决定逐字节一致，SHA-256：
  `1434da07946484e7bae95e7af959930d3f154c375df733ae146bbdd54191ce9f`。
- 本批状态 `human_review_complete`，`is_gold=false`；不自动补填 5 个空 action、
  8 个空 actor，也不把 10 项 process-only 顺序升级为法规顺序。
- 本包只供明确的历史追溯，禁止默认搜索、队列扫描、导入或自动恢复。

## 2026-11-30：Part 2 非主线 Prompt 封存

- 用户指定主版本为 Part 2 与最新 E/S/J 消融共用的原版 v6（完整组 `111`）。
- 归档包：`_retired/prompts/part2_legacy_20261130_v1.zip`；共 79 份此前已被 Git
  版本化的旧候选、模块、说明和配套清单。包内 `ARCHIVE_MANIFEST.json` 保存原路径、
  原字节数及 SHA-256；没有加入本机受限情态例句、Gold、预测、凭据或缓存。
- ZIP SHA-256：`933f4c2c10d5d3d6b523fe05b796a02b6dad331517c87ee4bbd568d9871a9320`。
- 活动入口为 `prompts/README.md`，生命周期登记为 `prompts/registry.json`。
  旧文件因冻结 manifest、历史构建器和回归测试仍引用原路径而原位保留兼容副本，
  字节不改，从常规搜索和活动文件目录排除；不能当作当前候选或新任务入口。
- 不导入或执行归档包，不把已取消的 Rules+LLM 恢复活动，不改既有运行结果及绑定。
  德语情态调优和 E1-R19 的本地材料与历史运行单独保留，不复制进本包。
