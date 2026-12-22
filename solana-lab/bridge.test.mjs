// Entirely local, no-value test. The only transactions execute in a fresh LiteSVM.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { localToken } from './svm.mjs';
import f from './fixture.json' with { type:'json' };

const seed = BigInt(f.seedUnits), locked = BigInt(f.lockUnits);
const hash = (...fields) => createHash('sha256').update(JSON.stringify(fields)).digest('hex');
const digest = p => hash('fixture-lock-v1', p.genesis, p.input, p.vout, p.units,
  p.lock, p.mint, p.destination, p.returnLabel);

// One toy UTXO, one lock and one return output. The independent anchor lives in this
// test harness. These synthetic hashes and labels are not Core transactions or scripts.
function nativeFixture(svm) {
  const utxos = new Map([['fixture:seed:0', { owner:f.virtualNativeOwner, units:seed }]]);
  const balance = owner => Array.from(utxos.values()).filter(o => o.owner === owner)
    .reduce((sum, o) => sum + o.units, 0n);
  let tip = 0, anchor;
  function lock() {
    const input = 'fixture:seed:0';
    assert.equal(utxos.get(input)?.owner, f.virtualNativeOwner, 'Input already spent');
    assert(locked > 0n && locked <= utxos.get(input).units);
    const tx = {
      genesis:f.genesis, input, vout:0, units:locked.toString(), lock:f.virtualLock,
      mint:svm.mint, destination:svm.first, returnLabel:f.virtualReturn
    };
    const id = digest(tx);
    const sibling = hash('fixture-only-sibling', f.genesis);
    const root = hash('fixture-block-v1', id, sibling);
    anchor = { height:++tip, root };
    utxos.delete(input);
    utxos.set(id + ':0', { owner:f.virtualLock, units:locked });
    utxos.set(id + ':1', { owner:f.virtualNativeOwner, units:seed - locked });
    return { ...tx, id, sibling, height:tip };
  }
  function check(proof) {
    assert.equal(proof.genesis, f.genesis, 'Wrong native genesis');
    assert.equal(proof.id, digest(proof), 'Invalid output commitment');
    assert(anchor && anchor.root === hash('fixture-block-v1', proof.id, proof.sibling)
      && anchor.height === proof.height, 'Missing or stale block inclusion');
    assert(tip - anchor.height + 1 >= f.testOnlyDepth, 'Insufficient fixture confirmations');
    assert(proof.destination === svm.first && proof.mint === svm.mint, 'Unrecognized mint destination');
    const outpoint = proof.id + ':' + proof.vout;
    const output = utxos.get(outpoint);
    assert(output?.owner === f.virtualLock && output.units === BigInt(proof.units), 'Invalid or spent lock');
    return outpoint;
  }
  function release(proof, burn) {
    const outpoint = check(proof);
    assert.equal(burn.units, proof.units);
    assert.equal(burn.returnLabel, proof.returnLabel);
    utxos.delete(outpoint);
    utxos.set('fixture:released:0', { owner:burn.returnLabel, units:BigInt(burn.units) });
  }
  return {
    balance, lock, check, release,
    confirm: () => { tip += f.testOnlyDepth - 1; },
    orphan: () => { anchor = null; },
  };
}

// The test observes local instruction outcomes directly. Its receipt map is trusted,
// not a Solana proof verifier. The slot threshold is an artificial test gate.
function relayFixture(native, svm) {
  const minted = new Set(), inFlight = new Set(), receipts = new Map(), released = new Set();
  async function mint(proof) {
    const outpoint = native.check(proof);
    assert(!minted.has(outpoint) && !inFlight.has(outpoint), 'Duplicate lock outpoint');
    inFlight.add(outpoint);
    try {
      const signature = await svm.credit(BigInt(proof.units));
      minted.add(outpoint);
      return signature;
    } finally { inFlight.delete(outpoint); }
  }
  async function burn(proof, units) {
    const outpoint = native.check(proof);
    assert(minted.has(outpoint), 'Lock was never minted');
    assert.equal(units.toString(), proof.units, 'Test supports one full redemption only');
    const before = svm.balances();
    const signature = await svm.burn(units);
    assert(svm.hasSuccessfulTransaction(signature));
    const after = svm.balances();
    assert.equal(before.supply - after.supply, units);
    assert.equal(before.second - after.second, units);
    const receipt = {
      signature, outpoint, mint:svm.mint, account:svm.second,
      slot:svm.slot(), units:units.toString(), returnLabel:proof.returnLabel,
    };
    receipts.set(signature, Object.freeze({ ...receipt }));
    return receipt;
  }
  function redeem(proof, receipt) {
    assert(!released.has(receipt.signature), 'Duplicate burn');
    const known = receipts.get(receipt.signature);
    assert(known && svm.hasSuccessfulTransaction(known.signature), 'Missing successful burn receipt');
    assert.deepEqual(receipt, known, 'Receipt mismatch');
    assert.equal(known.outpoint, proof.id + ':' + proof.vout, 'Wrong lock outpoint');
    assert(svm.slot() - known.slot >= BigInt(f.testOnlySlotDelay), 'Local slot delay not met');
    native.release(proof, known);
    released.add(known.signature);
  }
  return { mint, burn, redeem };
}

test('OFFLINE ONLY | test domain and eight decimal places', () => {
  assert.equal(f.network,'bitcoin2test');
  assert.equal(f.decimals,8);
  assert.equal(locked,125000000n);
  assert.equal(f.genesis,'0001f52b9ee14263898d27e1c8da33303328d5e429c056c8698b9b13b46192c7');
  const genesisPath = process.env.BITCOIN2_TEST_GENESIS;
  if (genesisPath) {
    const source = JSON.parse(readFileSync(genesisPath,'utf8'));
    assert.equal(source.bitcoin2test.genesis,f.genesis);
    assert.notEqual(source.bitcoin2dev.genesis,f.genesis);
  }
});

test('NO VALUE | lock → checked mint → checked transfer → checked burn → release', async () => {
  const svm = await localToken(f.decimals);
  const native = nativeFixture(svm);
  const relay = relayFixture(native,svm);
  const proof = native.lock();
  assert.throws(() => native.lock(), /already spent/);
  assert.equal(native.balance(f.virtualLock), locked);
  assert.equal(native.balance(f.virtualNativeOwner), seed - locked);
  await assert.rejects(relay.mint(proof), /confirmations/);
  native.confirm();
  await assert.rejects(relay.mint({ ...proof, genesis:'other-chain' }), /genesis/);
  await assert.rejects(relay.mint({ ...proof, units:'125000001' }), /commitment/);
  await assert.rejects(relay.mint({ ...proof, destination:svm.second }), /commitment/);
  await assert.rejects(relay.mint({ ...proof, vout:1 }), /commitment/);
  await assert.rejects(relay.mint({ ...proof, sibling:hash('wrong') }), /inclusion/);
  assert.equal(svm.balances().supply, 0n);
  const minting = relay.mint(proof);
  await assert.rejects(relay.mint({ ...proof }), /Duplicate lock/);
  assert(svm.hasSuccessfulTransaction(await minting));
  await assert.rejects(relay.mint(proof), /Duplicate lock/);
  assert.deepEqual(svm.balances(), { supply:locked, first:locked, second:0n });
  assert.equal(svm.balances().supply, native.balance(f.virtualLock));
  // Rejections below are enforced by the actual SPL Token Program in LiteSVM.
  await assert.rejects(svm.transfer(locked, 7), /SVM transaction rejected/);
  await assert.rejects(svm.transfer(locked + 1n), /SVM transaction rejected/);
  await assert.rejects(relay.burn(proof, locked), /SVM transaction rejected/);
  assert.deepEqual(svm.balances(), { supply:locked, first:locked, second:0n });
  const transfer = await svm.transfer(locked);
  assert.deepEqual(svm.balances(), { supply:locked, first:0n, second:locked });
  assert.throws(() => relay.redeem(proof, { signature:transfer }), /Missing successful burn/);
  const burn = await relay.burn(proof, locked);
  assert.deepEqual(svm.balances(), { supply:0n, first:0n, second:0n });
  assert.throws(() => relay.redeem(proof,burn), /slot delay/);
  svm.advance(f.testOnlySlotDelay);
  assert.throws(() => relay.redeem(proof,{ ...burn, units:'125000001' }), /Receipt mismatch/);
  assert.throws(() => relay.redeem(proof,{ ...burn, returnLabel:'fixture:wrong' }), /Receipt mismatch/);
  assert.throws(() => relay.redeem(proof,{ ...burn, mint:svm.first }), /Receipt mismatch/);
  assert.equal(native.balance(f.virtualLock), locked);
  assert.equal(native.balance(f.virtualReturn), 0n);
  relay.redeem(proof,burn);
  assert.throws(() => relay.redeem(proof,burn), /Duplicate burn/);
  await assert.rejects(relay.mint(proof), /spent lock/);
  assert.equal(native.balance(f.virtualReturn), locked);
  assert.equal(native.balance(f.virtualLock), 0n);
  assert.equal(native.balance(f.virtualNativeOwner) + native.balance(f.virtualReturn), seed);
});

test('NO VALUE | orphaned fixture inclusion cannot authorize a mint', async () => {
  const svm = await localToken(f.decimals);
  const native = nativeFixture(svm);
  const relay = relayFixture(native,svm);
  const lock = native.lock();
  native.confirm();
  native.orphan();
  await assert.rejects(relay.mint(lock), /stale block/);
  assert.equal(svm.balances().supply, 0n);
});

// Separate read-only inclusion check for one two-transaction testnet block.
// This sample is not the synthetic lock used above and cannot authorize credit.
test('OFFLINE SNAPSHOT | test-payment TXID matches the supplied two-leaf root only', () => {
  const fixture = JSON.parse(readFileSync(new URL('./testnet-inclusion.json', import.meta.url),'utf8'));
  const {testPayment,block} = fixture;
  assert.equal(fixture.network,f.network);
  assert.equal(fixture.genesis,f.genesis);
  assert.equal(testPayment.height,block.height);
  assert.equal(block.tx.length,2);
  assert.equal(testPayment.txid,block.tx[1]);
  assert.notEqual(block.tx[0],block.tx[1]);
  const txids = block.tx.map(id => {
    assert.match(id,/^[0-9a-f]{64}$/);
    return Buffer.from(id,'hex').reverse();
  });
  const sha256 = data => createHash('sha256').update(data).digest();
  const root = sha256(sha256(Buffer.concat(txids))).reverse().toString('hex');
  assert.equal(root,block.merkleroot);
  assert.equal(fixture.snapshotHeight - block.height + 1, 1);
  assert(fixture.snapshotHeight - block.height + 1 < f.testOnlyDepth);
});
