#!/usr/bin/env python3
"""Offline behavior checks. No daemon registration or third-party modules."""

import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / 'b2ops.py'
spec = importlib.util.spec_from_file_location('b2ops', SCRIPT)
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)


def config(*args):
    return subprocess.run([sys.executable, '-I', str(SCRIPT), *args], text=True,
                          capture_output=True, check=False, timeout=5)


def options(**extra):
    values = dict(bin_dir=ROOT, datadir=ROOT, rpc_port=28432, command='health',
                  min_peers=1, min_free_mib=0, max_tip_age=3600, expect_peer=['10.1.2.3'],
                  bootstrap=False)
    return argparse.Namespace(**{**values, **extra})


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.answers = {
            'getblockchaininfo': {'chain': 'bitcoin2test', 'time': int(time.time()), 'blocks': 7,
                                   'headers': 7, 'bestblockhash': 'b' * 64, 'initialblockdownload': False},
            'getblockhash': ops.GENESIS,
            'getnetworkinfo': {'networkactive': True},
            'getpeerinfo': [{'addr': '10.1.2.3:40000', 'version': 70016}],
            'getindexinfo': {'txindex': {'synced': True}},
        }

    def mock_call(self, argv, **settings):
        self.assertTrue('-rpcconnect=127.0.0.1' in argv and '-chain=bitcoin2test' in argv)
        self.assertIn('-noconf', argv)
        method = next(v for v in argv if v in ops.READ_ONLY)
        data = self.answers[method]
        return subprocess.CompletedProcess(argv, 0, stdout=data if isinstance(data, str) else json.dumps(data))

    def inspect(self, **extra):
        args = options(**extra)
        with patch.object(ops, 'check_listener'), patch.object(ops.subprocess, 'run', side_effect=self.mock_call):
            return ops.LocalNode(args).inspect(args)

    def test_ready(self):
        self.assertTrue(self.inspect()['ok'])

    def test_wrong_genesis(self):
        self.answers['getblockhash'] = '1' * 64
        with self.assertRaises(ops.NodeError):
            self.inspect(bootstrap=True)

    def test_wrong_network(self):
        self.answers['getblockchaininfo']['chain'] = 'testnet4'
        with self.assertRaises(ops.NodeError):
            self.inspect()

    def test_only_read_operations(self):
        with self.assertRaises(ops.NodeError):
            ops.LocalNode.call(None, 'stop')
        for cmd in (['tx', '-rpcconnect=host'], ['block', '-1'], ['block', '42\nstop']):
            self.assertNotEqual(config(*cmd).returncode, 0)

    def test_peer_check(self):
        self.answers['getpeerinfo'][0]['version'] = 0
        self.assertEqual(set(self.inspect(bootstrap=True)['issues']),
                         {'insufficient_peers', 'expected_peer_missing'})

    def test_monitor_thresholds(self):
        self.answers['getblockchaininfo'].update(time=1, initialblockdownload=True)
        self.answers['getindexinfo'] = {}
        self.assertEqual(set(self.inspect()['issues']), {'stale_tip', 'catching_up', 'txindex_not_ready'})
        self.assertTrue(self.inspect(bootstrap=True)['ok'])
        self.assertFalse(self.inspect(bootstrap=True, min_free_mib=10**15)['ok'])
        self.answers['getnetworkinfo']['networkactive'] = False
        self.assertFalse(self.inspect(bootstrap=True)['ok'])

    def test_socket_guard(self):
        rows = 'header\n 0: {ip}:6F10 00:0 0A\n'
        with patch.object(Path, 'exists', return_value=False), patch.object(Path, 'read_text') as output:
            output.return_value = rows.format(ip='00000000')
            with self.assertRaises(ops.NodeError):
                ops.check_listener(28432)
            output.return_value = rows.format(ip='0100007F' if sys.byteorder == 'little' else '7F000001')
            ops.check_listener(28432)

    def test_defaults(self):
        result = config('config', '--passive')
        self.assertEqual(result.stdout, (ROOT / 'bitcoin2.conf').read_text())
        self.assertIn('bind=127.0.0.1:28433\n', result.stdout)
        self.assertIn('rpcbind=127.0.0.1\n', result.stdout)
        self.assertIn('noconnect=1\n', result.stdout)

    def test_explicit_peers(self):
        result = config('config', '--bind', '0.0.0.0', '--peer', '10.1.2.3', '--peer', '10.1.2.4:38433')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.splitlines()[-3:],
                         ['bind=0.0.0.0:28433', 'connect=10.1.2.3:28433', 'connect=10.1.2.4:38433'])
        self.assertNotIn('rpcbind=0.0.0.0', result.stdout)

    def test_reject_bad_config(self):
        for value in ('example.org','10.2.3.4:0','0.0.0.0','10.1.1.1\nrpcbind=0.0.0.0','1.2.3.4:65536'):
            self.assertNotEqual(config('config', '--peer', value).returncode, 0)
        self.assertNotEqual(config('config', '--p2p-port', '28432', '--passive').returncode, 0)

    @unittest.skipUnless(shutil.which('systemd-analyze'), 'Requires systemd-analyze')
    def test_service_syntax(self):
        # Only validate unit syntax and dependencies. No registration, no daemon startup.
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            paths = []
            for source in sorted((ROOT / 'systemd').iterdir()):
                dest = Path(temp) / source.name
                body = source.read_text()
                if source.name == 'bitcoin2test.service':
                    self.assertIn('-rpcbind=127.0.0.1', body)
                    self.assertIn('-rpcallowip=127.0.0.1', body)
                    self.assertIn('-disablewallet', body)
                    body = body.replace('/usr/local/bin/bitcoin2d', '/usr/bin/false')
                dest.write_text(body)
                paths.append(str(dest))
            subprocess.run(['systemd-analyze', '--generators=no', '--man=no', 'verify', *paths],
                           check=True, timeout=20)


if __name__ == '__main__':
    unittest.main()
