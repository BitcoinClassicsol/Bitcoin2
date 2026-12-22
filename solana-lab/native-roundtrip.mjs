// Optional, non-monetary integration. No public nodes, operator wallets or Solana RPC.
import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { once } from 'node:events';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { localToken } from './svm.mjs';
import f from './fixture.json' with { type:'json' };

const bin = process.argv[2] ? resolve(process.argv[2]) : fileURLToPath(new URL('../build/bin/', import.meta.url));
const daemon = join(bin,'bitcoin2d'), cli = join(bin,'bitcoin2-cli');
assert(existsSync(daemon) && existsSync(cli), 'Provide a local Bitcoin2 build/bin directory');
const host = '127.0.0.1';
const server = createServer();
server.listen(0,host);
await once(server,'listening');
const port = server.address().port;
await new Promise(done => server.close(done));
const dir = mkdtempSync(join(tmpdir(),'bitcoin2-no-value-'));
const args = ['-chain=bitcoin2test','-datadir=' + dir,'-rpcport=' + port];
const node = spawn(daemon,[...args, '-nosettings','-daemon=0','-server=1','-rpcbind=' + host,'-rpcallowip=' + host,
  '-networkactive=0','-listen=0','-connect=0','-dnsseed=0','-fixedseeds=0','-discover=0',
  '-listenonion=0','-onlynet=ipv4','-fallbackfee=0.0002','-printtoconsole=0'],
  { stdio:['ignore','ignore','inherit'] });
const closed = once(node,'close');
function rpc(...cmd) {
  const raw = execFileSync(cli,[...args, '-rpcconnect=' + host,'-rpcclienttimeout=35', ...cmd.map(String)],
    { encoding:'utf8', timeout:40000 }).trim();
  if (!raw) return null;
  try { return JSON.parse(raw); } catch { return raw; }
}
const wallet = name => (...cmd) => rpc('-rpcwallet=' + name,...cmd);
const owner = wallet('fixture-owner'), escrow = wallet('fixture-escrow');
let stopping;
function stop() {
  if (!stopping) stopping = (async () => {
    if (node.exitCode === null) node.kill('SIGTERM');
    const hardStop = setTimeout(() => node.kill('SIGKILL'),10000);
    try { await closed; } finally {
      clearTimeout(hardStop);
      rmSync(dir,{recursive:true,force:true});
    }
  })();
  return stopping;
}
for (const signal of ['SIGINT','SIGTERM']) {
  process.once(signal, async () => { await stop(); process.exit(1); });
}

try {
  const info = rpc('-rpcwait','-rpcwaittimeout=20','getblockchaininfo');
  assert.equal(info.chain,'bitcoin2test');
  assert.equal(rpc('getblockhash',0),f.genesis);
  assert.equal(info.blocks,0);
  assert.equal(rpc('getnetworkinfo').networkactive,false);
  assert.deepEqual(rpc('getpeerinfo'),[]);
  console.log('LOCAL TEST ONLY — isolated Bitcoin2 testnet verified. Zero peers.');
  rpc('createwallet','fixture-owner');
  rpc('createwallet','fixture-escrow');
  const miner = owner('getnewaddress','miner','bech32');
  const destination = owner('getnewaddress','return','bech32');
  const vault = escrow('getnewaddress','lock','bech32');
  const fees = escrow('getnewaddress','fee-reserve','bech32');
  for (const addr of [miner,destination,vault,fees]) assert(addr.startsWith('tbtwo1'));
  const mine = n => assert.equal(rpc('generatetoaddress',n,miner,5000000).length,n);
  mine(101);
  assert.equal(owner('getbalance'),5);
  const units = BigInt(f.lockUnits);
  assert.equal(units,125000000n);
  const amount = 1.25; // Exactly representable. An independent test output funds the return fee.
  const deposit = owner('sendmany','',JSON.stringify({ [vault]:amount,[fees]:0.001 }));
  mine(1);
  const [utxo] = escrow('listunspent',1,999999,JSON.stringify([vault]));
  assert.equal(utxo.txid,deposit);
  const checkDeposit = () => {
    const tx = escrow('gettransaction',deposit);
    const coin = rpc('gettxout',deposit,utxo.vout);
    assert(coin && coin.scriptPubKey.address === vault && coin.value === amount);
    assert.equal(tx.blockhash,rpc('getblockhash',tx.blockheight));
    assert(coin.confirmations >= f.testOnlyDepth && tx.confirmations >= f.testOnlyDepth, 'Premature deposit');
  };
  assert.throws(checkDeposit,/Premature deposit/);
  mine(f.testOnlyDepth - 1);
  checkDeposit();
  console.log('Verified unspent 1.25 test BTC2 lock at depth', f.testOnlyDepth);
  const svm = await localToken(f.decimals);
  assert(svm.hasSuccessfulTransaction(await svm.credit(units)));
  assert.deepEqual(svm.balances(),{ supply:units, first:units, second:0n });
  assert(svm.hasSuccessfulTransaction(await svm.transfer(units)));
  assert.deepEqual(svm.balances(),{ supply:units, first:0n, second:units });
  const burn = await svm.burn(units);
  const slot = svm.slot();
  const authorize = () => {
    assert(svm.hasSuccessfulTransaction(burn));
    assert.deepEqual(svm.balances(),{ supply:0n, first:0n, second:0n });
    assert(svm.slot() - slot >= BigInt(f.testOnlySlotDelay),'Premature burn');
    checkDeposit();
  };
  assert.throws(authorize,/Premature burn/);
  svm.advance(f.testOnlySlotDelay);
  authorize();
  console.log('LiteSVM checked mint, transfer and burn succeeded. Test supply is zero.');
  const release = escrow('sendtoaddress',destination,'1.25');
  mine(f.testOnlyDepth);
  const receipt = owner('gettransaction',release);
  assert.equal(receipt.amount,amount);
  assert(receipt.confirmations >= f.testOnlyDepth);
  const returned = owner('listunspent',f.testOnlyDepth,999999,JSON.stringify([destination]));
  assert(returned.length === 1 && returned[0].txid === release && returned[0].amount === amount);
  const decoded = rpc('decoderawtransaction',receipt.hex);
  assert(decoded.vin.some(v => v.txid === deposit && v.vout === utxo.vout));
  assert.equal(rpc('gettxout',deposit,utxo.vout),null);
  assert.equal(rpc('verifychain',3,0),true);
  assert.deepEqual(rpc('getpeerinfo'),[]);
  console.log('Verified full 1.25 test BTC2 return, original outpoint spent, chain checks passed.');
} finally {
  await stop();
}
