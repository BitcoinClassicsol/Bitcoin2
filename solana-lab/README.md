# Bitcoin2 to Solana local test

**Local tests only. All amounts have no monetary value.** The Solana leg executes SPL token instructions in a fresh in-memory LiteSVM. The default test models Bitcoin2 with synthetic UTXOs. An optional second test runs a private Bitcoin2 testnet node and makes actual local test transactions. The relay is test code in both cases. Nothing is deployed to a public network.

## Run

Use Node.js 24 and npm on Linux x64 with glibc, the platform used for verification. LiteSVM also publishes binaries for some other Linux and macOS platforms. On Windows, use a Linux environment such as WSL with a supported architecture.

From `project/solana-lab`, install the pinned development dependencies once. Installation normally uses npm's registry. The default tests run offline.

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm test
```

No external RPC endpoint, wallet, credentials, private keys or deposits are required. LiteSVM signers stay in memory and a simulated airdrop covers transaction fees and account rent.

To also compare the pinned testnet identity to a local Bitcoin2 checkout, set the optional environment variable below or adjust the path to your copy.

```sh
BITCOIN2_TEST_GENESIS=../bitcoin2/genesis.json npm test
```

## Optional Bitcoin2 node integration

Build the project's `bitcoin2d` and `bitcoin2-cli` binaries with wallet support in `project/build/bin`. Run the following from `project/solana-lab`. A different binary directory may be passed with `npm run test:native -- /path/to/bin`.

```sh
npm run test:native
```

This launches one temporary `-chain=bitcoin2test` node with peer networking disabled. RPC uses the loopback interface and a fresh authentication cookie. The test checks the genesis, zero peers and an empty chain before creating its own disposable owner and escrow wallets. Native wallet files exist only inside a private temporary directory, which the script removes on normal completion and handled failures. Forcibly terminating the process or machine may leave temporary files behind.

The owner mines 101 local blocks, then sends 1.25 test BTC2 to a fresh operator-controlled escrow address and 0.001 test BTC2 to a separate fee address. The harness rejects the deposit at one confirmation. At three confirmations, it checks the active block, output address, value and unspent status. LiteSVM then executes a checked mint, transfer and burn of 125,000,000 base units. The harness checks the successful burn and zero supply, waits a simulated three slots and checks the escrow output again. Finally the escrow wallet returns the full 1.25 test BTC2 to a fresh owner address. The test verifies three confirmations, the returned amount, the exact input outpoint spent, chain integrity and zero peers.

**The operator controls both wallets and the mint authority.** The escrow is an ordinary spendable wallet address. No on-chain condition prevents the operator from releasing the funds early or issuing extra tokens. The script trusts its own local node and emulator. It has no independent interchain verification, durable replay journal or atomic settlement guarantee. There is no connection to a Solana cluster.

## What the default tests check

1. The fixture uses the Bitcoin2 testnet genesis from the fork's `bitcoin2/genesis.json` and eight decimal places. All accounting uses integer base units.
2. A fictional input of 500,000,000 units creates a lock of 125,000,000 units and a change output. A test-only commitment binds the lock to a particular ephemeral mint, receiving token account and return label. A synthetic block anchor and a three-confirmation gate reject altered, orphaned and premature proofs.
3. A local mint and two associated token accounts are created with the System Program and SPL Token Program. The relay issues 1.25 test tokens via `MintToChecked`, moves them to the second holder via `TransferChecked` and redeems the entire balance via `BurnChecked`. The harness reads the actual token accounts and mint supply after each stage. It tests rejected transfers with incorrect decimals or insufficient balances and rejects a burn from an empty account.
4. The relay records only successful burns with matching observed balance and supply reductions. After three simulated slots, a matching receipt releases one modeled output. Wrong receipts and duplicate claims fail. The final SPL supply and locked balance are both zero. The original 500,000,000 native test units remain accounted for.
5. A separate two-transaction sample in `testnet-inclusion.json` comes from the local Bitcoin2 testnet snapshot at height 102. The test recomputes the reported Merkle root from both transaction IDs in internal byte order. The snapshot shows only one confirmation for that payment. Its amount is descriptive metadata. This check cannot establish a payment amount, locking script, valid block header, proof of work or finality. It grants no minting or release rights.

## Limits

- The default tests create no Bitcoin2 transaction, address, custody script or real block. Their virtual output labels are deliberately unusable on a network. Only the optional integration uses native testnet wallets.
- The local test harness controls the mint authority, synthetic anchor and burn-receipt map. The SPL Token Program enforces token instructions. It does not verify Bitcoin2 history or authorize cross-chain releases.
- Replay prevention is process-local. There is one lock and one full redemption. There is no durable state, crash recovery, relayer quorum, independent light client, reorg recovery after minting, live liquidity or fee accounting.
- The three-confirmation and three-slot thresholds exercise code paths only. Advancing an emulator clock does not demonstrate Solana consensus or finalized commitment.
- The test supplies no production deployment path. Never send funds or keys to it.

## References

- [LiteSVM](https://litesvm.github.io/litesvm/)
- [Solana token minting](https://solana.com/developers/docs/tokens/basics/mint-tokens), [checked transfers](https://solana.com/developers/docs/tokens/basics/transfer-tokens) and [burning](https://solana.com/developers/docs/tokens/basics/burn-tokens)
- [Bitcoin transaction ordering and Merkle roots](https://developer.bitcoin.org/reference/block_chain.html#merkle-trees)
