#!/usr/bin/env python3
"""Explicit, finite, wallet-free Bitcoin2 testnet block production."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from b2ops import CHAIN, RPC, LocalNode, NodeError, identifier, ipv4, port


def produce(args):
    for attempt in range(args.blocks):
        if attempt:
            time.sleep(args.interval)
        node = LocalNode(args)  # Recheck loopback, chain and exact genesis every time.
        report = node.health(args)
        if not report['ok'] or report['headers'] != report['height']:
            raise NodeError('Peer, disk or sync check failed. ' + json.dumps(report))
        peers = node.call('getpeerinfo')
        if not any(p['addr'].rsplit(':', 1)[0] == args.expect_peer[0] and p['version'] > 0
                   and 'Bitcoin2' in p['subver'] for p in peers):
            raise NodeError('Expected a connected Bitcoin2 peer at the specified IP.')
        # Keep the explorer read-only. This separate command has one fixed write operation.
        result = subprocess.run([*node.argv, 'generatetodescriptor', '1', 'raw(6a)', '1000000'],
                                capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=10)
        if result.returncode:
            raise NodeError('Generation RPC failed. Check the node log and tip before retrying.')
        hashes = json.loads(result.stdout)
        if not isinstance(hashes, list) or len(hashes) != 1:
            raise NodeError('No block returned within the fixed attempt budget.')
        block_hash = identifier(hashes[0])
        block = node.call('getblock', block_hash, 1)
        if block['previousblockhash'] != report['tip'] or node.call('getblockhash', block['height']) != block_hash:
            raise NodeError('The active chain changed during production. Inspect both nodes before retrying.')
        print(json.dumps({'chain': CHAIN, 'height': block['height'], 'hash': block_hash,
                          'transactions': block['nTx']}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--bin-dir', type=Path, default=Path('/usr/local/bin'))
    parser.add_argument('--datadir', type=Path, default=Path.home() / '.bitcoin2')
    parser.add_argument('--rpc-port', type=port, default=RPC)
    parser.add_argument('--expect-peer', type=ipv4, required=True, nargs=1)
    parser.add_argument('--blocks', type=int, required=True, help='Explicit batch of 1–120 blocks.')
    parser.add_argument('--interval', type=int, default=60, help='Seconds between blocks, 1–3600.')
    parser.set_defaults(bootstrap=True, min_peers=1, min_free_mib=128)
    args = parser.parse_args()
    if not (1 <= args.blocks <= 120 and 1 <= args.interval <= 3600):
        parser.error('Use 1–120 blocks and an interval of 1–3600 seconds.')
    try:
        lock = os.open(args.datadir.expanduser() / CHAIN, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            produce(args)
        finally:
            os.close(lock)
    except (OSError, NodeError, ValueError, KeyError, TypeError, argparse.ArgumentTypeError,
            subprocess.TimeoutExpired, KeyboardInterrupt) as error:
        print('Stopped. Check both tips before restarting.', error, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
