# Codebase for Zeus 

## Structure: 

├── Dataset
│   ├── 2207.json
│   ├── 2309.json
│   └── 2503.json
├── readme.txt
├── simulation
│   ├── collateral.py
│   ├── collateral_graph.py
│   ├── fee_stealing.py
│   ├── fee_stealing_graph.py
│   └── griefing_factor
│       ├── solve_experiment_1.py
│       ├── solve_experiment_1_local.py
│       ├── solve_experiment_2.py
│       ├── solve_experiment_3.py
│       └── solve_experiment_4.py
└── transactions
    └── zeus.js

## Usage 
1. Install: 
1.1. For fee-stealing/griefing simulation, install the common graph and data analysis packages like NetworkX, Pandas, etc.
1.2 For transaction, install the "bitcoin-lib-js", "tiny-secp256k1", and "ECPair" npm packages in "transactions" folder. 

2. Run fee-stealing and griefing simulations:  Within the `/simulation` folder, please configure the file path(e.g., the topology path and output folders)
- Run collateral.py first. 
- Run the collateral_graph.py. 
- Run the fee_stealing_graph.py. 


3. Run griefing factor evaluation. The configures are set in the global variables. 

3.1. To examine the global bound of condition 2 of k-fee security in the paper, run: 

python solve_experiment_1.py 

3.2. To examine the local (fix payment amount and hop number) bound of condition 2 of k-fee security in the paper, run: 

python solve_experiment_1_local.py 

3.3 To examine the global bound of condition 3 (tx_redeem weighted amount) of k-fee security in the paper, run: 

python solve_experiment_2.py 

3.3 To examine the global bound of condition 4 (stake size) of k-fee security in the paper, run: 

python solve_experiment_3.py 


3.4 To examine the feasibility condition of SPE, run 


python solve_experiment_4.py 


4. Zeus construction: run `/transactions/zeus.js`. 