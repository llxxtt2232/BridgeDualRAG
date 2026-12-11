# The ontology `O_B`

`O_B` is the bridge operation and maintenance domain ontology. It is used in
three concrete places, not as a decorative label:

1. as a **type vocabulary** that bounds the entity reconnaissance prompt
   (§3.3.2), so that extraction cannot invent categories outside `O_B`;
2. as a **class hierarchy and relation schema** consulted by the rule-based
   mapping Ψ (Eq. 5) and by the type-adaptive fusion (Eq. 13), where the
   coefficients α–δ are assigned per ontology type;
3. as the **graph schema `S`** that constrains the predicate transitions
   allowed during multi-hop expansion (Eq. 20).

The domain knowledge itself is encoded as explicit rules and prompt
constraints rather than learned from data. "Ontology-driven" therefore
denotes these three uses — **not** that the mapping is learned.

## Structure

```
O_B
├── StructuralComponent        (15 systems → 378 component categories)
├── Defect                     (20 defect types)
├── InspectionMetric           (18 metric types, each with a unit)
└── AuxiliaryEntity            (8 auxiliary types)
```

The 15 structural systems, grouped:

| Group | Systems |
|---|---|
| 上部结构 superstructure | SG 主梁, DS 桥面板, DP 横隔板, AR 拱肋, SC 斜拉索, MC 主缆, SU 吊杆, ST 加劲梁 |
| 下部结构 substructure | PA 墩台, FD 基础 |
| 支座系统 bearing | BR 支座 |
| 桥面系 deck | PV 桥面铺装, EJ 伸缩缝 |
| 附属设施 auxiliary | RL 栏杆护栏, DR 排水 |

## Files

| File | Purpose |
|---|---|
| `ontology/source.py` | **Source of truth.** Edit this. |
| `ontology/build_ontology.py` | Emits the artefacts and asserts the counts. |
| `ontology/O_B.ttl` | OWL 2 DL, Turtle serialisation. Supplementary material. |
| `ontology/O_B.json` | Same content as JSON, consumed at runtime. |

## The 378 categories

The 378 component categories are the **level-5** values of the LocCode. The
count is asserted per system, so an accidental edit to one system cannot be
masked by a compensating change elsewhere:

| System | Categories |
|---|---|
| SG 主梁系统 | 34 |
| DS 桥面板系统 | 18 |
| DP 横隔板系统 | 14 |
| AR 拱肋系统 | 26 |
| SC 斜拉索系统 | 22 |
| MC 主缆系统 | 20 |
| SU 吊杆系统 | 18 |
| ST 加劲梁系统 | 24 |
| PA 墩台系统 | 36 |
| FD 基础系统 | 30 |
| BR 支座系统 | 32 |
| PV 桥面铺装系统 | 22 |
| EJ 伸缩缝系统 | 24 |
| RL 栏杆护栏系统 | 26 |
| DR 排水系统 | 32 |
| **合计** | **378** |

Sub-element vocabulary (level 7) is kept **separate** in
`source.SUBELEMENTS`, because it is a position vocabulary rather than a
component taxonomy.

## Relations

| Category | Predicates |
|---|---|
| structural | `part_of`, `adjacent_to`, `supported_by`, `located_at` |
| state | `has_defect`, `has_metric`, `has_value`, `has_evaluation` |
| temporal | `observed_at`, `evolved_from` |
| specification & maintenance | `specified_by`, `repaired_by`, `recommend_measure` |
| causal | `cause`, `aggravate` |
| lifecycle | `replaced_at` |
| cross-layer | `extracted_from`, `anchored_to`, `evidenced_by` |

`cause` and `aggravate` are both in the causal category. An earlier version of
Appendix B.1 placed `cause` under Maintenance and omitted `aggravate`; the
revision aligns the prompt with §3.3.2.

`replaced_at` was added in revision for Reviewer 3, Methods 8: bearings,
joints, cables and hangers are replaced during service, and the BPT node
represents a *position-and-function* identity rather than a physical serial
number.

## Regenerating

```bash
python -m ontology.build_ontology --check   # assert only
python -m ontology.build_ontology           # write O_B.ttl + O_B.json
```

CI fails if the committed artefacts differ from what the source produces.

## Validating the Turtle

```bash
pip install rdflib
python -c "import rdflib; g=rdflib.Graph(); g.parse('ontology/O_B.ttl', format='turtle'); print(len(g))"
```

The Turtle is written without a dependency on `rdflib` so that the
supplementary material can be regenerated in a bare Python environment.
