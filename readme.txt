# Codebase for Zeus 

## Structure: 
├── Dataset
│   ├── 2309.json: the Lightning Network topology captured in 2023, September. 
│   └── 2503.json: LN topolopy captured in 2025, March. 
├── simulation: the simulation codebase. 
│   ├── collateral.py: the sampling and path finding logic. Export sampled MHPs result(e.g., the path length, collateral) in json. 
│   ├── collateral_graph.py: Draw graphs based on the collateral result in json. 
│   ├── fee_stealing.py: the library for fee stealing simulation. 
│   ├── fee_stealing_graph.py: sample nodes and draw the fee stealing result graph. 
    ├── real_factor.py: calculate the griefing factor, based on the sampled result captured in collateral sampling stage. 
|   └── factor.py plot the relations over griefing factor. 
└── transactions
    └── zeus.js: The transaction overhead evaluation code using BItcoinjs lib. 


## Usage 
1. Install: 
1.1. For fee-stealing/griefing simulation, install the common graph and data analysis packages like NetworkX, Pandas, etc.
1.2 For transaction, install the "bitcoin-lib-js", "tiny-secp256k1", and "ECPair" npm packages in "transactions" folder. 

2. Run simulations:  Within the `/simulation` folder, please configure the file path(e.g., the topology path and output folders)
- Run collateral.py first. 
- Run the collateral_graph.py. 
- Run the fee_stealing_graph.py. 
- Run factor.py. 

3. Zeus construction: run `/transactions/zeus.js`. 