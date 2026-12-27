# BridgeDualRAG

**BIM-Grounded Dual-Tree Multimodal Retrieval-Augmented Generation for Resolving Semantic–Physical Identity Mismatch in Bridge O&M**

[![tests](https://img.shields.io/badge/tests-170%20passing-brightgreen)](#testing)
[![python](https://img.shields.io/badge/python-3.10%2B-blue)](#requirements)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

This repository accompanies the paper

> *BIM-Grounded Dual-Tree Multimodal Retrieval-Augmented Generation for Resolving Semantic–Physical Identity Mismatch in Bridge O&M*

---

## What is released, and what is not

This repository is deliberately explicit about the boundary between released
and unreleased material.

| Artefact | Status | Where |
|---|---|---|
| Domain ontology `O_B` (4 top-level classes / 15 structural systems / **378 component categories**) | **released** | [`ontology/O_B.ttl`](ontology/O_B.ttl), [`ontology/O_B.json`](ontology/O_B.json) |
| Rule set implementing the mapping function Ψ of Eq. (5) | **released** | [`bpt/psi_rules.json`](bpt/psi_rules.json) |
| Seven-level LocCode and Eq. (12) weighted hierarchical matching | **released** | [`bpt/loccode.py`](bpt/loccode.py) |
| OHCA Stage 1 anchoring and Stage 2 type-adaptive fusion (Eq. 13) | **released** | [`ohca/`](ohca) |
| Evaluation metrics (Eqs. 25–30) | **released** | [`evaluation/metrics.py`](evaluation/metrics.py) |
| Scoring protocol for heterogeneous retrieval units | **released** | [`evaluation/protocol.py`](evaluation/protocol.py) |
| Statistical testing (bootstrap, McNemar, Holm–Bonferroni, ICC) | **released** | [`evaluation/stats.py`](evaluation/stats.py) |
| Chinese operational prompts (Appendix B) | **released** | [`mmkg/prompts_zh/`](mmkg/prompts_zh) |
| Benchmark `BridgeM-MmD` (6,000 QA pairs) | **not released** | pending owner approval — see [`DATA_AVAILABILITY.md`](DATA_AVAILABILITY.md) |
| Raw inspection reports and defect images (247 documents, 18,362 pages) | **not released** | property of the bridge owners |

The benchmark is under approval with the bridge owners. The code, the
ontology and the rule set are released now so that the method is reproducible
independently of the data.

---

## Quick start

The core modules have **no third-party dependencies**. Everything except IFC
parsing and the LLM/OCR interfaces runs on the Python standard library.

```bash
git clone https://github.com/llxxtt2232/BridgeDualRAG.git && cd BridgeDualRAG

# 1. verify the ontology counts and regenerate the artefacts
python -m ontology.build_ontology

# 2. run the test suite (no pytest required)
python run_tests.py
```

Expected output:

```
ontology check passed:
  top_level_classes: 4
  structural_systems: 15
  component_categories: 378
    SG: 34  DS: 18  DP: 14  AR: 26  SC: 22  MC: 20  SU: 18
    ST: 24  PA: 36  FD: 30  BR: 32  PV: 22  EJ: 24  RL: 26  DR: 32

passed=170  failed=0  skipped=0
```

---

## Architecture

```
                 ┌───────────────────────────────────────────┐
   documents ──► │  DST  T_sem   document→chapter→section    │
                 │              → MSL (Multimodal Semantic   │
                 │              Leaf) + atomic evidence      │
                 └───────────────┬───────────────────────────┘
                                 │ extracted_from
   IFC 4.3 ────► ┌───────────────▼───────────────────────────┐
                 │  BPT  T_phy   bridge→system→segment→side   │
                 │              →type→instance→sub-element    │
                 │              seven-level LocCode           │
                 └───────────────┬───────────────────────────┘
                                 │ anchored_to
                 ┌───────────────▼───────────────────────────┐
                 │  MMKG  G_MM   OHCA Stage 0–3              │
                 │              type-adaptive fusion          │
                 └───────────────┬───────────────────────────┘
                                 │ evidenced_by
                 ┌───────────────▼───────────────────────────┐
                 │  Evidence layer  E_evi   atomic units      │
                 └───────────────────────────────────────────┘
```

| Package | Paper section | Contents |
|---|---|---|
| [`ontology/`](ontology) | §3.2.2(2) | `O_B` source of truth, TTL/JSON builders, count assertions |
| [`bpt/`](bpt) | §3.2.2 | LocCode, Ψ rule engine, IFC extraction interface, BPT topology |
| [`dst/`](dst) | §3.2.1 | Layout parsing interface, DST, MSL decomposition |
| [`mmkg/`](mmkg) | §3.3 | Three-task decoupled extraction, local subgraphs, evidence layer, Chinese prompts |
| [`ohca/`](ohca) | §3.4 | Stage 0 intra-MSL, Stage 1 anchoring (Eq. 12), Stage 2 fusion (Eq. 13), Stage 3 verification |
| [`retrieval/`](retrieval) | §3.5 | Intent decoupling (Eq. 16), dual-stream probing (Eqs. 17–19), constrained multi-hop (Eq. 20), re-ranking (Eqs. 21–23), traceable generation (Eq. 24) |
| [`evaluation/`](evaluation) | §4.1.3, §4.1.5 | Metrics (Eqs. 25–30), heterogeneous-unit protocol, statistical testing |
| [`configs/`](configs) | §4.1.4 | Hyperparameters, per-bridge settings |
| [`scripts/`](scripts) | — | End-to-end entry points |
| [`data/schema/`](data/schema) | §4.1.1 | Benchmark JSON schema (the data itself is not released) |

---

## Two core artefacts in detail

### 1. The mapping function Ψ (Eq. 5)

Ψ is **rule-based, not learned**. It is an ordered decision list over four
attribute groups read from the IFC instance:

| Group | Attributes | Source |
|---|---|---|
| A1 type | entity name, `PredefinedType`, `ObjectType` | IfcOpenShell entity attributes |
| A2 containment | spatial containment path | `IfcRelContainedInSpatialStructure`, `IfcRelAggregates` |
| A3 geometry | bounding box, elevation relative to deck, lateral offset from alignment, principal axis | `ifcopenshell.geom` |
| A4 property sets | `Pset_*Common` and custom O&M sets | `IfcRelDefinesByProperties` |

**Worked example — an `IfcBeam` classified as a main girder:**

```python
from bpt.psi_mapping import IfcElement, PsiMapper

mapper = PsiMapper()

el = IfcElement(
    global_id="2O2Fr$t4X7Zf8NOew3FLOH",
    ifc_type="IfcBeam",
    predefined_type="GIRDER",              # A1
    system_group="superstructure",          # A2
    system="SG",
    axis="parallel",                        # A3
    elevation="deck_zone",
    lateral_offset_m=6.0,
    properties={"Pset_BeamCommon.SectionForm": "steel_box_single_cell"},  # A4
)

print(mapper.map(el).to_dict())
# {'global_id': '2O2Fr$t4X7Zf8NOew3FLOH',
#  'category': 'SG:steel_box_girder_single_cell',
#  'rule_id': 'R0001', 'review_required': False, 'side': 'left', ...}
```

* **IFC attributes read**: `PredefinedType`, the containing `IfcBridgePart`,
  the principal axis direction, `Pset_BeamCommon.SectionForm`.
* **Ontology class consulted**: `StructuralComponent` and its subclass
  `SG:*` (main girder system).
* **Ontology relation consulted**: `part_of`, which determines the target BPT
  level-2 system node.
* **Where the rule lives**: [`bpt/psi_rules.json`](bpt/psi_rules.json)
  rules `R0001`–`R0006` (main girder, by section form), `R0007` (cross beam),
  `R0008` (cap beam), evaluated by `PsiMapper.map`.

The same `IfcBeam` becomes a **cross beam** when its principal axis is
transverse (`R0007`), and a **cap beam** when it sits in a substructure part
below the deck (`R0008`). An `IfcBeam` whose section form cannot be resolved,
or whose `PredefinedType` is `USERDEFINED`, is **routed to the exception
pool** — the category is never guessed from semantic similarity.

### 2. The statistical testing protocol (§4.1.5)

```python
from evaluation.stats import paired_proportion, holm_bonferroni, icc_ci

# Illustrative non-significant paired-proportion comparison
r = paired_proportion(b=60, c=42, n=1200)
# {'delta': 0.015, 'lo': -0.001, 'hi': 0.031, 'p': 0.0918, ...}  -> not significant

# ICC(2,1) = 0.87 and ICC(2,3) = 0.953 on 1,188 cross-reviewed items, 3 raters
lo, hi = icc_ci(0.87, n=1188, k=3)     # (0.858, 0.881)
```

Comparisons are **paired** because all methods answer the same questions:
McNemar's exact test for binary per-question outcomes, paired bootstrap for
continuous scores, stratified bootstrap for ORR/OAM (resampled within task
categories and re-aggregated with the Table 3 weights), and Holm–Bonferroni
correction across the comparisons in each table.

---

## Testing

```bash
python run_tests.py              # all modules
python run_tests.py -q           # quiet
python run_tests.py psi stats    # only matching modules
pytest                           # if pytest is installed
```

The suite covers: ontology counts and uniqueness (4/15/378, per-system
counts, no duplicate identifiers); the Ψ rule set (every rule target exists in
the ontology, the full `IfcBeam` worked example, exception-pool routing,
level-4 side derivation); LocCode and Eq. (12) renormalisation; OHCA
anchoring states and the hard constraints that gate Eq. (13); the metrics
against the values reported in the paper (ORR 78.8, OAM 76.7, Evi-F1 80.9,
BGJS 4.33); and the statistical protocol (McNemar, bootstrap, Holm, ICC).

A minimal pytest shim in [`tests/_pytest_shim.py`](tests/_pytest_shim.py)
lets the suite run with no dependencies installed; when real pytest is
present it is used unchanged.

---

## Requirements

Core modules: **Python 3.10+, standard library only**.

Optional, for the full pipeline:

```bash
pip install -r requirements.txt
```

| Package | Needed for |
|---|---|
| `ifcopenshell` | IFC 4.3 parsing and geometry (`bpt/ifc_extract.py`) |
| `pyyaml` | config loading |
| `numpy` | embedding and similarity computation |
| `neo4j` | graph store backend |
| `openai` / `dashscope` | LLM and embedding API clients |

---

## Documentation

* [`docs/architecture.md`](docs/architecture.md) — module-by-module map to the paper
* [`docs/ontology.md`](docs/ontology.md) — `O_B` structure and how to extend it
* [`docs/loccode.md`](docs/loccode.md) — the seven levels and Eq. (12)
* [`docs/reproduction.md`](docs/reproduction.md) — what a replication needs beyond this repo
* [`DATA_AVAILABILITY.md`](DATA_AVAILABILITY.md) — what is released, what is not, and why
* [`CONTRIBUTING.md`](CONTRIBUTING.md) — how to add rules, categories and metrics

---

## Citation

See [`CITATION.cff`](CITATION.cff).

## License

MIT — see [`LICENSE`](LICENSE). The ontology `O_B` and the rule set
`psi_rules.json` are released under the same licence.

## Access requests

Controlled access to the raw infrastructure data requires bridge-owner approval
and a formal data-use agreement. See [`DATA_AVAILABILITY.md`](DATA_AVAILABILITY.md).


---

## A note on maintenance

**English.** This repository is maintained by PhD students around a full
research and teaching workload. Updates and uploads are done in spare time,
so response latency is expected — please be patient. If you encounter a bug,
a missing file, or an unclear step, open an issue on GitHub and we will look
into it as soon as we can. Pull requests are also welcome.

**中文.** 本项目由在读博士生利用学业之余的时间维护与同步，更新频率与响应速度可能较慢，敬请谅解。如在使用过程中遇到代码缺陷、文件缺失或步骤不清等问题，欢迎在 GitHub 上提 Issue，我们会尽快回复处理；也非常欢迎提交 Pull Request 共同完善。
