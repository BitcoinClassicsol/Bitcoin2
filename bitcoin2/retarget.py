#!/usr/bin/env python3
"""Exercise an actual Bitcoin2 testnet difficulty adjustment on a disposable chain."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse, subprocess, json
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--bin-dir',required=True,type=Path)
B=p.parse_args().bin_dir.resolve()
with TemporaryDirectory(prefix='btc2-retarget-') as d:
    args=['-datadir='+d,'-chain=bitcoin2test','-rpcport=29831']
    proc=subprocess.Popen([B/'bitcoin2d',*args,'-listen=0','-connect=0','-dnsseed=0','-fixedseeds=0','-listenonion=0','-daemon=0','-printtoconsole=0'])
    def rpc(*fields):
        result=subprocess.check_output([B/'bitcoin2-cli',*args,*fields],text=True,timeout=125).strip()
        try:return json.loads(result)
        except ValueError:return result
    try:
        if rpc('-rpcwait','-rpcwaittimeout=20','getblockhash','0')!='0001f52b9ee14263898d27e1c8da33303328d5e429c056c8698b9b13b46192c7':
            raise ValueError('Unexpected chain')
        rpc('createwallet','lab')
        addr=rpc('getnewaddress')
        work=rpc('generatetoaddress','1441',addr,'50000000')
        if len(work)!=1441:raise RuntimeError('Unexpected block count')
        headers=[rpc('getblockheader',work[n-1]) for n in [1439,1440,1441]]
        if headers[0]['bits']!='1f0fffff' or headers[1]['bits']!=headers[2]['bits']:
            raise RuntimeError('Incorrect epoch transition')
        epoch = headers[0]['time'] - 1797980401
        span = min(345600, max(21600,epoch))
        target = min((0xfffff << 224) * span // 86400, (1 << 244)-1)
        size = (target.bit_length()+7)//8
        mantissa = target >> (8*(size-3))
        if mantissa & 0x800000:
            mantissa >>= 8
            size += 1
        expected = f'{(size<<24)|mantissa:08x}'
        if headers[1]['bits'] != expected:
            raise RuntimeError(f"Expected {expected} but got {headers[1]['bits']}")
        if not rpc('verifychain','3','0'):raise RuntimeError('Verification failed')
        print('Verified 1,441 local test blocks, including the difficulty adjustment boundary')
        print([(v['height'],v['bits'],v['difficulty']) for v in headers])
    finally:
        proc.terminate()
        proc.wait(timeout=30)
