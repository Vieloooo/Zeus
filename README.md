# Zeus artifact

This repository contains the datasets, simulations, and transaction prototype
used by the Zeus paper.

## Setup

The artifact was tested with Python 3.13.2. Install the pinned Python
dependencies:

```bash
python -m pip install -r requirements.txt
```

## Reproduce the evaluation figures

The artifact keeps immutable experiment inputs under `Dataset/` and archived
evaluation records under `results/`. Generated files are written beside those
records or to a dedicated `plots/` subdirectory:

| Experiment | Input | Output |
|---|---|---|
| KFS/SPE | model parameters in `simulation/griefing_factor/` | `results/economic/` |
| Fee exposure | `results/topology/fee_exposure/<snapshot>/*.json` | the same snapshot directory |
| Collateral | `results/topology/collateral/<snapshot>/raw/` | `results/topology/collateral/<snapshot>/plots/` |
| Auxiliary capacity | parameters in `simulation/evaluation/auxiliary_channel_capacity.py` | `results/auxiliary/` |

From the repository root, reproduce all 29 non-transaction figures referenced
by the paper with:

```bash
python simulation/evaluation/reproduce_paper_plots.py --jobs 4
```

The topology plots are regenerated from the archived records used by the paper,
so plotting does not resample routes. This separates exact figure reproduction
from a fresh stochastic rerun. The September 2023 collateral panels retain the
82,000 USD/BTC plotting conversion used by their archived configuration; the
reported collateral-reduction ratios are invariant to this display conversion.

### KFS/SPE checks

The economic model prices deposits and principal over three hours and incoming
premiums over four hours. From the repository root, first run the invariant
checks and then reproduce exactly the 16 KFS/SPE PNGs referenced by the paper:

```bash
python simulation/griefing_factor/test_economic_calibration.py
python simulation/griefing_factor/reproduce_paper_plots.py --jobs 4
```

These figures are written to `results/economic/` with the same filenames used by
the paper. The reproduction command covers the local/global KFS-2, KFS-3,
KFS-4, and joint SPE/KFS-2 panels. To reproduce the numerical operating point
quoted in the evaluation, run:

```bash
python simulation/griefing_factor/report_operating_point.py
```

## Fresh topology reruns

Fresh reruns read a snapshot from `Dataset/` and write to a caller-selected
directory. They preserve the original stochastic sampling behavior.

```bash
python simulation/fee_stealing_graph.py \
  --graph Dataset/2503.json \
  --output results/rerun/fee_exposure/2503

python simulation/collateral.py \
  --graph Dataset/2503.json \
  --num-samples 500 \
  --output-dir results/rerun/collateral/2503/raw
python simulation/collateral_graph.py \
  --results-dir results/rerun/collateral/2503/raw \
  --output-dir results/rerun/collateral/2503/plots \
  --plots-only
```

Because these commands sample new endpoint pairs, their estimates may differ
slightly from the archived paper records.

## Supplemental evaluation checks

Recompute the cross-snapshot collateral table and confidence intervals:

```bash
python simulation/evaluation/collateral_stability_analysis.py
```

The auxiliary-capacity script writes its CSV, PDF, and PNG to an explicit
directory:

```bash
python simulation/evaluation/auxiliary_channel_capacity.py \
  --outdir results/auxiliary
```

The AMHL route-placement script and its four archived outputs are under
`simulation/evaluation/` and `results/topology/amhl/`, respectively. For
example, the paper's $100 row can be rerun with:

```bash
python simulation/evaluation/amhl_route_feasibility.py \
  --graph Dataset/2503.json \
  --payment-usd 100 \
  --output results/rerun/amhl/100usd.json
```

## Transaction prototype

Install its JavaScript dependencies and run `transactions/zeus.js`.
