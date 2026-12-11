# Data availability

This document states exactly what is released, what is not, and why. It
corresponds to the Data Availability Statement of the manuscript.

## Released in this repository

| Artefact | File | Format |
|---|---|---|
| Bridge O&M domain ontology `O_B` | `ontology/O_B.ttl`, `ontology/O_B.json` | OWL 2 DL (Turtle) and JSON |
| Mapping rule set implementing Ψ (Eq. 5) | `bpt/psi_rules.json` | JSON |
| Seven-level LocCode and Eq. (12) | `bpt/loccode.py` | Python |
| OHCA Stages 0–3 | `ohca/` | Python |
| Evaluation metrics (Eqs. 25–30) | `evaluation/metrics.py` | Python |
| Heterogeneous-unit scoring protocol | `evaluation/protocol.py` | Python |
| Statistical testing protocol (§4.1.5) | `evaluation/stats.py` | Python |
| Chinese operational prompts (Appendix B) | `mmkg/prompts_zh/` | Plain text |
| Benchmark record schema | `data/schema/benchmark.schema.json` | JSON Schema |

## Not released

| Artefact | Reason | Availability |
|---|---|---|
| `BridgeM-MmD` benchmark (6,000 QA pairs with gold answers, atomic provenance lists, target LocCodes and reasoning steps) | **Under approval with the bridge owners.** | Will be released as an anonymised subset once approval is granted. |
| Raw corpus: 247 documents, 18,362 pages, ~5.8 M Chinese characters | Property of the six bridge owners; cannot be redistributed. | Available from the corresponding author on reasonable request, subject to the owners' consent. |
| Defect images | Same as above. No image that identifies a bridge will be reproduced. | Same as above. |
| IFC 4.3 models of the six bridges | Property of the bridge owners. | Same as above. |
| Trained embeddings / indexes | Derived from the raw corpus. | Regenerable from the released code once the corpus is available. |

## What a replication needs beyond this repository

The released code is sufficient to reproduce the **method**: the ontology, the
mapping rules, the LocCode matching, the alignment and fusion logic, the
metrics and the statistical tests. It is **not** sufficient to reproduce the
reported numbers, because those depend on the corpus, the benchmark and the
IFC models.

To reproduce the reported results, a replicator needs:

1. A bridge O&M corpus with layout, tables and figures, plus the
   corresponding IFC 4.3 model whose element numbering matches the inspection
   records.
2. A question set annotated with the four ground-truth elements described in
   §4.1.1.1 of the manuscript (gold answer, atomic provenance list, target
   component LocCodes, reasoning steps), plus the independent document-level
   physical-correctness labels used by PP@5.
3. The six baselines, each configured as reported in the baseline
   configuration table of §4.1.2.

The record schema in `data/schema/benchmark.schema.json` specifies the exact
field layout a substitute benchmark must satisfy, so that the released
evaluation code can be applied to it unchanged.

## Anonymisation commitments for the released subset

When the benchmark subset is released it will satisfy the following:

* bridge, owner and location identifiers removed;
* evidence text redacted or paraphrased under the owners' permission;
* no defect image that identifies a bridge;
* target LocCodes retained, because they carry no identifying information
  once the bridge identifier is replaced by a pseudonym;
* a data use agreement that forbids re-identification attempts.

## Ethics

The six bridge owners granted written permission for the use of the inspection
records, assessment files and defect images in this research, and for the
publication of anonymised derivatives. The permission letters are held by the
corresponding author and are available to the editor on request.

## Contact

Requests for the corpus or the benchmark should be addressed to the
corresponding author: Dalei Wang (wangdalei@tongji.edu.cn), College of Civil
Engineering, Tongji University.
