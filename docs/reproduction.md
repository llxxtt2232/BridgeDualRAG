# Reproduction guide

This repository makes the **method** reproducible. The **reported numbers**
additionally depend on the corpus, the benchmark and the IFC models, which are
not released (see [`../DATA_AVAILABILITY.md`](../DATA_AVAILABILITY.md)).

## What this repository alone gives you

* The ontology `O_B` with its full class structure (4 / 15 / 378).
* The rule set implementing Ψ (Eq. 5), including the worked example
  Reviewer 2 asked for.
* The seven-level LocCode and Eq. (12) matching, with the renormalisation
  semantics.
* OHCA Stages 0–3, including the hard constraints that gate Eq. (13).
* The evaluation metrics and the heterogeneous-unit scoring protocol.
* The statistical testing protocol: McNemar, paired and stratified bootstrap,
  Holm–Bonferroni, ICC(2,k).
* The Chinese operational prompts.

## What a replication additionally needs

1. **A corpus** of bridge O&M documents with layout, tables and figures.
2. **An IFC 4.3 model** whose element numbering matches the inspection
   records. If the two conventions differ, an alignment table is required and
   its cost must be reported.
3. **A question set** annotated with the four ground-truth elements of
   §4.1.1.1 (gold answer, atomic provenance list, target component LocCodes,
   reasoning steps), **plus** the independent document-level
   physical-correctness labels used by PP@5.
4. **The eight baselines**, configured as reported in the baseline
   configuration table of §4.1.2.

The record schema in `data/schema/benchmark.schema.json` specifies the exact
field layout a substitute benchmark must satisfy, so that the released
evaluation code applies to it unchanged.

## Sequence

```bash
# 0. verify the released artefacts
python -m ontology.build_ontology --check
python scripts/verify_ontology.py
python run_tests.py

# 1. parse documents once — every method must read the SAME parsed output
#    (this is what makes the comparison isolate architecture)
#    -> data/parsed/<bridge>/*.json

# 2. build the BPT from the IFC model
python scripts/build_knowledge_base.py \
    --bridge configs/bridges.example.yaml \
    --ifc data/bridge/B1/B1.ifc \
    --parsed data/parsed/B1 \
    --out runs/kb/B1

# 3. run the three-task decoupled extraction (needs an LLM client)
#    see mmkg/extraction.py::extract_msl

# 4. run OHCA Stages 0-3
#    see ohca/pipeline.py::run_ohca

# 5. answer the benchmark and write per-question records (JSONL)

# 6. score and test
python -m evaluation.run_eval runs/ours.jsonl \
    --baseline runs/best_baseline.jsonl \
    --out runs/table.json

python scripts/make_supplementary_tables.py runs/ours.jsonl \
    runs/best_baseline.jsonl --out supplementary/
```

## Fairness conditions that must hold

The paper's protocol holds several things constant across methods. A
replication must do the same, or the comparison no longer isolates
architecture:

| Held constant | Why |
|---|---|
| Layout-parsing output | Otherwise parsing quality, not architecture, is measured |
| Generation backbone and decoding parameters | Otherwise generator scale is confounded |
| Embedding model and reranker | Otherwise retrieval components are confounded |
| Tuning budget and validation set | Otherwise the margins combine architecture with asymmetric tuning effort |
| Evaluation protocol and metric definitions | Otherwise the numbers are not comparable |

## Known asymmetries to report

Two asymmetries are inherent to the method and must be stated rather than
hidden:

1. **The baselines have no BIM data.** Part of the gain therefore comes from
   additional information rather than from architecture. This is what Table 8
   (extended to PP@5 / OAM / Evi-F1) and the "Hybrid + LLM LocCode filter"
   baseline are designed to isolate. Decompose the P-F gain as
   `(identity-information gain) + (BIM physical-tree gain)` and report both
   parts.
2. **Manual exception verification is applied only to the proposed method.**
   Report the exception-pool size, the verification effort, and the
   performance when the verified mentions are left unverified.

## Reporting checklist

* [ ] Per-question outputs retained (needed for the paired tests).
* [ ] Validation/test split stated, with confirmation that no test question
      was used for tuning.
* [ ] Baseline configuration table reported.
* [ ] Run-to-run variance across seeds reported.
* [ ] Bootstrap 95% CI and paired tests on every main comparison.
* [ ] Holm–Bonferroni correction applied within each table.
* [ ] Differences that do not survive correction described as not significant.
* [ ] ICC form stated explicitly (ICC(2,1) and ICC(2,k) are not
      interchangeable).
* [ ] Physical correctness in PP@5 scored against a document-level human
      label, **not** against an automatic LocCode match produced by the
      system under evaluation.
