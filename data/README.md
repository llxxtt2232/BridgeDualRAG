# Data directory

This directory holds **schemas only**. The benchmark and the raw corpus are
not released; see [`../DATA_AVAILABILITY.md`](../DATA_AVAILABILITY.md).

| Path | Contents |
|---|---|
| `schema/benchmark.schema.json` | Field layout a substitute benchmark must satisfy |

## Layout expected by the code

If you have access to the corpus, place it as:

```
data/
├── schema/benchmark.schema.json
├── benchmark/
│   ├── validation.jsonl
│   └── test.jsonl
├── bridge/
│   └── B1/
│       ├── B1.ifc
│       └── docs/*.pdf
└── parsed/                  # shared layout-parsing output
    └── B1/*.json
```

`data/parsed/` is the **shared parsing output**: every method under comparison
must read the same parsed documents, because the paper's protocol holds the
parsing output constant so that the comparison isolates architecture rather
than parsing quality.

All of these paths are git-ignored.
