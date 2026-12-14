# Zeus artifact

This artifact accompanies *Zeus: Demystifying Fee Security in Multi-Hop
Payments*. Figure and table numbers follow the full shepherd revision.
`Dataset/` contains the Lightning Network snapshots, `results/` holds the
archived experiment outputs, and generated figures and data go in
`reproduced/`.

## Setup

Run all commands from the repository root (`Zeus/`). Use Python 3.13 and about
1 GB of free disk space. Create a virtual environment and install the Python
dependencies for the evaluation scripts.

```sh
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

## Reproduce the evaluation figures

```sh
python simulation/evaluation/reproduce_paper_plots.py --jobs 4
```

This command uses the results saved in `results/` only for topology experiments
that involve random sampling. It recomputes all economic results from the model
parameters.

The command generates the 29 figure files used in the paper and an
auxiliary-capacity plot. Use `--outdir PATH` to choose a different output directory.

**Endpoint sampling.** For each simulated payment, we choose a sender and a
receiver. Under *uniform* sampling, each node has equal weight. The paper
calls the other rule *liquidity-weighted* in Figs. 10 and 16 and
*HTLC-limit-weighted* in Tables 3 and 4.

For weighted sampling, we use the maximum amount a channel advertises for a
single HTLC (`htlc_maximum_msat`). This limit can differ by direction. To
choose the sender, we add up each node's outgoing limits. To choose the
receiver, we add up its incoming limits. A higher sum makes the node more
likely to be chosen for that role.

**Relay capital and collateral.** In Fig. 11 and Table 7, *additional capital*
is the extra balance a relay needs in Zeus compared with Blitz (USD).
*Time-weighted collateral* accounts for how long each amount stays locked.
We multiply each amount by its lock duration and sum across all relays (USD·h).

| In the paper | What the command produces | Output |
| --- | --- | --- |
| Fig. 10(a,e) and Fig. 16(a,c,e,g) | Relay-fee exposure under liquidity-weighted and uniform endpoint sampling | `reproduced/topology/fee_exposure/` |
| Fig. 10(b,f) and Fig. 16(b,d,f,h) | Time-weighted principal collateral by protocol and payment amount | `reproduced/topology/collateral/*/plots/` |
| Fig. 10(c,d,g,h) and Figs. 17–18 | Local and global KFS-2 bounds (c,g), the joint SPE/KFS-2 payment region (d), the KFS-4 stake (h), and the appendix sensitivity plots | `reproduced/economic/` |
| Fig. 11(a,b) and Table 7 | Peak extra balance as a share of the payment (a) and percentage reduction in total time-weighted collateral (b), with the same relay fees in both protocols. The CSV gives the absolute values in Table 7. | `reproduced/relay_collateral/blitz_zeus_collateral.pdf` and `blitz_zeus_collateral.csv` |

## Check individual results

Each command checks a specific result in the paper.

| Command | What it checks in the paper |
| --- | --- |
| `python simulation/griefing_factor/test_economic_calibration.py` | Tests the economic model used in Fig. 10(c,d,g,h) and Figs. 17–18. It checks relay fees against liquidity costs, the KFS-1 deposit spread, and the KFS-2 rollback condition. |
| `python simulation/griefing_factor/report_operating_point.py` | Recomputes the operating point in Fig. 10(h) and prints the KFS-4 stake. |
| `python simulation/evaluation/report_recorded_topology.py` | Reads the archived March 2025 records. It prints the fee-exposure percentages for the USD 100, 100-designated-node case in Fig. 10(a,e) and the four AMHL relay-placement rows in Table 3. |
| `python simulation/evaluation/collateral_stability_analysis.py` | Uses archived routes from all three snapshots to recompute the six USD 100 estimates and paired-bootstrap confidence intervals in Table 4. |
| `python simulation/evaluation/blitz_zeus_collateral.py` | Generates Fig. 11 and the absolute values in Table 7 directly from the economic model. It writes the PDF and CSV to `reproduced/relay_collateral/`. |

The topology report labels its AMHL relay-placement rows “Table 4” in the
terminal. See Table 3 in the current paper.

## Run from the snapshots

The command in [Reproduce the evaluation figures](#reproduce-the-evaluation-figures)
redraws the paper's topology panels from the original simulation results saved
in `results/`. The commands below rerun those simulations directly from the
March 2025 Lightning Network snapshot (`Dataset/2503.json`). They draw new
random endpoint pairs from the topology, find and evaluate routes for those
pairs, and save the new results under `reproduced/fresh/2503/`.

These runs cover the fee-exposure and principal-collateral panels in Fig. 10
and the AMHL relay-placement counts in Table 3. The new collateral records also
provide the March 2025 inputs to Table 4. Set the Python hash seed to keep node
order stable across runs.

```sh
export PYTHONHASHSEED=0
```

**Fee exposure in Fig. 10(a,e).** The command measures what share of relay
fees can be captured for each payment amount and number of designated nodes.
It runs liquidity-weighted and uniform endpoint sampling and writes the summary
JSONs and plots to `reproduced/fresh/2503/fee_exposure/`. For Fig. 16(a,c,e,g),
use `2207` (July 2022) or `2309` (September 2023) in the dataset and output paths.

```sh
python simulation/fee_stealing_graph.py --graph Dataset/2503.json \
  --seed 202503 --output reproduced/fresh/2503/fee_exposure
```

**AMHL relay placement in Table 3.** The command keeps 500 eligible USD 100
routes using HTLC-limit-weighted sampling and 50 designated nodes. It counts
routes with at least two designated relays and routes with an honest relay
between two designated relays. It also records the number of attempts. Repeat
with `--payment-usd` set to `20`, `50`, and `200` and a different output file
for each row.

```sh
python simulation/evaluation/amhl_route_feasibility.py --graph Dataset/2503.json \
  --payment-usd 100 --output reproduced/fresh/2503/placement-100.json
```

**Principal collateral in Fig. 10(b,f) and Table 4.** The first command
attempts 500 endpoint pairs per payment amount and sampling rule. It evaluates
LN/AMHL, Blitz, and Zeus on the same routes and writes the route-level records
to `raw/`. The second command reads those records and draws the two panels in
`plots/`. For Fig. 16(b,d,f,h), replace `2503` in the paths with `2207` or
`2309`. For the September 2023 plots, add `--btc-usd-rate 82000 --legacy-log-label`
to `collateral_graph.py` to match the display conversion used in the paper.

```sh
python simulation/collateral.py --graph Dataset/2503.json \
  --num-samples 500 --output-dir reproduced/fresh/2503/raw
python simulation/collateral_graph.py --results-dir reproduced/fresh/2503/raw \
  --output-dir reproduced/fresh/2503/plots --plots-only
```

Once `reproduced/fresh/` contains `raw/` records for all three snapshots, this
command recomputes Table 4 from those runs.

```sh
python simulation/evaluation/collateral_stability_analysis.py --results-root reproduced/fresh
```

## Transaction sizes

Use Node.js 24 and install the locked dependencies for the size checks in
Tables 5–6.

```sh
npm --prefix transactions ci --ignore-scripts
```

The following command reports selected transaction sizes from Tables 5–6.

```sh
node transactions/zeus.js
```
