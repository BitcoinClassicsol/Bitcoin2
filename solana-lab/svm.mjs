// No network client. Nothing generated here persists beyond this process.
import assert from 'node:assert/strict';
import { FailedTransactionMetadata, LiteSVM } from 'litesvm';
import {
  appendTransactionMessageInstructions, createTransactionMessage, generateKeyPairSigner,
  getSignatureFromTransaction, lamports, pipe, setTransactionMessageFeePayerSigner,
  signTransactionMessageWithSigners,
} from '@solana/kit';
import { getCreateAccountInstruction } from '@solana-program/system';
import {
  TOKEN_PROGRAM_ADDRESS, findAssociatedTokenPda, getMintSize, getMintDecoder, getTokenDecoder,
  getInitializeMint2Instruction, getCreateAssociatedTokenInstruction,
  getMintToCheckedInstruction, getTransferCheckedInstruction, getBurnCheckedInstruction,
} from '@solana-program/token';

export async function localToken(decimals) {
  const svm = new LiteSVM();
  const [payer, minter, mintSigner, owner, receiver] = await Promise.all(
    Array.from({ length: 5 }, () => generateKeyPairSigner()));
  const mint = mintSigner.address;
  const tokenProgram = TOKEN_PROGRAM_ADDRESS;
  const funding = svm.airdrop(payer.address, lamports(2_000_000_000n));
  assert(!(funding instanceof FailedTransactionMetadata));
  async function execute(...instructions) {
    svm.expireBlockhash();
    const tx = await pipe(
      createTransactionMessage({ version: 0 }),
      m => setTransactionMessageFeePayerSigner(payer, m),
      m => svm.setTransactionMessageLifetimeUsingLatestBlockhash(m),
      m => appendTransactionMessageInstructions(instructions, m),
      m => signTransactionMessageWithSigners(m),
    );
    const result = svm.sendTransaction(tx);
    if (result instanceof FailedTransactionMetadata) throw new Error('SVM transaction rejected: ' + result.err());
    return getSignatureFromTransaction(tx);
  }
  async function ata(user) {
    const [account] = await findAssociatedTokenPda({ owner: user.address, mint, tokenProgram });
    return account;
  }
  const first = await ata(owner);
  const second = await ata(receiver);
  const space = BigInt(getMintSize());
  await execute(
    getCreateAccountInstruction({ payer, newAccount: mintSigner, space,
      lamports: svm.minimumBalanceForRentExemption(space), programAddress: tokenProgram }),
    getInitializeMint2Instruction({ mint, decimals, mintAuthority: minter.address }),
    getCreateAssociatedTokenInstruction({ payer, ata:first, owner:owner.address, mint }),
    getCreateAssociatedTokenInstruction({ payer, ata:second, owner:receiver.address, mint }),
  );
  function decode(account, decoder) {
    const state = svm.getAccount(account);
    assert(state.exists && state.programAddress === tokenProgram, 'Missing SPL account');
    return decoder.decode(state.data);
  }
  function balances() {
    const definition = decode(mint, getMintDecoder());
    const a = decode(first, getTokenDecoder()), b = decode(second, getTokenDecoder());
    assert.equal(definition.decimals, decimals);
    assert.equal(a.owner, owner.address);
    assert.equal(b.owner, receiver.address);
    assert.equal(a.mint, mint);
    assert.equal(b.mint, mint);
    return { supply:definition.supply, first:a.amount, second:b.amount };
  }
  return {
    mint, first, second, balances,
    credit: amount => execute(getMintToCheckedInstruction({ mint, mintAuthority:minter,
      token:first, amount, decimals })),
    transfer: (amount, precision = decimals) => execute(getTransferCheckedInstruction({
      source:first, destination:second, mint, authority:owner, amount, decimals:precision })),
    burn: amount => execute(getBurnCheckedInstruction({ account:second, authority:receiver, mint, amount, decimals })),
    hasSuccessfulTransaction(signature) {
      const outcome = svm.getTransaction(signature);
      return outcome !== null && !(outcome instanceof FailedTransactionMetadata);
    },
    slot: () => svm.getClock().slot,
    advance: slots => svm.warpToSlot(svm.getClock().slot + BigInt(slots)),
  };
}
