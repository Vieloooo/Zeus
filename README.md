# Zeus artifact

This repository contains the datasets, simulations, and transaction prototype
used by the Zeus paper.

## Setup

The artifact was tested with Python 3.13.2. Install the pinned Python
dependencies:

```bash
python -m pip install -r requirements.txt
```

## Reproduce the paper's KFS/SPE plots

The economic model prices deposits and principal over three hours and incoming
premiums over four hours. From the repository root, first run the invariant
checks and then reproduce exactly the 16 KFS/SPE PNGs referenced by the paper:

```bash
python simulation/griefing_factor/test_economic_calibration.py
python simulation/griefing_factor/reproduce_paper_plots.py --jobs 4
```

The figures are written to `results/economic/` with the same filenames used by
the paper. The reproduction command covers the local/global KFS-2, KFS-3,
KFS-4, and joint SPE/KFS-2 panels; it does not rerun unrelated topology or
auxiliary-capacity experiments. To reproduce the numerical operating point
quoted in the evaluation, run:

```bash
python simulation/griefing_factor/report_operating_point.py
```

## Other simulations

- Topology collateral: run `simulation/collateral.py`, then
  `simulation/collateral_graph.py`.
- Fee stealing: run `simulation/fee_stealing.py`, then
  `simulation/fee_stealing_graph.py`.
- Transaction prototype: install its JavaScript dependencies and run
  `transactions/zeus.js`.
