const bitcoin = require('bitcoinjs-lib');
const ecc = require('tiny-secp256k1');
const crypto = require('crypto');
const { ECPairFactory } = require('ecpair');

// Use at least one relay so the relay transaction spends a trigger output.
const n = Number(process.argv[2] ?? '1');
if (process.argv.length > 3 || !Number.isInteger(n) || n < 1 || n > 20) {
    console.error('Usage: node zeus.js [relay count from 1 to 20]');
    process.exit(2);
}

// Initialize libraries
bitcoin.initEccLib(ecc);
const ECPair = ECPairFactory(ecc);
const network = bitcoin.networks.testnet;

const {
    toXOnly,
    tapTreeToList,
    tapTreeFromList,
} = require('bitcoinjs-lib/src/psbt/bip371');
const { witnessStackToScriptWitness, isP2SHScript } = require('bitcoinjs-lib/src/psbt/psbtutils');
const { isTaptree } = require('bitcoinjs-lib/src/types');
const {
    LEAF_VERSION_TAPSCRIPT,
    tapleafHash,
} = 'bitcoinjs-lib/src/payments/bip341';


const N_round = 5000; // Number of rounds for the heavy computation
const T = 1000; // the T_expire in the paper. The payeeCol lifetime 
const maxTxFee = 5000; // The maximum transaction fee
const c_burn = maxTxFee + 2000; // The amount of payeeCol that will be burned.
// Generate key pairs for the participants
const payerKeyPair = ECPair.makeRandom({ network });
const payeeKeyPair = ECPair.makeRandom({ network });


// Convert to x-only pubkeys for Taproot
const payerPubkey = toXOnly(payerKeyPair.publicKey);
const payeePubkey = toXOnly(payeeKeyPair.publicKey);

// Generate an internal key that logically noone has the private key. e.g., set the pubkey as 0x0000000
const internalKey = ECPair.makeRandom({ network });
const internalPubkey = toXOnly(internalKey.publicKey);

// Generate an internal key co-owned by the payer and relay 
const chanKey1 = ECPair.makeRandom({ network });
const chanPubkey1 = toXOnly(chanKey1.publicKey);

// Generate an internal key co-owned by the relay and payee
const chanKey2 = ECPair.makeRandom({ network });
const chanPubkey2 = toXOnly(chanKey2.publicKey);


// Generate a key that represents the relay node U_i
const relayKey = ECPair.makeRandom({ network });
const relayPubkey = toXOnly(relayKey.publicKey);


// Create the heavy spend script: add 1 to itself N times then check payee signature
function createHeavySpendScript() {
    const scriptOps = [];

    // Start with 1
    scriptOps.push(bitcoin.opcodes.OP_1);

    // Add 1 to it 100 times
    for (let i = 0; i < N_round; i++) {
        scriptOps.push(bitcoin.opcodes.OP_1);
        scriptOps.push(bitcoin.opcodes.OP_ADD);
    }

    // drop the computation result 
    scriptOps.push(bitcoin.opcodes.OP_DROP);
    //Check payee's signature. 
    scriptOps.push(payeePubkey);
    scriptOps.push(bitcoin.opcodes.OP_CHECKSIG);

    return bitcoin.script.compile(scriptOps);
}

// Create the timelock script: after block height T, payee can spend
function createTimelockScript() {
    return bitcoin.script.compile([
        bitcoin.script.number.encode(T), // Absolute timelock until this block height
        bitcoin.opcodes.OP_CHECKLOCKTIMEVERIFY,
        bitcoin.opcodes.OP_DROP,
        payeePubkey,
        bitcoin.opcodes.OP_CHECKSIG
    ]);
}

function createMockedPayeeCol() {
    // Construct Taproot spend paths
    const heavySpendScript = createHeavySpendScript(); // Example N value
    const timelockScript = createTimelockScript(); // Example block height
    // Create the Taproot script tree with both spend paths
    const scriptTree = [
        {
            output: heavySpendScript
        },
        {
            output: timelockScript
        }
    ];
    // Create the Taproot output
    const p2tr = bitcoin.payments.p2tr({
        internalPubkey,
        scriptTree,
        network
    });
    // Mock the P2TR UTXO
    const mockedPayeeCol = {
        txid: crypto.randomBytes(32).toString('hex'),
        vout: 0,
        value: c_burn,
        script: p2tr.output,
        address: p2tr.address
    };
    return { p2tr, mockedPayeeCol };
}


const { p2tr: payeeColP2TR, mockedPayeeCol } = createMockedPayeeCol();
console.log('Taproot address:', payeeColP2TR.address);
console.log('Mocked payeeCol UTXO txid:', mockedPayeeCol.txid);
console.log('Mocked payee on-chain collateral value:', mockedPayeeCol.value);



function createMockedChannelFunding(pk) {
    // Create the Taproot output using only chanKey1 as the internal key (key-path only)
    const p2tr = bitcoin.payments.p2tr({
        internalPubkey: pk,
        network
    });

    // Mock the P2TR UTXO
    const mockedChannelFunding = {
        txid: crypto.randomBytes(32).toString('hex'),
        vout: 0,
        value: 100000000, // 1 BTC
        script: p2tr.output,
        address: p2tr.address
    };

    return { p2tr, mockedChannelFunding };
}

// Create a mocked channel funding UTXO
const { p2tr: channelFundingP2TR1, mockedChannelFunding: mockedChannelFunding1 } = createMockedChannelFunding(chanPubkey1);
const { p2tr: channelFundingP2TR2, mockedChannelFunding: mockedChannelFunding2 } = createMockedChannelFunding(chanPubkey2);


/*
1. Construct the splicing transaction. 
(U_0, payer; U_1: relay; U_2: payee)
 \noindent \underline{$\operatorname{genSplicingTxs}(\gamma.\text{id}, \text{Out}_{\text{col-payee}}, \mathcal{M})$:}
    \begin{enumerate}[leftmargin=*, topsep=0pt]
        \item Lookup the corresponding channel $\gamma$ based on $\gamma.id$. 
        \item Parse $\mathcal{M}$ to obtain the parameters within it: $\mathcal{M} = (U, \Gamma, x, \text{Fees}, \mathcal{S})$. 
        \item Construct the splicing transaction $tx_{\text{splicing}}$: 
        \begin{itemize}
            \item $\hat{\theta}_0 := \{ \text{amt}: x + n \epsilon, \phi: ((s \leq \text{rel}(t_{\text{close}} + \Delta)) \land \text{Sig}(U_{n+1})) \lor (\text{Sig}(U_0) \geq \text{rel}(t_{\text{close}} + \Delta)) \}$
            \item For $i \in [1, n]$, $\hat{\theta}_i := \{ \text{amt}: \epsilon, \phi: \text{Sig}(U_i) \leq \text{rel}(2t_{\text{close}} + \Delta) \}$.
            \item $\theta_0 := \{ \text{amt}: lb - x - (2n) \epsilon, \phi: \text{Sig}(U_0) \}$.
            \item $\theta_1 := \{ \text{amt}: rb, \phi: \text{Sig}(U_1) \}$.
            \item $tx_{\text{splicing}} := \operatorname{genState}(\gamma_0, \{\hat{\theta}_0, \ldots, \hat{\theta}_n, \theta_0, \theta_1\})$.
        \end{itemize}
        \item Generate the redeem transaction $tx_{\text{redeem}}$: 
        \begin{itemize}
            \item $\theta_0 := \{ \text{amt}: x, \phi: \text{Sig}(U_{n+1}) \}$.
            \item For each $i \in [1, n]$, $\theta_{i + 1} := \{ \text{amt}: \epsilon, \phi: \text{Sig}(U_i) \leq \text{rel}(t_{\text{close}} + \Delta) \}$.
            \item $tx_{\text{redeem}} := \{\text{Ins}[0]: \{tx: tx_{\text{splicing}}, \text{idx}: 0\}, \text{Outs}: (\theta_0, \ldots, \theta_{n+1})\}$.
        \end{itemize}
        \item Generate the slash transaction $tx_{\text{slash}}$:
        \begin{itemize}
            \item $\theta_0 := \{ \text{amt}: x + n \epsilon, \phi: \text{Sig}(U_0)\}$.
            \item $\theta_1 := \{ \text{amt}: c_{\text{burn}}, \phi: \text{Sig}(0) \}$.
            \item $tx_{\text{slash}} := \{\text{Ins}[0]: \{tx: tx_{\text{splicing}}, \text{idx}: 0\}, \text{Ins}[1]: \{tx: tx_{\text{col-payee}}, \text{idx}: \text{idx}\}, \text{Outs}: (\theta_{\text{slash}}, \theta_{\text{return}})\}$.
        \end{itemize}
        \item Return $(tx_{\text{splicing}}, tx_{\text{redeem}}, tx_{\text{slash}})$.
    \end{enumerate}

For the splicing tx tx_splicing, it take the "mockedChannelFunding1" as the input UTXO, and the output state is detailed above. 
For the redeem tx tx_redeem, which takes the 0-th output of tx_splicing as the input UTXO, providing with a secret, and the output state is detailed above. 
For the slash tx tx_slash, it takes the 0-th output of tx_splicing and the mockedPayeeCol, and the mockedPayeeCol as the input UTXOs, and the output state is detailed above.
*/



function createSplicingTransactions(n = 6, x = 10_000_000, epsilon = 1, tclose = 144, delta = 6) {
    // Define parameters
    const lb = 500_000_000; // Left balance (payer's initial balance)
    const rb = 500_000_000; // Right balance (relay's initial balance)
    const preimage = crypto.randomBytes(32);
    // Fix: Apply SHA-256 twice to match OP_HASH256 behavior
    const hash = crypto.createHash('sha256')
        .update(crypto.createHash('sha256').update(preimage).digest())
        .digest();

    console.log('HTLC Preimage:', preimage.toString('hex'));
    console.log('HTLC Hash:', hash.toString('hex'));
    // 1. Create the splicing transaction
    let psbt = new bitcoin.Psbt({ network });

    // Add input from channel funding
    psbt.addInput({
        hash: mockedChannelFunding1.txid,
        index: mockedChannelFunding1.vout,
        witnessUtxo: {
            script: mockedChannelFunding1.script,
            value: 1_000_000_000 // spend all 1 btc from the channel funding
        },
        tapInternalKey: chanPubkey1
    });

    // Create output script for hat_theta_0
    // ((s ≤ rel(t_close + Delta)) ∧ Sig(payee)) ∨ (Sig(payer) ≥ rel(t_close + Delta))
    const hat_theta_0_script_1 = bitcoin.script.compile([
        // first case: After timeout, the payer can reclaim the fund back. (relative timelock)
        bitcoin.script.number.encode(tclose + delta),
        bitcoin.opcodes.OP_CHECKSEQUENCEVERIFY,
        bitcoin.opcodes.OP_DROP,
        payerPubkey,
        bitcoin.opcodes.OP_CHECKSIG,
    ]);
    const hat_theta_0_script_2 = bitcoin.script.compile([
        // second case: Within the timeout, the payee can claim the fund with the preimage.
        bitcoin.opcodes.OP_HASH256,
        hash,
        bitcoin.opcodes.OP_EQUALVERIFY,
        payeePubkey,
        bitcoin.opcodes.OP_CHECKSIG,
    ]);
    const hat_theta_0_scriptTree = [
        {
            output: hat_theta_0_script_1
        },
        {
            output: hat_theta_0_script_2
        }
    ];
    // Create ptr for hat_theta_0
    const { address: splicing_out_addr } = bitcoin.payments.p2tr({
        internalPubkey: chanPubkey1,
        scriptTree: hat_theta_0_scriptTree,
        network: network
    });

    // Output 0: hat_theta_0
    psbt.addOutput({
        value: x + n * epsilon,
        address: splicing_out_addr,
        tapInternalKey: chanPubkey1,
        tapTree: { leaves: tapTreeToList(hat_theta_0_scriptTree) }
    });

    // Output for each intermediary (hat_theta_i)
    for (let i = 1; i <= n; i++) {
        // Sig(relay) ≤ rel(2*t_close + Delta)
        let hat_theta_i_script_1 = bitcoin.script.compile([
            bitcoin.script.number.encode(2 * tclose + delta),
            bitcoin.opcodes.OP_CHECKSEQUENCEVERIFY,
            bitcoin.opcodes.OP_DROP,
            payerPubkey,
            bitcoin.opcodes.OP_CHECKSIG
        ]);
        let hat_theta_i_script_2 = bitcoin.script.compile([
            relayPubkey, // In the real case, this should be the pubkey of the i-th relay. 
            bitcoin.opcodes.OP_CHECKSIG
        ]);
        let hat_theta_i_scriptTree = [
            {
                output: hat_theta_i_script_1
            },
            {
                output: hat_theta_i_script_2
            }
        ]
        let { address: hat_theta_i_p2tr_addr } = bitcoin.payments.p2tr({
            internalPubkey: relayPubkey, // In the real case, this should be the pubkey of the i-th relay.
            scriptTree: hat_theta_i_scriptTree,
            network
        });

        psbt.addOutput({
            value: epsilon,
            address: hat_theta_i_p2tr_addr,
            tapInternalKey: relayPubkey, // In the real case, this should be the pubkey of the i-th relay. 
            tapTree: { leaves: tapTreeToList(hat_theta_i_scriptTree) },
        });
    }

    // Output theta_0: payer's remaining balance
    const { address: theta_0_p2tr_addr } = bitcoin.payments.p2tr({
        internalPubkey: chanPubkey1,
        network
    });

    psbt.addOutput({
        value: lb + rb - x - (2 * n * epsilon) - maxTxFee, // 30_000 is the transaction fee
        address: theta_0_p2tr_addr,
        tapInternalKey: chanPubkey1
    });


    // Sign with the channel key
    const tweakedChannelKey1 = chanKey1.tweak(
        bitcoin.crypto.taggedHash('TapTweak', chanPubkey1)
    );
    psbt.signInput(0, tweakedChannelKey1);
    psbt.setMaximumFeeRate(100_000_000);
    psbt.finalizeAllInputs();

    const tx_splicing = psbt.extractTransaction();


    // 2. Create the redeem transaction

    // Construct the redeem script for the splicing main UTXO 
    const redeem_splicing = {
        output: hat_theta_0_script_2,
        redeemVersion: 192
    }

    // Get the splicing main output 
    let { output, witness } = bitcoin.payments.p2tr({
        internalPubkey: chanPubkey1,
        scriptTree: hat_theta_0_scriptTree,
        redeem: redeem_splicing,
        network
    });

    let psbt_redeem = new bitcoin.Psbt({ network });
    // Add input from splicing tx (0th output)
    psbt_redeem.addInput({
        hash: tx_splicing.getId(),
        index: 0,
        witnessUtxo: {
            value: x + n * epsilon,
            script: output
        },
    });
    let splicing_tapLeafScript = {
        leafVersion: redeem_splicing.redeemVersion,
        script: redeem_splicing.output,
        controlBlock: witness[witness.length - 1],
    }
    psbt_redeem.updateInput(0, {
        tapLeafScript: [
            {
                leafVersion: redeem_splicing.redeemVersion,
                script: redeem_splicing.output,
                controlBlock: witness[witness.length - 1],
            },
        ],
    });
    // Output 0: x amount to payee
    const { address: payee_addr } = bitcoin.payments.p2tr({
        internalPubkey: payeePubkey,
        network
    });

    psbt_redeem.addOutput({
        value: x - maxTxFee, // minus some fee
        address: payee_addr,
        tapInternalKey: payeePubkey,
    });

    // Outputs for each relay node
    for (let i = 1; i <= n; i++) {
        const { address: relay_addr } = bitcoin.payments.p2tr({
            internalPubkey: relayPubkey, // Using relay pubkey
            network
        });

        psbt_redeem.addOutput({
            value: epsilon,
            address: relay_addr,
            tapInternalKey: relayPubkey,
        });
    }

    psbt_redeem.signInput(0, payeeKeyPair);

    // We have to construct our witness script in a custom finalizer

    const customFinalizer = (_inputIndex, input) => {
        const scriptSolution = [
            input.tapScriptSig[0].signature,
            preimage
        ];
        const witness = scriptSolution
            .concat(splicing_tapLeafScript.script)
            .concat(splicing_tapLeafScript.controlBlock);

        return {
            finalScriptWitness: witnessStackToScriptWitness(witness)
        }
    }

    psbt_redeem.finalizeInput(0, customFinalizer);


    const tx_redeem = psbt_redeem.extractTransaction();

    // 3. construct the slash tx 
    let psbt_slash = new bitcoin.Psbt({ network });
    // Input 0: Add input from splicing tx (0th output)

    // Construct the redeem script for the splicing main UTXO 
    const revoke_splicing = {
        output: hat_theta_0_script_1,
        redeemVersion: 192
    }


    // Get the splicing main output 
    const { output: splicing_revoke_output, witness: splicing_revoke_witness } = bitcoin.payments.p2tr({
        internalPubkey: internalPubkey,
        scriptTree: hat_theta_0_scriptTree,
        redeem: revoke_splicing,
        network
    });

    psbt_slash.addInput({
        hash: tx_splicing.getId(),
        index: 0,
        witnessUtxo: {
            value: x + n * epsilon,
            script: splicing_revoke_output
        },
    });
    let splicing_revoke_tapLeafScript = {
        leafVersion: revoke_splicing.redeemVersion,
        script: revoke_splicing.output,
        controlBlock: splicing_revoke_witness[splicing_revoke_witness.length - 1],
    }
    psbt_slash.updateInput(0, {
        tapLeafScript: [
            {
                leafVersion: revoke_splicing.redeemVersion,
                script: revoke_splicing.output,
                controlBlock: splicing_revoke_witness[splicing_revoke_witness.length - 1],
            },
        ],
    });

    // Input 1: the (mocked) payee's collateral 
    // Construct Taproot spend paths
    const payeeCol_heavySpendScript = createHeavySpendScript(); // Example N value
    const payeeCol_timelockScript = createTimelockScript(); // Example block height
    const payeeCol_scriptTree = [
        {
            output: payeeCol_heavySpendScript
        },
        {
            output: payeeCol_timelockScript
        }
    ];

    const slash_payeeCol = {
        output: payeeCol_heavySpendScript,
        redeemVersion: 192
    }


    // Get the splicing main output 
    const { output: payeeCol_slash_output, witness: payeeCol_slash_witness } = bitcoin.payments.p2tr({
        internalPubkey: internalPubkey,
        scriptTree: payeeCol_scriptTree,
        redeem: slash_payeeCol,
        network
    });

    // Add input from payeeCol (1th output)
    psbt_slash.addInput({
        hash: mockedPayeeCol.txid,
        index: 0,
        witnessUtxo: {
            value: c_burn, 
            script: payeeCol_slash_output
        },
    });
    let payeeCol_slash_tapLeafScript = {
        leafVersion: slash_payeeCol.redeemVersion,
        script: slash_payeeCol.output,
        controlBlock: payeeCol_slash_witness[payeeCol_slash_witness.length - 1],
    }
    psbt_slash.updateInput(1, {
        tapLeafScript: [
            {
                leafVersion: slash_payeeCol.redeemVersion,
                script: slash_payeeCol.output,
                controlBlock: payeeCol_slash_witness[payeeCol_slash_witness.length - 1],
            },
        ],
    });

    // Output 0: x amount to payee
    const { address: payer_addr } = bitcoin.payments.p2tr({
        internalPubkey: payerPubkey,
        network
    });

    psbt_slash.addOutput({
        value: x + n * epsilon, // minus some fee
        address: payer_addr,
        tapInternalKey: payerPubkey,
    });


    psbt_slash.signInput(0, payerKeyPair);
    psbt_slash.signInput(1, payeeKeyPair);

    // We have to construct our witness script in a custom finalizer
    psbt_slash.setMaximumFeeRate(100_000_000);
    psbt_slash.finalizeInput(0);
    psbt_slash.finalizeInput(1);


    const tx_slash = psbt_slash.extractTransaction();

    return {
        tx_splicing, tx_redeem, tx_slash
    };
}


function createLockPrmTxs(tx_splicing, tx_redeem ,n = 6, x = 10_000_000, epsilon = 1, tclose = 144, delta = 6) {
    /*
    1. create the transaction representing the lock-Prm state between U_1 and U_2 (relay and payee). In this tx, it takes the 0-th output of mockedChannelFunding(P2TR, key-path spending) as the input UTXO, and the outputs are: 
        a. a P2TR output with chanKey2 as the internal key, and the script leaves are: 
            - After a absolute timelock, the payee can claim the fund
            - the chanKey2(representing the 2-2 multisig between relay and payee) can claim the fund without any timelock. 
        b. a P2TR output with chanKey2 as the internal key, and the script leaves are:
            - After a absolute timelock, the relay can claim the fund
            - the chanKey2(representing the 2-2 multisig between relay and payee) can claim the fund without any timelock.
        c. a P2TR output with chanKey2 as the internal key, without any script leaves. 
    */
    const lockTime_Prcpl = 2 * tclose + delta; // Absolute timelock (using the global T value)
    const lockTime_Prm = 2 * tclose + 2* delta; // Absolute timelock (using the global T value)
    const relay_fee_float = x * 0.0002 * n;
    const relay_fee = Math.floor(relay_fee_float);


    // Create the transaction
    let psbt = new bitcoin.Psbt({ network });

    // Add input from channel funding
    psbt.addInput({
        hash: mockedChannelFunding2.txid,
        index: mockedChannelFunding2.vout,
        witnessUtxo: {
            script: mockedChannelFunding2.script,
            value: mockedChannelFunding2.value
        },
        tapInternalKey: chanPubkey2
    });

    // a. Create first output with chanKey2 as internal key and two script leaves
    // Leaf 1: After absolute timelock, payee can claim
    const script_a_leaf1 = bitcoin.script.compile([
        bitcoin.script.number.encode(lockTime_Prcpl),
        bitcoin.opcodes.OP_CHECKLOCKTIMEVERIFY,
        bitcoin.opcodes.OP_DROP,
        payeePubkey,
        bitcoin.opcodes.OP_CHECKSIG
    ]);

    // Leaf 2: chanKey2 (2-2 multisig between relay and payee) can claim without timelock
    const script_a_leaf2 = bitcoin.script.compile([
        chanPubkey2, 
        bitcoin.opcodes.OP_CHECKSIG
    ]);

    const scriptTree_a = [
        {
            output: script_a_leaf1
        },
        {
            output: script_a_leaf2
        }
    ];

    // Create P2TR for output a
    const { output: script_a_output, address: addr_a, hash: script_a_hash } = bitcoin.payments.p2tr({
        internalPubkey: chanPubkey2,
        scriptTree: scriptTree_a,
        network
    });

    psbt.addOutput({
        value: x + relay_fee,
        address: addr_a
    });

    // b. Create second output with chanKey2 as internal key and two script leaves
    // Leaf 1: After absolute timelock, relay can claim
    const script_b_leaf1 = bitcoin.script.compile([
        bitcoin.script.number.encode(lockTime_Prm),
        bitcoin.opcodes.OP_CHECKLOCKTIMEVERIFY,
        bitcoin.opcodes.OP_DROP,
        relayPubkey,
        bitcoin.opcodes.OP_CHECKSIG
    ]);

    // Leaf 2: chanKey2 (2-2 multisig between relay and payee) can claim without timelock
    const script_b_leaf2 = bitcoin.script.compile([
        chanPubkey2, 
        bitcoin.opcodes.OP_CHECKSIG
    ]);

    const scriptTree_b = [
        {
            output: script_b_leaf1
        },
        {
            output: script_b_leaf2
        }
    ];

    // Create P2TR for output b
    const { address: addr_b } = bitcoin.payments.p2tr({
        internalPubkey: chanPubkey2,
        scriptTree: scriptTree_b,
        network
    });

    psbt.addOutput({
        value: relay_fee,
        address: addr_b
    });

    // c. Create third output with chanKey2 as internal key, without script leaves
    const { address: addr_c } = bitcoin.payments.p2tr({
        internalPubkey: chanPubkey2,
        network
    });

    // Calculate remaining amount (total - outputs a and b - fee)
    const remainingAmount = mockedChannelFunding2.value - x - 2*relay_fee - maxTxFee;

    psbt.addOutput({
        value: remainingAmount,
        address: addr_c
    });

    // Sign the transaction with chanKey2
    const tweakedChanKey2 = chanKey2.tweak(
        bitcoin.crypto.taggedHash('TapTweak', chanPubkey2)
    );
    psbt.signInput(0, tweakedChanKey2);
    psbt.setMaximumFeeRate(100_000_000);
    psbt.finalizeAllInputs();
    const tx_lockPrm = psbt.extractTransaction();
    /*
    2. Construct the left revoke transaction tx_rvk_L. The left revoke tx takes the tx_lock_prm's 0-th output(script) as the first input UTXO, and directly redeem with the key-path using chanKey2. It also takes the 1-th output of tx_splicing as the second input UTXO, (hat_theta_i_script_2), spending with relay's signature. The output is: 
        a. a P2TR with all the amount to the relay (using relayPubKey as the internal key)

    */
    
    // Create the left revoke transaction
    let psbt_rvk_L = new bitcoin.Psbt({ network });
    

    // Add first input: 0-th output from tx_lockPrm (key-path spending)
    psbt_rvk_L.addInput({
        hash: tx_lockPrm.getId(),
        index: 0, // First output of lockPrm tx
        witnessUtxo: {
            script: script_a_output, // Using the scriptTree_a from lockPrm
            value: x + relay_fee
        },
        tapInternalKey: chanPubkey2, 
        tapMerkleRoot: script_a_hash
    });
    //console.log('script_a_output:', script_a_output);
    
    // Add second input: 1-th output from tx_splicing (script-path spending)
    // Reference the hat_theta_i_script_2 from tx_splicing transaction
    const hat_theta_i_script_2 = bitcoin.script.compile([
        relayPubkey, // The relay's pubkey
        bitcoin.opcodes.OP_CHECKSIG
    ]);
    
    const hat_theta_i_scriptTree = [
        {
            output: bitcoin.script.compile([
                bitcoin.script.number.encode(2 * tclose + delta),
                bitcoin.opcodes.OP_CHECKSEQUENCEVERIFY,
                bitcoin.opcodes.OP_DROP,
                payerPubkey,
                bitcoin.opcodes.OP_CHECKSIG
            ])
        },
        {
            output: hat_theta_i_script_2
        }
    ];
    
    // Create the redeem information for the script path
    const redeem_hat_theta_i = {
        output: hat_theta_i_script_2,
        redeemVersion: 192
    };
    
    // Generate the necessary information for script-path spending
    const { output: hat_theta_i_output, witness: hat_theta_i_witness } = bitcoin.payments.p2tr({
        internalPubkey: relayPubkey,
        scriptTree: hat_theta_i_scriptTree,
        redeem: redeem_hat_theta_i,
        network
    });
    const relayTrigger = tx_splicing.outs[1];
    if (!relayTrigger || relayTrigger.value !== epsilon || !relayTrigger.script.equals(hat_theta_i_output)) {
        throw new Error('The splicing transaction has no matching first relay trigger');
    }
    
    psbt_rvk_L.addInput({
        hash: tx_splicing.getId(),
        index: 1, // Second output of splicing tx (assuming we're using the first relay's output)
        witnessUtxo: {
            script: relayTrigger.script,
            value: relayTrigger.value
        },
        tapLeafScript: [
            {
                leafVersion: redeem_hat_theta_i.redeemVersion,
                script: redeem_hat_theta_i.output,
                controlBlock: hat_theta_i_witness[hat_theta_i_witness.length - 1],
            },
        ],
    });
    
    // Add output: all funds to relay
    const { address: relay_addr } = bitcoin.payments.p2tr({
        internalPubkey: relayPubkey,
        network
    });
    
    // Calculate total input amount minus fee
    const totalInputAmount = (x + relay_fee) + epsilon;
    const outputAmount = totalInputAmount - maxTxFee;
    
    psbt_rvk_L.addOutput({
        value: outputAmount,
        address: relay_addr
    });
    
    // Sign first input with chanKey2 (key-path)

     const tweakedSigner2 = chanKey2.tweak(
          bitcoin.crypto.taggedHash(
            'TapTweak',
            Buffer.concat([toXOnly(chanKey2.publicKey), script_a_hash]),
          ),
        );


    psbt_rvk_L.signInput(0, tweakedSigner2);
    
    // Sign second input with relayKey (script-path)
    psbt_rvk_L.signInput(1, relayKey);
    
    // Finalize inputs
    psbt_rvk_L.finalizeInput(0); // Key path spending is simple
    
    // For the second input (script path), we need a custom finalizer
    const finalizer_i = (_inputIndex, input) => {
        const witness = [
            input.tapScriptSig[0].signature,
            hat_theta_i_script_2,
            hat_theta_i_witness[hat_theta_i_witness.length - 1]
        ];
        
        return {
            finalScriptWitness: witnessStackToScriptWitness(witness)
        }
    };
    
    psbt_rvk_L.finalizeInput(1, finalizer_i);
    
    // Extract the transaction
    const tx_rvk_L = psbt_rvk_L.extractTransaction();


    // 3. Construct the tx_claim_L tx. 
    const claim_left = {
        output: script_a_leaf1, 
        redeemVersion: 192
    }


    // Get the splicing main output 
    const { output: claim_left_output, witness: claim_left_witness } = bitcoin.payments.p2tr({
        internalPubkey: chanPubkey2,
        scriptTree: scriptTree_a,
        redeem: claim_left,
        network
    });
    
    let psbt_claim_L = new bitcoin.Psbt({ network });
    psbt_claim_L.setLocktime(lockTime_Prcpl);
    
    // Add input: 0-th output from tx_lockPrm (script-path spending)
    psbt_claim_L.addInput({
        hash: tx_lockPrm.getId(),
        index: 0,
        sequence: 0xfffffffe, // Make the transaction's absolute locktime effective.
        witnessUtxo: {
            script: script_a_output,
            value: x + relay_fee
        },
    });

    let claim_left_tapLeafScript = {
        leafVersion: claim_left.redeemVersion,
        script: claim_left.output,
        controlBlock: claim_left_witness[claim_left_witness.length - 1],
    };
    psbt_claim_L.updateInput(0, {
        tapLeafScript: [claim_left_tapLeafScript],
    });
    
    // Add output: all funds to payee
    const { address: payee_claim_addr } = bitcoin.payments.p2tr({
        internalPubkey: payeePubkey,
        network
    });

    // Calculate output amount (minus fee)
    const claimOutputAmount = x + relay_fee - maxTxFee;
    
    psbt_claim_L.addOutput({
        value: claimOutputAmount,
        address: payee_claim_addr
    });

    // Sign the input with chanKey2
    psbt_claim_L.signInput(0, payeeKeyPair);
    psbt_claim_L.setMaximumFeeRate(100_000_000);
    psbt_claim_L.finalizeInput(0);

    const tx_claim_L = psbt_claim_L.extractTransaction();


    
    return {
        tx_lockPrm,
        tx_rvk_L, 
        tx_claim_L
    }; 

}

const { tx_splicing, tx_redeem, tx_slash } = createSplicingTransactions(n);
console.log(`Splicing Transaction vsize with ${n} relay:`, tx_splicing.virtualSize());
console.log(`Redeem Transaction vsize with ${n} relay:`, tx_redeem.virtualSize());
console.log(`Slash Transaction vsize with ${n} relay:`, tx_slash.virtualSize());

const {tx_lockPrm, tx_rvk_L, tx_claim_L} = createLockPrmTxs(tx_splicing, tx_redeem, n);
console.log(`LockPrm Transaction vsize:`,  tx_lockPrm.virtualSize());
console.log(`Left Revoke Transaction vsize:`,  tx_rvk_L.virtualSize());
console.log(`As the right revoke tx is symmetric to the left revoke tx, the vsize of right revoke tx is: `, tx_rvk_L.virtualSize());

console.log(`Claim Transaction vsize:`,  tx_claim_L.virtualSize());


