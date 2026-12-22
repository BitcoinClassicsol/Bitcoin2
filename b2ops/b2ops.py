#!/usr/bin/env python3
"""Bitcoin2 testnet. Generate node configuration and inspect one local node."""

import argparse
import ipaddress
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

CHAIN = 'bitcoin2test'
GENESIS = '0001f52b9ee14263898d27e1c8da33303328d5e429c056c8698b9b13b46192c7'
P2P, RPC = 28433, 28432
READ_ONLY = frozenset(('getblockchaininfo', 'getnetworkinfo', 'getpeerinfo',
                       'getmempoolinfo', 'getindexinfo', 'getblockhash', 'getblock',
                       'getrawtransaction'))


class NodeError(Exception):
    pass


def port(s):
    if not re.fullmatch(r'[0-9]{1,5}', s) or not 1024 <= int(s) <= 65535:
        raise argparse.ArgumentTypeError('Specify an unprivileged port, 1024–65535.')
    return int(s)


def ipv4(s, wildcard=False):
    try:
        ip = ipaddress.IPv4Address(s)
    except ValueError as err:
        raise argparse.ArgumentTypeError('Use a literal IPv4 address.') from err
    if ip.is_multicast or ip.is_reserved or (ip.is_unspecified and not wildcard):
        raise argparse.ArgumentTypeError('Use a unicast IPv4 address.')
    return str(ip)


def peer(s):
    host, sep, number = s.partition(':')
    return f'{ipv4(host)}:{port(number) if sep else P2P}'


def identifier(s):
    if not re.fullmatch('[0-9a-fA-F]{64}', s):
        raise argparse.ArgumentTypeError('Expected 64 hexadecimal characters.')
    return s.lower()


def block_ref(s):
    if re.fullmatch('[0-9]{1,10}', s) and int(s) <= 2147483647:
        return int(s)
    return identifier(s)


def render(args):
    if args.p2p_port == args.rpc_port:
        raise NodeError('P2P and RPC must have distinct ports.')
    if args.peer and len(set(args.peer)) != len(args.peer):
        raise NodeError('Duplicate peer endpoint.')
    outgoing = ['connect=' + p for p in args.peer] if args.peer else ['noconnect=1']
    return '\n'.join([
        '# Bitcoin2 testnet only. RPC is local and cookie-authenticated.',
        f'chain={CHAIN}', 'server=1', 'daemon=0', 'disablewallet=1',
        'nosettings=1', 'txindex=1', 'prune=0', 'rest=0',
        'printtoconsole=1', 'nodebuglogfile=1',
        'listen=1', 'onlynet=ipv4', 'listenonion=0', 'discover=0',
        'dns=0', 'dnsseed=0', 'fixedseeds=0', 'natpmp=0',
        'rpccookieperms=owner', 'rpcallowip=127.0.0.1',
        '', f'[{CHAIN}]', 'rpcbind=127.0.0.1', f'rpcport={args.rpc_port}',
        f'port={args.p2p_port}', f'bind={args.bind}:{args.p2p_port}', *outgoing, ''
    ])


def check_listener(number):
    """Require exactly one IPv4 localhost listener, including across IPv6 tables."""
    seen = []
    for table in ('tcp', 'tcp6'):
        file = Path('/proc/net') / table
        if table == 'tcp6' and not file.exists():
            continue
        for row in file.read_text().splitlines()[1:]:
            columns = row.split()
            ip, hexport = columns[1].split(':')
            if columns[3] == '0A' and int(hexport, 16) == number:
                seen.append((table, bytes.fromhex(ip)))
    loopback = int(ipaddress.IPv4Address('127.0.0.1')).to_bytes(4, sys.byteorder)
    if seen != [('tcp', loopback)]:
        raise NodeError(f'Expected a single 127.0.0.1:{number} RPC listener. Check node startup and bindings.')


class LocalNode:
    def __init__(self, args):
        self.base = args.datadir.expanduser().resolve()
        self.argv = [str(args.bin_dir.expanduser().resolve() / 'bitcoin2-cli'),
                     '-noconf', f'-chain={CHAIN}', f'-datadir={self.base}',
                     '-rpcconnect=127.0.0.1', f'-rpcport={args.rpc_port}', '-rpcclienttimeout=5']
        check_listener(args.rpc_port)
        self.chain = self.call('getblockchaininfo')
        if self.chain.get('chain') != CHAIN or self.call('getblockhash', 0) != GENESIS:
            raise NodeError('Wrong chain or genesis. Stop and verify the binaries, network and data directory.')

    def call(self, method, *args):
        if method not in READ_ONLY:
            raise NodeError('Unsupported operation.')
        result = subprocess.run([*self.argv, method, *map(str, args)], capture_output=True,
                                text=True, stdin=subprocess.DEVNULL, timeout=8, check=False)
        if result.returncode:
            raise NodeError(f'{method} failed. Verify the local node, cookie permissions, index and requested record.')
        if method == 'getblockhash':
            return identifier(result.stdout.strip())
        # Keep monetary amounts exact even when large values are read from RPC.
        return json.loads(result.stdout, parse_float=str)

    def block_hash(self, ref):
        return self.call('getblockhash', ref) if isinstance(ref, int) else ref

    def inspect(self, args):
        cmd = args.command
        if cmd == 'tip':
            return {**self.chain, 'genesis': GENESIS}
        if cmd == 'peers':
            fields = ('addr', 'inbound', 'version', 'subver', 'connection_type',
                      'transport_protocol_type', 'synced_headers', 'synced_blocks', 'pingtime')
            return [{k: p.get(k) for k in fields} for p in self.call('getpeerinfo')]
        if cmd == 'mempool':
            return self.call('getmempoolinfo')
        if cmd == 'block':
            return self.call('getblock', self.block_hash(args.ref), 2 if args.details else 1)
        if cmd == 'tx':
            # Core omits the genesis coinbase from its transaction index.
            if args.txid == self.call('getblock', GENESIS, 1)['tx'][0]:
                return self.call('getblock', GENESIS, 2)['tx'][0]
            return self.call('getrawtransaction', args.txid, 1)
        return self.health(args)

    def health(self, args):
        c = self.chain
        net = self.call('getnetworkinfo')
        peers = [p for p in self.call('getpeerinfo') if p.get('version', 0) > 0]
        hosts = {p['addr'].rsplit(':', 1)[0] for p in peers}
        age = int(time.time()) - c['time']
        free = shutil.disk_usage(self.base).free // 1048576
        index = self.call('getindexinfo', 'txindex').get('txindex', {})
        issues = []
        if not net['networkactive']:
            issues.append('network_inactive')
        if len(peers) < args.min_peers:
            issues.append('insufficient_peers')
        if set(args.expect_peer) - hosts:
            issues.append('expected_peer_missing')
        if free < args.min_free_mib:
            issues.append('low_disk_space')
        if not args.bootstrap:
            if c['blocks'] == 0:
                issues.append('genesis_only')
            if c['initialblockdownload'] or c['headers'] != c['blocks']:
                issues.append('catching_up')
            if age > args.max_tip_age:
                issues.append('stale_tip')
            if age < -300:
                issues.append('tip_in_future')
            if not index.get('synced'):
                issues.append('txindex_not_ready')
        return {'ok': not issues, 'mode': 'bootstrap' if args.bootstrap else 'ready',
                'chain': CHAIN, 'genesis': GENESIS, 'height': c['blocks'], 'headers': c['headers'],
                'tip': c['bestblockhash'], 'tip_age_s': age, 'initial_download': c['initialblockdownload'],
                'indexed': bool(index.get('synced')), 'peers': len(peers), 'free_mib': free,
                'warnings': c.get('warnings', []), 'issues': issues}


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument('--bin-dir', type=Path, default=Path('/usr/local/bin'))
    cli.add_argument('--datadir', type=Path, default=Path.home() / '.bitcoin2')
    cli.add_argument('--rpc-port', type=port, default=RPC, help='Local RPC port. Defaults to 28432.')
    cmds = cli.add_subparsers(dest='command', required=True)
    cfg = cmds.add_parser('config', help='Write bitcoin2.conf to stdout without starting a node.')
    cfg.add_argument('--bind', type=lambda host: ipv4(host, True), default='127.0.0.1',
                     help='IPv4 P2P bind address. Defaults to local only.')
    cfg.add_argument('--p2p-port', type=port, default=P2P)
    mode = cfg.add_mutually_exclusive_group(required=True)
    mode.add_argument('--peer', type=peer, action='append', help='IPv4[:port], repeat for each outbound peer.')
    mode.add_argument('--passive', action='store_true', help='Accept inbound peers only.')
    for cmd in ('tip', 'peers', 'mempool'):
        cmds.add_parser(cmd)
    block = cmds.add_parser('block', help='Show a block by height or hash.')
    block.add_argument('ref', type=block_ref)
    block.add_argument('--details', action='store_true', help='Include decoded transactions.')
    cmds.add_parser('tx', help='Look up a transaction by ID.').add_argument('txid', type=identifier)
    health = cmds.add_parser('health', help='Check network identity, peers, disk, tip and transaction index.')
    health.add_argument('--bootstrap', action='store_true', help='Check identity, networking and disk during initial setup.')
    health.add_argument('--min-peers', type=int, default=1)
    health.add_argument('--expect-peer', type=ipv4, action='append', default=[])
    health.add_argument('--max-tip-age', type=int, default=3600, help='Seconds since the tip timestamp.')
    health.add_argument('--min-free-mib', type=int, default=1024)
    args = cli.parse_args()
    if args.command == 'health' and min(args.min_peers, args.min_free_mib, args.max_tip_age) < 0:
        cli.error('Thresholds must be nonnegative.')
    try:
        if args.command == 'config':
            print(render(args), end='')
            return 0
        result = LocalNode(args).inspect(args)
        monitoring = args.command == 'health'
        print(json.dumps(result, indent=None if monitoring else 2, ensure_ascii=True))
        return 1 if monitoring and not result['ok'] else 0
    except (OSError, subprocess.TimeoutExpired, NodeError, argparse.ArgumentTypeError,
            ValueError, IndexError, KeyError, TypeError, AttributeError) as error:
        msg = str(error) if isinstance(error, (NodeError, OSError)) else 'Unexpected CLI response or timeout.'
        print(json.dumps({'ok': False, 'error': msg}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
