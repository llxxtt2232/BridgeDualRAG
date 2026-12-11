# 中文原始提示词（附录 B）

附录 B 的提示词在论文中以英文译文印刷，**实际执行的提示词为中文**；本体类名、
谓词名与 LocCode 字段名作为标识符保留英文。本目录提供实际执行的中文版本。

| 文件 | 论文位置 | 用途 |
|---|---|---|
| `01_entity_reconnaissance.txt` | 附录 B.1(1) | 实体侦察（离线阶段） |
| `02_spatial_localization.txt` | 附录 B.1(2) | 空间定位（离线阶段） |
| `03_relation_extraction.txt` | 附录 B.1(3) | 关系抽取（离线阶段） |
| `04_query_intent_decoupling.txt` | 附录 B.2 | 查询意图解耦（在线阶段） |
| `05_traceable_generation.txt` | 附录 B.3 | 可追溯多模态生成（在线阶段） |
| `06_llm_judge.txt` | 附录 C.2 | LLM-as-Judge（J_comp / J_relv / J_faith） |

## 占位符

| 占位符 | 含义 |
|---|---|
| `{augmented_MSL_content}` | 语义增强后的 MSL 内容（式 9） |
| `{DST_chapter_path}` | MSL 在 DST 中的祖先路径 |
| `{DST_sibling_titles}` | 同级章节标题 |
| `{extracted_entities}` | 实体侦察的输出 |
| `{query}` | 用户原始查询 |
| `{P_top-M}` | top-M 核心推理路径（式 23） |
| `{E_top-N_with_metadata_and_LocCodes}` | top-N 原子证据及其元数据与 LocCode |
| `{evidence_list}` | 检索到的证据列表 |
| `{generated_answer}` | 待评答案 |

## 关于规范引用

附录 B.3 原文依 JTG 5120-2021 评定状况，而本体引用 JTG/T H21-2011。两部规范
分工不同：**JTG/T H21-2011《公路桥梁技术状况评定标准》管技术状况等级评定**，
**JTG 5120-2021《公路桥涵养护规范》管养护检查与维修**。本目录的提示词已统一为
JTG/T H21-2011，与本体一致。
