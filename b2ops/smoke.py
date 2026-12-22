#!/usr/bin/env python3
"""Run the Bitcoin2 testnet node pair on localhost with throwaway data."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
OPS = [sys.executable, '-I', str(HERE / 'b2ops.py')]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def free_ports():
    with ExitStack() as stack:
        ports = []
        for _ in range(4):
            sock = stack.enter_context(socket.socket())
            sock.bind(('127.0.0.1', 0))
            ports.append(sock.getsockname()[1])
        return ports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bin-dir', type=Path, required=True)
    parser.add_argument('--test-producer', action='store_true', help='Produce two disposable testnet blocks.')
    opts = parser.parse_args()
    bins = opts.bin_dir.expanduser().resolve()
    for name in ['bitcoin2d', 'bitcoin2-cli']:
        require((bins / name).is_file(), f'Missing {bins / name}')
    daemon = bins / 'bitcoin2d'
    a, b, ra, rb = free_ports()
    with tempfile.TemporaryDirectory(prefix='smoke-', dir=HERE) as directory:
        root = Path(directory)
        processes, calls = [], []
        try:
            for label, p2p, rpc, mode in [('A', a, ra, ['--passive']),
                                          ('B', b, rb, ['--peer', f'127.0.0.1:{a}'])]:
                data = root / label
                data.mkdir(mode=0o700)
                conf = root / (label + '.conf')
                cfg = [*OPS, '--rpc-port', str(rpc), 'config', '--p2p-port', str(p2p), *mode]
                conf.write_text(subprocess.check_output(cfg, text=True))
                require(f'bind=127.0.0.1:{p2p}\n' in conf.read_text(), 'Refusing non-local P2P')
                with (root / (label + '.log')).open('wb') as log:
                    process = subprocess.Popen([daemon, '-chain=bitcoin2test', f'-datadir={data}',
                                              f'-conf={conf}', '-daemon=0', '-disablewallet',
                                              '-nosettings', '-rpcbind=127.0.0.1', '-rpcallowip=127.0.0.1',
                                              f'-rpcport={rpc}'], cwd=root, stdout=log, stderr=subprocess.STDOUT)
                processes.append(process)
                calls.append([*OPS, '--datadir', str(data), '--rpc-port', str(rpc), '--bin-dir', str(bins)])
            deadline = time.monotonic() + 75
            while True:
                require(all(p.poll() is None for p in processes), 'A node exited early.')
                ready = [subprocess.run([*call, 'health', '--bootstrap', '--min-free-mib', '0',
                                         '--expect-peer', '127.0.0.1'], capture_output=True, text=True,
                                         timeout=55) for call in calls]
                if all(r.returncode == 0 for r in ready):
                    break
                if time.monotonic() >= deadline:
                    raise RuntimeError('Peer readiness timeout. ' + str([r.stdout + r.stderr for r in ready]))
                time.sleep(1)
            data = [json.loads(r.stdout) for r in ready]
            require(data[0]['tip'] == data[1]['tip'] == data[0]['genesis'], 'Genesis disagreement')
            for call in calls:
                def inspect(*args):
                    return json.loads(subprocess.check_output([*call, *args], timeout=40))
                tip = inspect('tip')
                block = inspect('block', '0')
                require(tip['chain'] == 'bitcoin2test' and block['hash'] == tip['genesis'], 'Wrong chain')
                require(inspect('block', tip['genesis'], '--details')['tx'][0]['txid'] == block['tx'][0],
                        'Block content mismatch')
                require(inspect('tx', block['tx'][0])['txid'] == block['tx'][0], 'Coinbase mismatch')
                require(inspect('mempool')['size'] == 0, 'Expected empty mempool')
                require(any(p['version'] > 0 for p in inspect('peers')), 'Peer handshake missing')
                reg = subprocess.run([*call, 'health'], text=True, capture_output=True, timeout=55)
                require(reg.returncode == 1 and 'genesis_only' in json.loads(reg.stdout)['issues'],
                        'A genesis-only chain should fail readiness.')
            print('PASS  Two local nodes, loopback RPC, matching Bitcoin2 genesis, P2P handshake, '
                  'explorer and both health modes.')
            if opts.test_producer:
                command = [sys.executable, '-IB', str(HERE / 'produce.py'), *calls[0][3:],
                           '--blocks', '2', '--interval', '1', '--expect-peer']
                denied = subprocess.run([*command, '192.0.2.10'], capture_output=True, timeout=30)
                require(denied.returncode == 1 and b'expected_peer_missing' in denied.stderr,
                        'Wrong peer was not rejected')
                out = subprocess.check_output([*command, '127.0.0.1'], text=True, timeout=45)
                blocks = [json.loads(row) for row in out.splitlines()]
                require([r['height'] for r in blocks] == [1, 2], 'Unexpected block count')
                for endpoint in calls:
                    deadline = time.monotonic() + 30
                    while True:
                        status = subprocess.run([*endpoint, 'health', '--min-free-mib', '0'],
                                                text=True, capture_output=True, timeout=55)
                        if status.returncode == 0 and json.loads(status.stdout)['tip'] == blocks[-1]['hash']:
                            break
                        require(time.monotonic() < deadline, 'Peer failed to reach ready state')
                        time.sleep(0.5)
                    for row in blocks:
                        raw = subprocess.check_output([*endpoint, 'block', str(row['height']), '--details'],
                                                      text=True, timeout=30)
                        decoded = json.loads(raw)
                        require(decoded['hash'] == row['hash'], 'Peer block mismatch')
                        reward = decoded['tx'][0]['vout'][0]
                        require(reward['scriptPubKey']['hex'] == '6a', 'Unexpected reward destination')
                print('PASS  Wrong peer refused. Two OP_RETURN blocks matched on both nodes, ready at height 2.')
        except Exception:
            for log in root.glob('*.log'):
                print(log.name, log.read_text(errors='replace')[-1800:], file=sys.stderr)
            raise
        finally:
            for proc in processes:
                if proc.poll() is None:
                    proc.terminate()
            for proc in processes:
                try:
                    proc.wait(timeout=35)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        require(all(p.returncode == 0 for p in processes), 'A temporary daemon failed to exit cleanly.')


if __name__ == '__main__':
    main()
