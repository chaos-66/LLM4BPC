# Fig. 3：对齐论文 PDF (58) 的完整提示词组 111

2026-11-30；PW8 / GDPR33-FIG3-V1；GDPR 开发集单参数敏感性分析。

PDF (58) 第 5 页 Table II 的 LLM-SE 行为新完整组 111：P=0.4400、R=0.6377、
F1=0.5207。第 6 页 Fig. 3 和第 5 页 Threshold Sensitivity 段仍使用原 GDPR prompt：
默认点 P=0.4312、R=0.6812、F1=0.5281。两者来自不同抽取结果，应一起换图和换段落。

## 使用

- 上传本目录 `fig3.pdf`，原图的 includegraphics 行改为 `\includegraphics[width=\columnwidth]{fig3.pdf}`。
- 图注和 `fig:threshold_sensitivity` 标签保留；替换文字见 `replacement.tex`。
- `fig3.png` 为 600 dpi 预览/备用图；`fig3.csv` 保留未舍入指标。
- 没有修改 Downloads 原稿、在线项目或旧图；旧结果继续作为历史证据保留。

## 新曲线

γ 扫描固定 θ=0.45；θ 扫描固定 γ=0.55；两轴共享默认点，共九组配置。

| 扫描 | 阈值 | Sun F1 | LLM-SE 111 F1 |
|---|---:|---:|---:|
| γ | 0.35 | 0.3796 | 0.4444 |
| γ | 0.45 | 0.4586 | 0.4720 |
| γ | 0.55 | 0.4353 | 0.5207 |
| γ | 0.65 | 0.4368 | 0.5000 |
| γ | 0.75 | 0.3977 | 0.4398 |
| θ | 0.25 | 0.4353 | 0.5122 |
| θ | 0.35 | 0.4353 | 0.5091 |
| θ | 0.45 | 0.4353 | 0.5207 |
| θ | 0.55 | 0.4353 | 0.5207 |
| θ | 0.65 | 0.4353 | 0.5207 |

九组配置下 LLM-SE 都高于 Sun；γ 扫描在 0.55 达到峰值。θ=0.45、0.55、0.65
并列最高，不能写成 θ=0.45 唯一最优。只描述本开发集，不推断全局最优或独立测试效果。

## 来源与验证

- 固定的 `gdpr33_v6_prompt_ablation_v1_manifest.json` 与完整组 111 原生预测；不按最高抽取分数改选 011。
- 固定的 33 条要求、115 个流程和 201 评分单元：69 正、132 负。
- 沿用公式修正版 Sun 检查器、MPNet 权重/revision、spaCy、原评分器和 unknown 协议。
- 默认点整体及三类型完整评价对象与 `gdpr33_part3_ablation_replay_v1_manifest.json` 精确相同。
- 所有 18 个方法评价经独立 TP/FP/FN/TN/unknown 计数；unknown 正例仍计 FN，负例不计 TN。
- Sun 九点与已冻结的公式修正版 Fig. 3 数值一致；未改变方法、默认阈值或模型。
- `predictions.json` 保存全部九组配置、两方法、各 115 个流程的三类型状态，不包含法规原文或模型权重。
- `manifest.json` 绑定输入和源码 SHA-256、运行环境、时间、预测、完整指标。
- 原下游 runner 仅新增显式图形分支，默认批量回放入口不变；旧 manifest 保留其原 runner 哈希，当前源码另行绑定。
- 零真实 API、零重抽取；没有更改 Gold、旧图、旧报告或冻结 manifest。

复现命令（输出目录存在时拒绝覆盖）：

```powershell
.tmp/mpnet_venv/Scripts/python.exe -B -X utf8 formal_experiment/scripts/build_gdpr33_fig3_v1.py
python -B -X utf8 formal_experiment/scripts/build_gdpr33_fig3_v1.py --render-only
```

## 同稿另一个版本混用点

Table I 的六字段 Overall F1=0.8602 对应原 GDPR prompt，而 Table III 的完整消融组
111=0.8467 对应新批。若主文统一使用最新完整提示词结果，这两处也应统一来源或明确
区分运行批次。本任务只更新 Fig. 3 及其替换文字，没有改动其他表格。
