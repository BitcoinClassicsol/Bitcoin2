# Bitcoin Classic · Development release 0.1

[www.bitcoinclassicetchy.fun](https://www.bitcoinclassicetchy.fun/) · [Network status](https://www.bitcoinclassicetchy.fun/network-tests) · [Etchy Launchpad](https://www.bitcoinclassicetchy.fun/classic/etchy)

Bitcoin Classic is an independent test blockchain built from Bitcoin Core 32.1. Its goal is faster payments across networks. These builds establish two distinct local networks. Neither can send BTC, trade real assets or operate a public bridge. Use fresh test wallets and unique data directories. Bitcoin Classic test coins have no monetary value. Mainnet is disabled.

[Explore the recorded test blocks](https://www.bitcoinclassicetchy.fun/devnet) · [Two-server setup](b2ops/README.md) · [Desktop guide](windows/README.md) · [Solana experiments](solana-lab/README.md)

[Try the launchpad](https://www.bitcoinclassicetchy.fun/classic/launch) · [Read the guide](https://www.bitcoinclassicetchy.fun/docs/classic) · [Check the test transactions](https://www.bitcoinclassicetchy.fun/classic/proof) · [Get the lab source](https://www.bitcoinclassicetchy.fun/Bitcoin-Classic-Lab.zip)

The Classic demo uses test balances for launches, swaps and transfers in a single browser tab. In a separate local test, one operator locked a test Rune on Bitcoin regtest, released Bitcoin Classic on the local devnet and reversed the transfer after trading. Classic transactions commit to the application history. The application tracks token balances and pool rules. The recording cannot establish public reserves or mainnet settlement.

The Etchy Launchpad offers links to Etchy’s Bridge and Zero modes. Etchy handles its own wallet approvals and fees. Bitcoin Classic’s private testnet does not settle Etchy launches.

## Start here

Use a Linux machine with a recent C++ compiler, such as Debian 13 x86-64. Run these commands from the directory containing this guide. For a full source checkout, skip the source preparation step. The compact kit fetches the official release, verifies the SHA-256 digest, applies the patch in a fresh folder and checks both genesis records. An optional first argument supplies the local tarball instead of downloading it.

```sh
sudo apt-get update
sudo apt-get install build-essential cmake ninja-build python3 libboost-dev libsqlite3-dev curl patch
if [ -f prepare-source.sh ]; then
  sh prepare-source.sh && cd Bitcoin2 || exit 1
fi
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DBUILD_TESTS=OFF -DENABLE_IPC=OFF -DBUILD_BITCOIN_BIN=OFF \
  -DENABLE_WALLET=ON -DBUILD_WALLET_TOOL=ON -DWITH_EMBEDDED_ASMAP=OFF \
  -DINSTALL_MAN=OFF -DBUILD_GUI=OFF
cmake --build build --target bitcoind bitcoin-cli bitcoin-wallet -j 4
build/bin/bitcoin2d -version
```

The three CMake targets retain their upstream names. Their outputs are `build/bin/bitcoin2d`, `build/bin/bitcoin2-cli` and `build/bin/bitcoin2-wallet`. For a small machine, reduce the parallel job count. Do not install upstream Bitcoin executables as substitutes.

## Validate a build

```sh
python3 bitcoin2/genesis.py | diff -u bitcoin2/genesis.json -
python3 bitcoin2/check_network.py --bin-dir build/bin --chain bitcoin2dev
python3 bitcoin2/check_network.py --bin-dir build/bin --chain bitcoin2test
python3 bitcoin2/retarget.py --bin-dir build/bin
python3 -IB b2ops/test_ops.py -v
python3 -IB b2ops/smoke.py --bin-dir build/bin --test-producer
```

Both wallet checks start two temporary localhost nodes. They verify genesis and network identity, create separate wallets, mature a reward of 5 Bitcoin Classic, relay a payment of 1.25 Bitcoin Classic through the mempool, confirm it in block 102 and compare both tips. The check also rejects upstream chain flags. Append `--snapshot run.json` to either check to export a block index with test transaction IDs. The website presents snapshots from one run. Each run has fresh wallets and different transaction IDs.

The independent difficulty check generates 1,441 local testnet blocks on a disposable chain. It compares the target at height 1,440 to an integer calculation and verifies the ledger. The operator smoke test produces two blocks without spending keys. Run tests one at a time, with TCP 29831 available for the difficulty check.

## Run an isolated wallet

Keep the data path private. The following example creates an unencrypted, disposable devnet wallet, mines test rewards, and stops the daemon. Keep the printed directory to reopen the wallet later. Do not reuse keys from any other network.

```sh
DATA=$(mktemp -d)
echo "$DATA"
BIN="$PWD/build/bin"
"$BIN/bitcoin2d" -datadir="$DATA" -chain=bitcoin2dev -noconf -listen=0 -connect=0 -dnsseed=0 -fixedseeds=0 -discover=0 -fallbackfee=0.0002 -daemonwait
bitcoin2_dev() {
  "$BIN/bitcoin2-cli" -datadir="$DATA" -chain=bitcoin2dev -noconf "$@"
}
bitcoin2_dev getblockhash 0
bitcoin2_dev createwallet demo
ADDR=$(bitcoin2_dev -rpcwallet=demo getnewaddress)
bitcoin2_dev generatetoaddress 101 "$ADDR"
bitcoin2_dev -rpcwallet=demo getbalances
bitcoin2_dev stop
```

## Network settings

| Parameter | Local devnet | Private testnet |
| --- | --- | --- |
| Chain argument | `bitcoin2dev` (default) | `bitcoin2test` |
| P2P port | 28444 | 28433 |
| RPC port | 28443 | 28432 |
| Message start, hex | b2 ec d2 76 | b2 ec d2 74 |
| Witness addresses begin with | dbtwo1 | tbtwo1 |
| Proof of work | Fixed, on demand | Retarget every 1,440 blocks |
| Initial subsidy | 5 Bitcoin Classic | 5 Bitcoin Classic |
| Subsidy halving | 2,100,000 blocks | 2,100,000 blocks |
| Target spacing | 60 seconds | 60 seconds |

These are provisional engineering choices. A block target does not guarantee a confirmation time. A test consensus configuration does not establish a production supply policy. The proof-of-work difficulty starts deliberately low. The genesis output cannot fund a wallet. See [genesis.json](bitcoin2/genesis.json) and the consensus definitions in `src/kernel/chainparams.cpp`. Both profiles omit upstream peers and checkpoints and use the `Bitcoin2` data root and configuration file `bitcoin2.conf`.

## Hosts and applications

- Start with [the two-host runbook](b2ops/README.md). It covers firewall rules, separate accounts, private RPC, service startup, health checks, local block and transaction lookups, and rollback. The default server profiles disable wallets. Use [optional private mining](b2ops/MINING.md) for a finite batch of test blocks. The default services never mine.
- The [Windows companion](windows/README.md) operates a disposable local devnet. Its unsigned executable and the cross-compiled daemon still require native Windows testing. The source release contains no prebuilt executables.
- The [Solana lab](solana-lab/README.md) tests token operations in a local emulator. No live bridge contracts, tokens or deposit addresses exist. The live website's [route comparison](https://www.bitcoinclassicetchy.fun/bridge) uses third-party estimates for assets on other networks. Bitcoin Classic test coins are excluded.
- The local explorer queries a running node. The website displays test records. For a public explorer, build a separate read-only indexer with data validation, reorg handling and monitoring. Keep authenticated node RPC private.

## Scope and provenance

This is an experimental fork. Inherited documentation, Qt, other optional binaries and upstream tests still refer to Bitcoin. Use the three documented node targets. The upstream test suite has not been ported or certified. The custom tests cover specific paths and provide no independent security review.

Before a public testnet, review the code and operating model, bring up the two peers privately, test recovery and synchronization, arrange miners and an explorer feed, and publish the reviewed peer list. Before mainnet, separately define production genesis and identity, economics, difficulty and activation rules. Review adversarial and load tests, release signing, wallet recovery, replay protection and incident response. A production bridge additionally needs an independently reviewed trust model, reorganization handling, verified reserves and durable redemption controls.

The [upstream source](https://bitcoincore.org/bin/bitcoin-core-32.1/bitcoin-32.1.tar.gz) has SHA-256 `a5f2f61e32cf7f790641c9ec306a3c88ca7b5a556946956b1f35ffd7e27813f9`. The digest was checked against the published list. Release signatures were not independently authenticated. The included patch describes the fork's changes to CMake and C++ source. Added tools live alongside it. Upstream GitHub automation is omitted. See [COPYING](COPYING) for the MIT license and retained attribution. The Bitcoin Core project does not operate this network.
