#!/usr/bin/env python3
"""Recreate the two zero-value-network block zero commitments. Never uses wallet data."""
from hashlib import sha256
from struct import pack
import json
PUBLIC_KEY = bytes.fromhex("0390dd76925190ea3574e2abb7b2bf6cfcc97101994f11dd2b2dada81a30121b35")
def digest(raw):
    return sha256(sha256(raw).digest()).digest()
def field(data):
    assert len(data) < 76
    return bytes([len(data)])+data
def genesis(name, timestamp, bits):
    label = 'Bitcoin2 / 22 Dec 2026 / '+name+' / A faster way to pay'
    script = bytes.fromhex("04ffff001d0104")+field(label.encode('ascii'))
    output = field(PUBLIC_KEY)+bytes([0xac])
    tx = (pack('<IB',1,1) + bytes(32) + bytes.fromhex('ffffffff') +
          field(script) + bytes.fromhex('ffffffff01') + pack('<Q',500000000) + field(output) + bytes(4))
    root = digest(tx)
    header = pack('<I',1) + bytes(32) + root + pack('<II',timestamp,bits)
    target = (bits & 0x007fffff) << (8*((bits>>24)-3))
    for nonce in range(2**32):
        h = digest(header+pack('<I',nonce))
        if int.from_bytes(h,'little') <= target:
            return dict(label=label, pubkey=PUBLIC_KEY.hex(), time=timestamp, bits=hex(bits),
                        nonce=nonce, genesis=h[::-1].hex(), merkle=root[::-1].hex())
    raise RuntimeError('No block found')
if __name__=='__main__':
    print(json.dumps({'bitcoin2dev':genesis('Devnet',1797980400,0x207fffff),
                      'bitcoin2test':genesis('Testnet',1797980401,0x1f0fffff)},indent=2))
