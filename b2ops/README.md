# Bitcoin2 testnet operator kit

Run two independent Bitcoin2 test nodes, verify their identities and query their local ledgers. This kit contains templates and tests. It provisions no servers, starts no miners and publishes no RPC or explorer service. Test coins have no intended monetary value. Never send BTC to this network.

| Setting | Value |
|---|---|
| Network | `bitcoin2test` |
| Genesis hash | `0001f52b9ee14263898d27e1c8da33303328d5e429c056c8698b9b13b46192c7` |
| Address prefix | `tbtwo` |
| P2P | TCP 28433 on the selected IPv4 interface |
| RPC | TCP 28432 on `127.0.0.1`, per-node owner-only cookie |
| Interactive data | `~/.bitcoin2/bitcoin2test/` under the base `~/.bitcoin2` |
| Service data | `/var/lib/bitcoin2/bitcoin2test/` |
| Service configuration | `/etc/bitcoin2/bitcoin2.conf` |

Use the matching Bitcoin2 binaries. The upstream Bitcoin client and other network profiles cannot join this chain. You need Linux with procfs, Python 3.10+ and the fork's `bitcoin2d` and `bitcoin2-cli`. The service templates target systemd on a modern distribution such as Debian 13. The scripts use only the Python standard library.

## Local verification

Run these commands from this directory in a writable checkout. The executable directory may be supplied as an absolute path.

```sh
python3 -IB test_ops.py -v
python3 -I smoke.py --bin-dir ../build/bin
```

The first command runs offline configuration, monitoring, invalid input and identity checks. Where available, `systemd-analyze` parses copies of all three units using a stand-in executable. The second command uses the real fork binaries. It starts two isolated, wallet-disabled nodes on four temporary loopback ports, checks the genesis block, a P2P handshake, the explorer and both health modes, then stops the processes and removes the disposable data. It does not modify host services. A successful test establishes local interoperability only.

To run a single interactive listener with the supplied loopback-only sample, use a **fresh** data directory. Keep the terminal open. Stop it with Ctrl+C.

```sh
BIN="$(realpath ../build/bin)"
DATA="$(mktemp -d)"
echo "$DATA"
"$BIN/bitcoin2d" -chain=bitcoin2test -datadir="$DATA" -conf="$PWD/bitcoin2.conf"
```

In a second terminal from this directory set `DATA` to the printed path, then run the following commands.

```sh
python3 -I b2ops.py --bin-dir ../build/bin --datadir "$DATA" tip
python3 -I b2ops.py --bin-dir ../build/bin --datadir "$DATA" block 0 --details
python3 -I b2ops.py --bin-dir ../build/bin --datadir "$DATA" health --bootstrap --min-peers 0
```

## Two hosts

Use two machines you control, each with an independent data directory, synchronized time, persistent storage and its own Unix service account. Prefer a private network or VPN. Host A accepts incoming connections. Host B maintains an outbound connection to A, so it can reconnect after either machine restarts. Both hosts can listen on TCP 28433. With this topology, inbound traffic on B is optional.

1. Before starting either node, restrict the cloud security group and host firewall. Permit TCP 28433 to A from B's address. For a public test peer, deliberately permit TCP 28433 from the intended participants. Keep RPC, metrics and other application ports closed. Keep administration on a separate trusted path. Do not forward TCP 28432 or put an HTTP proxy in front of it. Outbound `connect` entries constrain dialing only. Inbound access is controlled by the firewall.
2. Verify that both binaries are the same reviewed Bitcoin2 release on each host. Check the supplied release checksums where available. Run the local tests first. From this directory on each fresh host, set `BIN` to the absolute directory containing the executables. Run the account command only for a new service account. The unit creates and manages the state directory.

```sh
sudo useradd --system --user-group --home-dir /var/lib/bitcoin2 --no-create-home --shell /usr/sbin/nologin bitcoin2
sudo install -d -o root -g bitcoin2 -m 0750 /etc/bitcoin2
sudo install -o root -g root -m 0755 "$BIN/bitcoin2d" "$BIN/bitcoin2-cli" /usr/local/bin/
sudo install -o root -g root -m 0755 b2ops.py /usr/local/bin/b2ops
sudo install -o root -g root -m 0644 systemd/bitcoin2test.service systemd/bitcoin2health.service systemd/bitcoin2health.timer /etc/systemd/system/
sudo systemd-analyze verify /etc/systemd/system/bitcoin2test.service /etc/systemd/system/bitcoin2health.service /etc/systemd/system/bitcoin2health.timer
```

3. Generate the configuration on each host. Substitute real IPv4 addresses assigned to your machines for the documentation addresses below. Bind to a local interface address even when public traffic arrives through NAT. For an explicitly public listener, `--bind 0.0.0.0` selects all local IPv4 interfaces. This only changes the P2P listener. Without `--bind`, P2P stays on localhost. The generator accepts repeated `--peer IP[:port]` arguments or an explicit `--passive` role. Use actual reachable IPs rather than hostnames.

**On host A**

```sh
/usr/local/bin/b2ops config --bind 192.0.2.10 --passive > host.conf
```

**On host B**

```sh
/usr/local/bin/b2ops config --bind 192.0.2.11 --peer 192.0.2.10 > host.conf
```

4. On each host, review `host.conf` before installing. Check the bind IP, remote peer and exact port numbers. Keep the configuration outside the writable state directory. Start A first, then B.

```sh
cat host.conf
sudo install -o root -g bitcoin2 -m 0640 host.conf /etc/bitcoin2/bitcoin2.conf
sudo systemctl daemon-reload
sudo systemctl enable --now bitcoin2test.service
sudo systemctl status bitcoin2test.service --no-pager
sudo ss -lntp '( sport = :28432 or sport = :28433 )'
```

5. Require RPC on `127.0.0.1:28432` only, and the P2P listener on the chosen IP at port 28433. If RPC is exposed anywhere else, stop the node and correct the configuration before proceeding. Let the handshake complete. On both hosts define the following command in the operator's shell.

```sh
bitcoin2_inspect() {
    sudo -u bitcoin2 /usr/bin/python3 -I /usr/local/bin/b2ops --datadir /var/lib/bitcoin2 "$@"
}
bitcoin2_inspect peers
bitcoin2_inspect health --bootstrap
bitcoin2_inspect block 0
```

6. On B, run `bitcoin2_inspect health --bootstrap --expect-peer 192.0.2.10` using A's actual reachable IP. On A, pass the IP observed for B. With NAT this can differ from B's local interface. Check that A sees an inbound peer, B sees an outbound peer and both report the genesis hash above. Compare the same block height across hosts again after a block arrives.
7. A peer handshake alone produces no blocks. Testnet miners must independently produce valid blocks. For a private pair, see [Optional test block production](MINING.md). The normal health check deliberately fails on a genesis-only chain. Once blocks are arriving and both indexes are ready, enable the local health timer on each host.

```sh
bitcoin2_inspect health
sudo systemctl enable --now bitcoin2health.timer
sudo systemctl list-timers bitcoin2health.timer --no-pager
sudo journalctl -u bitcoin2health.service -n 15 --no-pager
```

## Local explorer

Use the shell function above on the node. All results are JSON. A decimal quantity in an RPC object is printed as a string to avoid rounding. Use `bitcoin2_inspect block HEIGHT` or `bitcoin2_inspect block HASH` with a valid height or 64-digit hexadecimal hash. Add `--details` to decode all transactions in that block. Use `bitcoin2_inspect tx TXID` with a transaction ID from the block listing.

```sh
bitcoin2_inspect tip
bitcoin2_inspect block 0 --details
bitcoin2_inspect mempool
bitcoin2_inspect peers
```

This tool starts no web server. It only calls a fixed list of read methods via the local CLI. It ignores CLI configuration files and checks both the listener and genesis hash. The underlying cookie permits privileged RPC calls. Keep the node account, state directory and cookie private. Do not grant users blanket sudo permission for the Python interpreter or for this tool. Use trusted, reviewed binaries and operator accounts only.

## Monitoring and recovery

- `health` checks network identity, a live peer handshake, disk space, header synchronization, the initial download flag, a non-genesis block, index readiness and the latest block timestamp. The default thresholds are one peer, 1024 MiB free and a tip age of 3600 seconds. Adjust these operational thresholds for the expected test cadence and storage growth. A timestamp over five minutes ahead also signals a clock or block-time issue. Compare the same height and hash on an independent host when diagnosing divergence.
- `health --bootstrap` checks identity, active networking, peer count and disk only. Use `--expect-peer` repeatedly for specific IPs. A green bootstrap result does not attest to block production or synchronization. Exit status 0 means the requested checks passed, 1 means a failed threshold, and 2 means a CLI, input or identity error.
- The timer records the check locally in the journal. Connect an existing alert system to nonzero exits and missing check runs if required. There is no off-host alert delivery. Tune the command using `sudo systemctl edit bitcoin2health.service` with a `[Service]` section, an empty `ExecStart=` and then the replacement `ExecStart=/usr/bin/python3 -I /usr/local/bin/b2ops --datadir /var/lib/bitcoin2 health --max-tip-age 7200 --min-free-mib 4096`.
- **No peers.** Check the journal with `sudo journalctl -u bitcoin2test.service -n 100 --no-pager`, then review port 28433, NAT, the firewall and the `connect` entry on B. Two passive nodes cannot initiate a connection. Check both nodes use the same testnet build. Do not add upstream Bitcoin peers.
- **Stale tip.** Check for actual mining activity, correct clock synchronization, free disk space and the peer's height. For a mismatch, stop relying on results, check genesis and compare the same height after synchronization. Do not erase or overwrite the data to mask a fork.
- **RPC or explorer unavailable.** Confirm the unit is active, the listener is local, the operator uses the correct state directory and the cookie is owned by the service account. A restarting node may need time for the transaction index. Avoid changing cookie permissions.
- **Upgrade or rollback.** Save the previous verified binaries and configuration. Stop the timer and then the daemon on B. Wait for a clean shutdown before taking a consistent offline snapshot. Keep snapshots private. Install the compatible new build, start B and repeat the checks. Repeat on A only after B passes. If a release changes the data format, restore its matching snapshot and binaries together. Never point an incompatible binary at live state. Changing chain identity requires a separate empty base directory.
- **Decommission.** Disable the monitor and node with `sudo systemctl disable --now bitcoin2health.timer bitcoin2test.service`. Close the P2P firewall rule. Preserve the state directory until the operator has verified backups and retention requirements.

## References

The fork's own `-help` output and local RPC `help` are authoritative for its network-specific options. The upstream [RPC interface guide](https://github.com/bitcoin/bitcoin/blob/v32.1/doc/JSON-RPC-interface.md) explains cookie and remote-access risks. The [systemd execution manual](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html) covers state directory handling and service isolation.
