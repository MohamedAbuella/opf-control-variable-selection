# OPF Control-Variable Selection (Sensitivity + PSO)

[![Live Dashboard Preview](https://img.shields.io/badge/📊_Explore_Interactive_Dashboard-Click_Here-blue?style=for-the-badge)](https://MohamedAbuella.github.io/opf-control-variable-selection/)

Particle swarm optimization (PSO) gets harder as the number of control variables grows. The paper ranks the controls by how strongly they move the violated bus voltages (sensitivity analysis), then lets PSO search only the top-ranked ones. This repository re-implements that workflow on the IEEE 30-bus system and presents the results in a self-contained dashboard.

## What is in this repository

| File | Purpose |
|---|---|
| `index.html` | The dashboard (results embedded, opens in any browser) |
| `opf_study.py` | Full study: network, sensitivity ranking, PSO, comparison runs, dashboard build |
| `dashboard_template.html` | Dashboard template that `opf_study.py` fills with results |
| `results.json` | Raw results from the last run |

## Quick start

View the dashboard: open `index.html` (needs internet once to load Chart.js), or visit the [live dashboard](https://mohamedabuella.github.io/opf-control-variable-selection/).

Re-run the study:

```bash
git clone https://github.com/MohamedAbuella/opf-control-variable-selection.git
cd opf-control-variable-selection
pip install pandapower numpy
python opf_study.py
```

This writes `results.json` and `dashboard.html`. Rename `dashboard.html` to `index.html` to publish it. A full run takes roughly 10 minutes. Random seeds are fixed, so results are reproducible.

## Methodology

- **Network:** IEEE 30-bus (MATPOWER case30 via pandapower), using the paper's generator costs, limits and line MVA ratings (Tables VI-VIII).
- **Control variables (24):** 5 generator real powers (always searched), 6 generator voltages, 4 transformer taps (6-9, 6-10, 4-12, 28-27) and 9 shunt VAR banks (0-5 MVAr).
- **Sensitivity analysis:** a finite-difference version of S_u = -g_x^-1 g_u. Each control is perturbed by 2% of its range, an AC power flow gives the change in load-bus voltage, and effects are scaled to the full range so voltages, taps and shunts are comparable.
- **PSO:** 12 particles, 40 iterations, inertia 0.9 to 0.4, c1 = c2 = 2, velocity limit 20% of range. Violations (load-bus voltage 0.95-1.10 pu, line ratings, generator Q, slack P) enter as penalty terms. Newton-Raphson solves the power flow for every particle.
- **Comparison:** sensitivity top-k vs random-k of equal size (k = 2, 4, 8) vs all controls, at three load levels (283.4, 340.1 and 396.8 MW). A pandapower interior-point OPF is shown as a reference cost.

## Results (last run)

| Load | Start violations | Top-4 | Top-8 | Random-8 | All controls |
|---|---|---|---|---|---|
| 283.4 MW | 3 | 0 viol, 807.3 $/h | 0 viol, 799.6 $/h | 1 viol | 0 viol, 799.8 $/h |
| 340.1 MW | 15 | 0 viol, 1065.8 $/h | 0 viol, 1014.5 $/h | 4 viol | 0 viol, 1021.8 $/h |
| 396.8 MW | 20 | 5 viol | 0 viol, 1289.5 $/h | 7 viol | 0 viol, 1265.7 $/h |

The top-8 ranked controls cleared every violation at all three load levels, while random sets of the same size did not. Results at small k (2 and 4) are noisy with this PSO budget.

## Differences from the paper

Numbers will not match the paper exactly. This version uses scaled loads instead of the paper's loading cases, pandapower's transformer model, numerical rather than analytic sensitivities, and a smaller PSO budget to keep run time practical. Increase `NPART` and `ITERS` at the top of `opf_study.py` for more stable results.

## Citation

M. Abuella and C. J. Hatziadoniu, "Selection of Most Effective Control Variables for  
Solving Optimal Power Flow Using Sensitivity Analysis in Particle Swarm Algorithm,"  
[arXiv:1601.04150](https://arxiv.org/abs/1601.04150), 2016.

## License

Released under the MIT License.

---
### XAI & Graph Learning for Optimal Power Flow (Research Suite)
Explore the companion repositories in this research series:
- [1. Classical Sensitivity + PSO (IEEE 30-Bus)](https://github.com/MohamedAbuella/opf-control-variable-selection)
- [2. Tree-SHAP Control Selection (IEEE 30-Bus)](https://github.com/MohamedAbuella/opf-shap-control-selection)
- [3. Tree-SHAP Control Selection (GB System)](https://github.com/MohamedAbuella/opf-shap-control-selection-gb)
- [4. Tree-SHAP Control Selection (IEEE 118-Bus)](https://github.com/MohamedAbuella/opf-tree-shap-control-selection-118bus/blob/main/README.md)
- [5. GNN-SHAP Control Selection (IEEE 118-Bus)](https://github.com/MohamedAbuella/opf-gnn-shap-control-selection-118bus)
- [6. Adaptive GNN-SHAP Control Selection (IEEE 118-Bus)](https://github.com/MohamedAbuella/opf-gnn-shap-adaptive-control-selection-118bus)
- [7. Adaptive GNN-SHAP Control Selection (IEEE 300-Bus)](https://github.com/MohamedAbuella/opf-gnn-shap-adaptive-control-selection-300bus)
- [8. Market-Merit-Preserving Adaptive Control Selection (IEEE 300-Bus)](https://github.com/MohamedAbuella/opf-gnn-shap-market-merit-adaptive-control-300bus/blob/main/README.md)
---
