# The seven-level LocCode

Eq. (8):

```
LocCode(v_p) = [l^p_1, l^p_2, l^p_3, l^p_4, l^p_5, l^p_6, l^p_7]
```

| Level | Meaning | Example |
|---|---|---|
| 1 | bridge identifier | `SusBridge001` |
| 2 | structural system | `Girder-system` |
| 3 | structural segment or span | `N2 girder segment` |
| 4 | carriageway side | `Left carriageway` |
| 5 | component type | `Steel-box-girder` |
| 6 | instance number | `1#` |
| 7 | sub-element or sub-location | `Top Plate` |

## Null handling

Missing levels are filled with `null` so that the format is identical across
documents and inspection batches. **A level that cannot be resolved is not
inferred from semantic similarity alone**; ambiguous assignments are flagged
for exception-based manual verification.

The LocCode provides a unified coordinate reference for entity anchoring,
structural-stream retrieval and homonymous component disambiguation.

## Eq. (12) — weighted hierarchical matching

```
S_loc(m_i, v_p) = Σ_{k∈Ω_ip} w_k · I(l̂_ik = l^p_k) / Σ_{k∈Ω_ip} w_k
```

`Ω_ip` is the set of levels available to **both** sides. The score is
renormalised over those levels, so partially specified mentions and degraded
BPT nodes containing null levels can both be evaluated.

```python
from bpt.loccode import LocCode, weighted_match_score

mention = LocCode.from_sequence(["B1", "SG", "N2", "Left"])
node    = LocCode.parse("B1/SG/N2/Left/Box/1#/Web")

score, shared = weighted_match_score(mention, node)
# score == 1.0, shared == (0, 1, 2, 3)
```

**Important.** When two codes share no level, `Ω_ip` is empty and the function
returns `(0.0, ())`. That is **not** a confident non-match — the pair is not
comparable. `score_candidates` in `ohca/stage1_anchoring.py` drops such nodes
rather than treating them as failures.

### Why renormalisation is safe

A two-level mention `B1/SG` scores 1.0 against *every* node of that bridge and
system, so the uniqueness margin is zero and the mention cannot be promoted to
a precise anchor. The uniqueness-margin requirement of §3.4.2 is exactly the
safeguard that makes the renormalisation safe. See
`tests/test_anchoring_fusion.py::test_underspecified_mention_cannot_be_precise`.

## Level 4 (carriageway side)

Derived from the element's lateral offset from the alignment centreline,
binned against the carriageway definitions carried by the model's
`IfcBridgePart` / `IfcReferent` entities.

* offset > +tolerance → `left`
* offset < −tolerance → `right`
* within ±tolerance, or in the median → `null`, routed to the exception pool

The tolerance is a configuration parameter
(`configs/default.yaml: bpt.side_null_tolerance_m`) and is reported in the
hyperparameter table of §4.1.4.

## Why not IFC 4.3 linear referencing?

IFC 4.3 provides linear referencing along alignments (`IfcAlignment`,
`IfcLinearPlacement`, `IfcReferent`). The two mechanisms encode different
things and are used **together**, not as alternatives:

* Linear referencing expresses position as a chainage plus a cross-sectional
  offset. It is continuous and exact, but it is not the convention used by
  bridge inspection records, which identify components **hierarchically**.
* A LocCode is the canonical form of that hierarchical convention, which lets
  a mention parsed from a report be matched against a BPT node without a unit
  conversion, and lets partially specified mentions be scored.

Each BPT node additionally carries the alignment-derived chainage and lateral
offset of its bounding-box centroid, used (i) as a disambiguation cue for
fuzzy anchors and (ii) as the mechanism for regenerating the BPT from an
as-built model that uses linear placement. For owners whose records are
station-based, level 3 can be populated from `IfcReferent` chainage values
instead of span names.

## Matching semantics

Comparison is case-insensitive and punctuation-insensitive: `1#` matches `1`,
`Left carriageway` matches `leftcarriageway`. Full-width characters are
normalised. See `bpt/loccode.py::_norm_key`.
