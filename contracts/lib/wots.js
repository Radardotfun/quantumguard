/*
 * Winternitz one-time signatures (w = 16) over keccak256, matching contracts/WOTS.sol.
 * Works in Node (require) and the browser (window.QNTGWots, needs window.ethers v6).
 *
 * Keys are derived from one 32-byte seed: secret(seed, index, chain).
 * Key `index` is the vault nonce. Each index must sign exactly one message.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory(require('ethers'));
  else root.QNTGWots = factory(root.ethers);
})(typeof self !== 'undefined' ? self : this, function (ethers) {
  const { keccak256, solidityPacked, getBytes, hexlify, concat } = ethers;
  const LEN = 67;
  const STEPS = 15;

  function step(x, i, j) {
    return keccak256(solidityPacked(['bytes32', 'uint16', 'uint8'], [x, i, j]));
  }
  function chain(x, i, from, steps) {
    for (let j = from; j < from + steps; j++) x = step(x, i, j);
    return x;
  }
  function digits(message) {
    const bytes = getBytes(message);
    if (bytes.length !== 32) throw new Error('message must be 32 bytes');
    const d = [];
    let csum = 0;
    for (const b of bytes) {
      const hi = b >> 4, lo = b & 15;
      d.push(hi, lo);
      csum += 30 - hi - lo;
    }
    d.push((csum >> 8) & 15, (csum >> 4) & 15, csum & 15);
    return d;
  }
  function secret(seed, index, i) {
    return keccak256(solidityPacked(['bytes32', 'uint64', 'uint16'], [seed, BigInt(index), i]));
  }
  function publicKeyHash(seed, index) {
    const ends = [];
    for (let i = 0; i < LEN; i++) ends.push(chain(secret(seed, index, i), i, 0, STEPS));
    return keccak256(concat(ends));
  }
  function sign(seed, index, message) {
    const d = digits(message);
    const sig = [];
    for (let i = 0; i < LEN; i++) sig.push(chain(secret(seed, index, i), i, 0, d[i]));
    return sig;
  }
  function recover(message, sig) {
    const d = digits(message);
    return keccak256(concat(sig.map((s, i) => chain(s, i, d[i], STEPS - d[i]))));
  }
  function newSeed() {
    const b = new Uint8Array(32);
    globalThis.crypto.getRandomValues(b);
    return hexlify(b);
  }
  function isSeed(s) {
    return typeof s === 'string' && /^0x[0-9a-fA-F]{64}$/.test(s.trim());
  }
  return { LEN, sign, recover, publicKeyHash, newSeed, isSeed, digits };
});
