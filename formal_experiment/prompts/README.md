# LLM-SE 合规语义抽取提示词

按 2026-11-30 用户决定，Part 2 与 E/S/J 消融共用的主提示词统一命名为
**LLM-SE 合规语义抽取提示词**（LLM-SE Semantic Extraction Prompt），完整组为 `111`。
以实验绑定和文件 SHA-256 识别版本，不按修改时间、文件内标题或试验分数选版本。

[LLM-SE 合规语义抽取提示词](LLM-SE_合规语义抽取提示词.md) 按 Base、E、S、J 四层组织。使用模板时，将 `{sample_id}`、`{source_text}` 替换为样本标识和原文，将 `{schema_source}` 统一替换为登记在 `registry.json` 的 `primary.prompt_document.schema_source` 值。
GDPR-33 实验中实际调用的冻结原文见下表。

| 用途 | 唯一来源 | 说明 |
|---|---|---|
| Part 2 完整提示词 | [LLM-SE 合规语义抽取提示词](sun_compat/direct_llm_sun_record_prompt_v6_d1r1_2026_08_05.md) | 通用运行器 `scripts/run_direct_llm.py` 的默认值 |
| 消融提示词 | [E/S/J 八组及清单](sun_compat/ablation_v2_factorial/) | 位序为 E、S、J；`111` 是完整组 |
| 版本、哈希与归档登记 | [registry.json](registry.json) | 区分主版本、消融臂、辅助材料和历史兼容副本 |

主版本 SHA-256：`3aa64877cd4c4dae9f13cb40d102c3c9b04cc9bee5d478c34ad04621c0ede895`。
以下文件逐字节相同，后两份是论文实验包中的冻结副本：

- `sun_compat/ablation_v2_factorial/direct_llm_v6_111.md`；
- `../paper_experiments/02_estg150_table_I/method/LLM-SE_prompt.md`；
- `../paper_experiments/03_estg150_table_II_ablation/prompts/111.md`。

E 是语义示例，S 是六要素语义解释规则，J 是显式 JSON 输出契约。
其余七组只用于消融，不能因某组得分最高就替换完整版本。
最近的 [GDPR-33 消融预检](../outputs/reports/gdpr33_v6_prompt_ablation_v1_preflight.json)
绑定同一套 LLM-SE E/S/J 八组提示词；[运行清单](../outputs/reports/gdpr33_v6_prompt_ablation_v1_manifest.json)
记录已完成运行。EStG 表 I 与表 II 的 `111` 使用各自保存的预测，
共用提示词不代表预测、模型调用或指标可以互换。

旧路径中的 `v6`、文件内标题及 `version` 注释中的 `v5` 仅为历史兼容标记，
不作为当前展示名称。为保留实验哈希，本轮不改冻结文件的路径和原文；
实际是六个示例，文中的“四个示例”也是历史措辞。

## 其他版本的归档方式

旧版本、plain、simplification、旧消融、actor refinement、modular 及其 refinement、
已取消的 Rules+LLM 提示词统一登记为 `archived_compatibility`，原字节另存到
[`_retired/prompts/part2_legacy_20261130_v1.zip`](../_retired/prompts/part2_legacy_20261130_v1.zip)。
包内 `ARCHIVE_MANIFEST.json` 列出原路径、字节数和 SHA-256；归档包本身的哈希见 registry。

这些文件仍被旧 manifest、构建器或回归测试按原路径引用，因此原位保留历史兼容副本，
不作为新任务或新实验的默认选择。`.ignore` 将它们排除出本目录的常规 `rg` 搜索，
生成的 `docs/FILE_CATALOG.md` 也不再把它们列为活动文件。
确需追溯时可按 registry 指定路径读取，或对本目录显式使用 `rg --no-ignore`。
历史复现仍可显式指定原 `--prompt-name`；归档状态不授权恢复已取消方法或发起 API。

中文辅助、AI 审核、dry-run 和 fixture 属于辅助任务材料，按原职责保留，
不能当作 Part 2 完整抽取提示词。德语情态调优、22-shot/E1/S1 和统一 E1-R19 的
本地材料及已有运行记录保留各自来源；它们不覆盖本次选择的主提示词，
不被复制进可推送归档包。`docs/agent_prompts/` 是 Agent 派工说明，不属于模型抽取版本。

本次统一入口与封存不重跑实验，不改 Gold、预测、结果或冻结 manifest；
真实 LLM/API 仍须另有明确授权及预算。未来新增候选须单独登记，不能覆盖主版本。
