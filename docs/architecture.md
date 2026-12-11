# Architecture

Module-by-module map from the paper to the code.

## Offline knowledge construction (Phase I, §3.1.2)

| Step | Paper | Code | Needs |
|---|---|---|---|
| Layout parsing | §3.2.1, Eq. (2) | `dst/layout_parse.py` | OCR model |
| DST construction | §3.2.1, Eq. (3) | `dst/tree.py` | — |
| MSL decomposition | §3.2.1, Eq. (4) | `dst/msl.py` | — |
| Atomic evidence units | §3.3.1 | `dst/msl.py` | — |
| IFC entity extraction | §3.2.2(1) | `bpt/ifc_extract.py` | `ifcopenshell` |
| Ontology-driven mapping Ψ | §3.2.2(2), Eq. (5) | `bpt/psi_mapping.py` + `bpt/psi_rules.json` | — |
| Topology reorganising, LocCode | §3.2.2(3), Eqs. (6)–(8) | `bpt/topology.py`, `bpt/loccode.py` | — |
| Three-task decoupled extraction | §3.3.2 | `mmkg/extraction.py` | LLM client |
| Multi-perspective aggregation | §3.3.3, Eq. (10) | `mmkg/subgraph.py` | — |
| Evidence layer | §3.1.1, §3.4.4 | `mmkg/evidence.py` | — |
| OHCA Stage 0 | §3.4.1, Eq. (11) | `ohca/stage0_intra_msl.py` | — |
| OHCA Stage 1 | §3.4.2, Eq. (12) | `ohca/stage1_anchoring.py` | — |
| OHCA Stage 2 | §3.4.3, Eq. (13) | `ohca/stage2_fusion.py` | — |
| OHCA Stage 3 | §3.4.4 | `ohca/stage3_verify.py` | — |
| Full pipeline | §3.4 | `ohca/pipeline.py` | — |

## Online query response (Phase II, §3.1.2)

| Step | Paper | Code |
|---|---|---|
| Query intent decoupling | §3.5.1, Eq. (16) | `retrieval/intent.py` |
| Dual-stream anchor probing | §3.5.2, Eqs. (17)–(19) | `retrieval/dual_stream.py` |
| Constrained multi-hop reasoning | §3.5.3, Eq. (20) | `retrieval/multihop.py` |
| Topology-aware re-ranking | §3.5.3, Eqs. (21)–(23) | `retrieval/multihop.py` |
| Traceable generation | §3.5.4, Eq. (24) | `retrieval/generate.py` |

## Evaluation

| Step | Paper | Code |
|---|---|---|
| Retrieval metrics | §4.1.3(1), Eqs. (25)–(26) | `evaluation/metrics.py` |
| Generation metrics | §4.1.3(2), Eqs. (27)–(29) | `evaluation/metrics.py` |
| BGJS | §4.1.3(3), Eq. (30) | `evaluation/metrics.py`, `evaluation/bgjs.py` |
| Heterogeneous-unit protocol | §4.1.3(4) | `evaluation/protocol.py` |
| Statistical testing | §4.1.5 | `evaluation/stats.py` |
| Entry point | — | `evaluation/run_eval.py` |

## Where the equations live

| Eq. | Code |
|---|---|
| (1) `K = {T_sem, T_phy, G_MM, E_evi}` | `ohca/pipeline.py` |
| (2) `Phi(D_i)` | `dst/layout_parse.py` |
| (3) `T_sem = (V_D, E_D)` | `dst/tree.py` |
| (4) `MSL_i` | `dst/msl.py` |
| (5) `c_p = Psi(e_IFC, O_B)` | `bpt/psi_mapping.py` |
| (6) `T_phy = (V_P, E_P)` | `bpt/topology.py` |
| (7) seven-level hierarchy | `bpt/topology.py::LEVEL_HIERARCHY` |
| (8) `LocCode(v_p)` | `bpt/loccode.py::LocCode` |
| (9) `MSL_i^aug` | `dst/msl.py::MSL.augmented_context` |
| (10) `G_loc^i` | `mmkg/subgraph.py::LocalSubgraph` |
| (11) normalised mention | `ohca/stage0_intra_msl.py::normalise` |
| (12) `S_loc` | `bpt/loccode.py::weighted_match_score` |
| (13) `S_fuse` | `ohca/stage2_fusion.py::fusion_score` |
| (14) `G_MM = (V_C, E_R)` | `ohca/pipeline.py` |
| (15) cross-layer mappings | `ohca/stage3_verify.py` |
| (16) `F_decouple` | `retrieval/intent.py::decouple` |
| (17) `A_sem` | `retrieval/dual_stream.py::semantic_stream` |
| (18) `A_phy` | `retrieval/dual_stream.py::physical_stream` |
| (19) `A_init` | `retrieval/dual_stream.py::AnchorSets.a_init` |
| (20) `P_Q` | `retrieval/multihop.py::enumerate_paths` |
| (21) `S_path` | `retrieval/multihop.py::rerank_paths` |
| (22) `E_Q` | `retrieval/multihop.py::gather_evidence` |
| (23) `Retrieval(Q)` | `retrieval/multihop.py` |
| (24) `A = (R, C, L)` | `retrieval/generate.py::GeneratedAnswer` |
| (25) ORR | `evaluation/metrics.py::overall_retrieval_recall` |
| (26) MRR | `evaluation/metrics.py::mrr` |
| (27) EM | `evaluation/metrics.py::exact_match` |
| (28) Kw-F1 | `evaluation/metrics.py::keyword_f1` |
| (29) Evi-F1 | `evaluation/metrics.py::evidence_f1` |
| (30) BGJS | `evaluation/metrics.py::bgjs` |
