# Zeus artifact


## Setup

Unpack the archive and run these commands from `Zeus/`. Use Python 3.13 and
about 1 GB of free disk space. The transaction example uses Node.js 24.

```sh
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

## Quick check

```sh
python simulation/griefing_factor/test_economic_calibration.py
python simulation/griefing_factor/report_operating_point.py
python simulation/evaluation/report_recorded_topology.py
python simulation/evaluation/collateral_stability_analysis.py
python simulation/evaluation/blitz_zeus_collateral.py
```


## Figures and tables

```sh
python simulation/evaluation/reproduce_paper_plots.py --jobs 4
```

This generates the 29 figure files used in the revision and the auxiliary-capacity
plot. Use `--outdir PATH` to choose a different output directory.

| In the paper | Output |
| --- | --- |
| Fig. 10(a,e) and Fig. 16 fee-exposure panels | `reproduced/topology/fee_exposure/` |
| Fig. 10(b,f) and Fig. 16 collateral panels | `reproduced/topology/collateral/*/plots/` |
| Fig. 10(c,d,g,h) and Figs. 17–18 | `reproduced/economic/` |
| Fig. 11 and Table 2 | `reproduced/relay_collateral/blitz_zeus_collateral.pdf` and `blitz_zeus_collateral.csv` |
| Table 4 | `report_recorded_topology.py` prints the four route-placement rows |
| Table 5 | `collateral_stability_analysis.py` prints the six estimates and paired-bootstrap intervals |

## Run from the snapshots

These examples use March 2025. For collateral, use `2207` or `2309` in both
paths to run an earlier snapshot. For Table 4, use payment amounts 20, 50,
100, and 200 with a separate output file for each.

```sh
export PYTHONHASHSEED=0
python simulation/fee_stealing_graph.py --graph Dataset/2503.json --seed 202503 --output reproduced/fresh/2503/fee_exposure
python simulation/evaluation/amhl_route_feasibility.py --graph Dataset/2503.json --payment-usd 100 --output reproduced/fresh/2503/placement-100.json
python simulation/collateral.py --graph Dataset/2503.json --num-samples 500 --output-dir reproduced/fresh/2503/raw
python simulation/collateral_graph.py --results-dir reproduced/fresh/2503/raw --output-dir reproduced/fresh/2503/plots --plots-only
```

## Transaction sizes

```sh
npm --prefix transactions ci --ignore-scripts
node transactions/zeus.js 1
node transactions/zeus.js 20
```

