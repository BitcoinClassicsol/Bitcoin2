# Optional test block production

Use this only on your isolated Bitcoin2 testnet pair. No service or timer starts it. The separate `produce.py` command explicitly requests one finite batch on a single node. The explorer remains read-only.

The reward output uses `raw(6a)`, a single OP_RETURN instruction. This makes the subsidy and collected fees unspendable. No keys, addresses or wallets are needed. These blocks can confirm eligible pending test transactions, but they cannot fund a faucet. Only use this on the intended private test chain.

## Disposable test

From the operator kit directory, point to the reviewed fork binaries.

```sh
python3 -IB smoke.py --bin-dir ../build/bin --test-producer
```

The test launches two temporary localhost nodes. It verifies refusal of an unexpected peer, produces two blocks at a one-second interval, compares their hashes and reward scripts on both nodes, checks readiness and removes its temporary data. The ordinary smoke test never requests a block.

## Run one batch on host B

First complete steps 1–6 of the [two-host runbook](README.md). Keep both nodes isolated from other participants. Use the `bitcoin2_inspect` shell function on each host to compare heights and tip hashes. Check the peer addresses before proceeding. A peer's IP and client name are operational checks, not authentication.

On B only, install the two scripts together in a root-owned directory. From the operator kit directory run the following.

```sh
sudo install -d -o root -g root -m 0755 /usr/local/libexec/bitcoin2
sudo install -o root -g root -m 0644 b2ops.py produce.py /usr/local/libexec/bitcoin2/
```

Replace the documentation IP below with A's actual peer IP as shown by B. This command produces up to five test blocks. The first attempt is immediate and each subsequent attempt waits 60 seconds.

```sh
sudo -u bitcoin2 /usr/bin/python3 -IB /usr/local/libexec/bitcoin2/produce.py \
    --datadir /var/lib/bitcoin2 --expect-peer 192.0.2.10 --blocks 5
```

- `--blocks` is mandatory and accepts 1–120. `--interval` accepts 1–3600 seconds and defaults to 60. Use shorter intervals only for disposable runs. Pacing a local command does not guarantee a network confirmation time.
- Each attempt checks the local listener, chain name, pinned genesis, active networking, requested peer, disk headroom and matching header and block height. It permits a genesis-only tip to bootstrap the pair. The producer requests a single block with a one-million-try limit and verifies it on the local active chain.
- Each accepted block prints one JSON line. Run `bitcoin2_inspect health` on **both** hosts, compare their final tip hashes against that line, and inspect the same height on each host with `bitcoin2_inspect block HEIGHT --details`. After synchronization proceed to the monitoring step of the main runbook.
- Use only one producer. Ctrl+C stops future requests. A request already sent can still complete. If interrupted, the process exits unsuccessfully, or a peer falls behind, compare both tips and inspect the logs before requesting any remaining blocks. A finished batch does not continue mining.
