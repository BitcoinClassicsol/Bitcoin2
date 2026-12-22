#!/usr/bin/env python3
"""End-to-end local Bitcoin2 test with two isolated nodes and disposable wallets.
Exports only a block index and the transaction under test, never wallet files.
"""
import argparse, json, socket, subprocess, tempfile, time
from contextlib import ExitStack
from decimal import Decimal
from pathlib import Path

ROOT=Path(__file__).resolve().parent
NETWORKS=json.loads((ROOT/'genesis.json').read_text())
def require(ok, message):
    if not ok: raise RuntimeError(message)
def wait(fn, message, timeout=35):
    start=time.monotonic()
    while time.monotonic()-start < timeout:
        if fn(): return
        time.sleep(.2)
    raise RuntimeError(message)
def ports():
    with ExitStack() as s:
        sockets=[s.enter_context(socket.socket()) for _ in range(4)]
        for sock in sockets: sock.bind(('127.0.0.1',0))
        return [sock.getsockname()[1] for sock in sockets]
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bin-dir',type=Path,required=True)
    p.add_argument('--chain',choices=NETWORKS,default='bitcoin2dev')
    p.add_argument('--snapshot',type=Path)
    opts=p.parse_args()
    chain=opts.chain
    prefix={'bitcoin2dev':'dbtwo1','bitcoin2test':'tbtwo1'}[chain]
    daemon=opts.bin_dir.resolve()/'bitcoin2d'
    cli=opts.bin_dir.resolve()/'bitcoin2-cli'
    genesis=NETWORKS[chain]['genesis']
    a,b,r,s=ports()
    with tempfile.TemporaryDirectory(prefix='bitcoin2-check-') as name:
        root=Path(name)
        calls=[]; processes=[]; logs=[]
        def call(i,*args,wallet=None):
            cmd=calls[i]+(['-rpcwallet='+wallet] if wallet else [])+list(map(str,args))
            raw=subprocess.check_output(cmd,timeout=35,stderr=subprocess.PIPE,text=True).strip()
            try:return json.loads(raw,parse_float=Decimal)
            except ValueError:return raw
        try:
            for i,(port,rpc) in enumerate([(a,r),(b,s)]):
                d=root/str(i)
                d.mkdir(mode=0o700)
                args=['-datadir='+str(d),'-chain='+chain,'-rpcport='+str(rpc)]
                calls.append([str(cli)]+args)
                log=open(d/'test.log','w');logs.append(log)
                processes.append(subprocess.Popen([str(daemon),*args,'-server=1','-fallbackfee=0.0002','-listen=1',
                 '-blocksonly=0','-bind=127.0.0.1:'+str(port),'-connect=0','-port='+str(port),'-dnsseed=0',
                 '-fixedseeds=0','-listenonion=0','-discover=0','-onlynet=ipv4','-rpcbind=127.0.0.1',
                 '-rpcallowip=127.0.0.1','-nosettings','-txindex=1','-daemon=0','-printtoconsole=1'],
                 stdout=log,stderr=subprocess.STDOUT))
            for i in (0,1):
                wait(lambda: processes[i].poll() is not None or (root/str(i)/chain/'.cookie').exists(),'RPC did not initialize')
                require(processes[i].poll() is None, 'Node exited')
                info=call(i,'-rpcwait','-rpcwaittimeout=25','getblockchaininfo')
                require(info['chain']==chain and call(i,'getblockhash',0)==genesis, 'Wrong network or genesis')
                require('Bitcoin2' in call(i,'getnetworkinfo')['subversion'],'Wrong peer identity')
                call(i,'createwallet','demo')
            print('Verified',chain,'genesis',genesis,flush=True)
            call(1,'addnode','127.0.0.1:'+str(a),'onetry')
            wait(lambda: all(any('Bitcoin2' in peer.get('subver','') for peer in call(i,'getpeerinfo')) for i in (0,1)), 'Peer handshake failed')
            sender=call(0,'getnewaddress','miner','bech32',wallet='demo')
            recipient=call(1,'getnewaddress','recipient','bech32',wallet='demo')
            require(sender.startswith(prefix) and recipient.startswith(prefix),'Address prefix mismatch')
            require(call(0,'validateaddress',recipient)['isvalid'],'Invalid recipient')
            require(not call(0,'validateaddress','1BoatSLRHtKNngkdXEeobR76b53LETtpyT')['isvalid'],'BTC address falsely accepted')
            hashes=call(0,'generatetoaddress',101,sender,5000000)
            require(len(hashes)==101,'Could not mine 101 blocks')
            wait(lambda: call(1,'getbestblockhash')==hashes[-1],'Initial synchronization failed')
            require(call(0,'getbalance',wallet='demo')==Decimal('5'),'Mature reward mismatch')
            print('Connected both nodes. 101 blocks synchronized. Mature balance 5 BTC2.',flush=True)
            tx=call(0,'sendtoaddress',recipient,'1.25',wallet='demo')
            wait(lambda:tx in call(1,'getrawmempool'),'Transaction did not reach peer')
            new=call(0,'generatetoaddress',1,sender,5000000)[0]
            wait(lambda:call(1,'getbestblockhash')==new,'Final block not relayed')
            received=call(1,'gettransaction',tx,wallet='demo')
            require(received['confirmations']==1 and received['amount']==Decimal('1.25'),'Payment was not confirmed')
            require(call(1,'getbalance',wallet='demo')==Decimal('1.25'),'Incorrect recipient balance')
            require(call(1,'verifychain',3,0) is True,'Chain verification failed')
            print('Mempool relay, 1.25 BTC2 confirmed, identical tips, verifychain passed',tx,flush=True)
            if opts.snapshot:
                blocks=[]
                for height,blockhash in enumerate([genesis]+hashes+[new]):
                    v=call(1,'getblock',blockhash,1)
                    require(v['height']==height and (not height or v['previousblockhash']==blocks[-1]['hash']),'Non-contiguous chain')
                    blocks.append({k:v[k] for k in ('height','hash','time','nonce','merkleroot','bits','tx','size')})
                out={'network':chain,'genesis':genesis,'peerCount':2,'checkedAt':int(time.time()),'blocks':blocks,
                     'testPayment':{'txid':tx,'amount':'1.25','height':102,'unit':'BTC2'}}
                opts.snapshot.write_text(json.dumps(out,separators=(',',':'))+'\n')
            for flag in ['-chain=main','-chain=test','-signet','-testnet']:
                rejected=subprocess.run([str(cli),flag,'-datadir='+str(root/'0'),'getblockcount'],capture_output=True,text=True,timeout=6)
                require(rejected.returncode and 'Mainnet is disabled' in rejected.stderr,'Missing chain selection guard for '+flag)
            print('Bitcoin network guard checks passed')
        except Exception as e:
            if hasattr(e,'stderr'): print(e.stderr)
            for log in logs: print(Path(log.name).read_text()[-1350:])
            raise
        finally:
            for i,proc in enumerate(processes):
                if proc.poll() is None:
                    try:call(i,'stop')
                    except Exception:proc.terminate()
            for proc in processes:
                try:proc.wait(timeout=20)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
            for log in logs: log.close()
if __name__=='__main__':main()
