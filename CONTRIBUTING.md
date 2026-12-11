# Contributing

## Adding a component category to `O_B`

Component categories are the level-5 values of the LocCode. The count is
asserted, so a change must keep the totals consistent.

1. Edit `ontology/source.py` → `COMPONENT_CATEGORIES[<system code>]`. Each
   entry is `"中文名|english_name"`.
2. Update `EXPECTED_PER_SYSTEM[<system code>]` and
   `EXPECTED_COUNTS["component_categories"]`.
3. Regenerate and verify:
   ```bash
   python -m ontology.build_ontology --check
   python -m ontology.build_ontology
   ```
4. Commit the regenerated `O_B.ttl` and `O_B.json` together with the source
   change. CI fails if the committed artefacts differ from what the source
   produces.

## Adding a mapping rule to Ψ

1. Append a rule to `bpt/psi_rules.json`. Rules form an **ordered decision
   list** — the first rule whose conditions all hold wins — so place specific
   rules before general ones.
2. Every `then.category` must exist in the ontology. The test
   `test_rule_targets_exist_in_ontology` enforces this.
3. A rule that cannot determine the category must set
   `"category": null, "review_required": true` and a `reason`. **Never guess a
   category from semantic similarity.**
4. Document the rule in its `note` field: which IFC attributes are read, which
   ontology class and relation are consulted.
5. Add a test.

## Adding a metric

Metrics live in `evaluation/metrics.py` and must be pure functions over
per-question records, so that the same code scores BridgeDualRAG and every
baseline. If a metric needs the retrieved units mapped to atomic evidence, put
that logic in `evaluation/protocol.py` so the mapping rule stays in one place.

## Adding a statistical test

Tests live in `evaluation/stats.py` and must be dependency-free. Comparisons
between methods are **paired** because all methods answer the same questions.
Report Holm–Bonferroni adjusted p-values across the comparisons in a table,
and describe differences that do not survive correction as not significant
rather than as improvements.

## Style

```bash
pip install ruff
ruff check .
```

Line length 100. Type hints on public functions. Docstrings should state which
equation or section of the paper the code implements.

## Reporting a problem

Open an issue with the minimal reproduction. If the problem concerns a
discrepancy with the paper, quote the equation or table number.
