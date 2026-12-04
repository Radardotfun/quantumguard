const assert = require('node:assert/strict');
const { ethers, network } = require('hardhat');
const Wots = require('../lib/wots');

const coder = ethers.AbiCoder.defaultAbiCoder();
const ADDR = {
  position: '0x0000000000000000000000000000000000000800',
  spot: '0x0000000000000000000000000000000000000801',
  mark: '0x0000000000000000000000000000000000000806',
  summary: '0x000000000000000000000000000000000000080F',
  writer: '0x3333333333333333333333333333333333333333'
};
const GUARD_TYPES = ['tuple(bool,uint16,uint8,uint8,uint32,uint64,uint16,uint16,uint32,address,uint96)'];

async function placeAt(name, address) {
  const f = await ethers.getContractFactory(name);
  const tmp = await f.deploy();
  await tmp.waitForDeployment();
  const code = await ethers.provider.getCode(await tmp.getAddress());
  await network.provider.send('hardhat_setCode', [address, code]);
  return f.attach(address);
}

function decodeAction(raw) {
  const b = ethers.getBytes(raw);
  return { version: b[0], id: (b[1] << 16) | (b[2] << 8) | b[3], data: ethers.hexlify(b.slice(4)) };
}

describe('WOTS', () => {
  it('signs and recovers the same public key hash as the contract', async () => {
    const seed = Wots.newSeed();
    const msg = ethers.keccak256(ethers.toUtf8Bytes('hello quantum'));
    const sig = Wots.sign(seed, 0, msg);
    assert.equal(Wots.recover(msg, sig), Wots.publicKeyHash(seed, 0));
    const other = ethers.keccak256(ethers.toUtf8Bytes('other'));
    assert.notEqual(Wots.recover(other, sig), Wots.publicKeyHash(seed, 0));
  });
});

describe('QuantumGuardVault', function () {
  this.timeout(120000);
  let pos, spot, mark, summary, writer, factory, vault, seed, keeper, user;

  async function exec(kind, types, values, opts = {}) {
    const params = coder.encode(types, values);
    const n = await vault.nonce();
    const next = Wots.publicKeyHash(seed, n + 1n);
    const digest = await vault.actionDigest(kind, params, next);
    const sig = Wots.sign(opts.seed || seed, n, digest);
    return vault.execute(kind, params, sig, next);
  }

  before(async () => {
    [, keeper, user] = await ethers.getSigners();
    pos = await placeAt('MockPrecompile', ADDR.position);
    spot = await placeAt('MockPrecompile', ADDR.spot);
    mark = await placeAt('MockPrecompile', ADDR.mark);
    summary = await placeAt('MockPrecompile', ADDR.summary);
    writer = await placeAt('MockCoreWriter', ADDR.writer);
    const verifier = await (await ethers.getContractFactory('WotsVerifier')).deploy();
    const actionsMod = await (await ethers.getContractFactory('QuantumGuardActions')).deploy();
    const impl = await (await ethers.getContractFactory('QuantumGuardVault')).deploy(await verifier.getAddress(), await actionsMod.getAddress());
    factory = await (await ethers.getContractFactory('QuantumGuardFactory')).deploy(await impl.getAddress());
    seed = Wots.newSeed();
    const tx = await factory.createVault(Wots.publicKeyHash(seed, 0));
    const rc = await tx.wait();
    const ev = rc.logs.map(l => { try { return factory.interface.parseLog(l); } catch { return null; } }).find(e => e && e.name === 'VaultCreated');
    vault = await ethers.getContractAt('QuantumGuardVault', ev.args.vault);
    console.log('      factory.createVault gas:', rc.gasUsed.toString());
  });

  it('locks the implementation and the clone after init', async () => {
    await assert.rejects(vault.initialize(ethers.ZeroHash.replace(/0$/, '1')), /initialized/);
    assert.equal(await vault.pkHash(), Wots.publicKeyHash(seed, 0));
  });

  it('executes a USD class transfer with the exact CoreWriter encoding and rotates the key', async () => {
    const before = await writer.count();
    const tx = await exec(1, ['uint64', 'bool'], [25_000_000n, true]);
    const rc = await tx.wait();
    console.log('      execute (W-OTS verify + action) gas:', rc.gasUsed.toString());
    assert.equal(await writer.count(), before + 1n);
    const a = decodeAction(await writer.actions(before));
    assert.equal(a.version, 1);
    assert.equal(a.id, 7);
    assert.deepEqual([...coder.decode(['uint64', 'bool'], a.data)], [25_000_000n, true]);
    assert.equal(await vault.nonce(), 1n);
    assert.equal(await vault.pkHash(), Wots.publicKeyHash(seed, 1));
  });

  it('rejects replays, wrong keys and stale signatures', async () => {
    // wrong seed
    await assert.rejects(exec(1, ['uint64', 'bool'], [1n, true], { seed: Wots.newSeed() }), /bad signature/);
    // replay of a signature made for an old nonce
    const params = coder.encode(['uint64', 'bool'], [5n, false]);
    const n = await vault.nonce();
    const next = Wots.publicKeyHash(seed, n + 1n);
    const digest = await vault.actionDigest(1, params, next);
    const sig = Wots.sign(seed, n, digest);
    await (await vault.execute(1, params, sig, next)).wait();
    await assert.rejects(vault.execute(1, params, sig, next), /bad/);
    // tampered params with a valid signature
    const n2 = await vault.nonce();
    const next2 = Wots.publicKeyHash(seed, n2 + 1n);
    const d2 = await vault.actionDigest(1, coder.encode(['uint64', 'bool'], [5n, false]), next2);
    const s2 = Wots.sign(seed, n2, d2);
    await assert.rejects(vault.execute(1, coder.encode(['uint64', 'bool'], [5_000_000_000n, false]), s2, next2), /bad signature/);
  });

  it('places a limit order with the 1e8 encoding', async () => {
    const before = await writer.count();
    await (await exec(0, ['uint32', 'bool', 'uint64', 'uint64', 'bool', 'uint8'], [0, true, 5143700000000n, 1000000n, false, 3])).wait();
    const a = decodeAction(await writer.actions(before));
    assert.equal(a.id, 1);
    const f = coder.decode(['uint32', 'bool', 'uint64', 'uint64', 'bool', 'uint8', 'uint128'], a.data);
    assert.deepEqual([...f], [0n, true, 5143700000000n, 1000000n, false, 3n, 0n]);
  });

  it('rejects unknown action kinds (no way to attach an API wallet)', async () => {
    await assert.rejects(exec(9, ['address'], [user.address]), /unknown kind/);
  });

  it('actions module refuses direct calls', async () => {
    const mod = await ethers.getContractAt('QuantumGuardActions', await vault.actions());
    await assert.rejects(mod.run(1, coder.encode(['uint64', 'bool'], [1n, true])), /delegatecall only/);
  });

  it('guard: tops up from reserve when near liquidation, respects cooldown, pays keeper', async () => {
    const token = await (await ethers.getContractFactory('MockERC20')).deploy();
    await token.mint(await vault.getAddress(), 1000n);
    // BTC perp 0, szDecimals 5, max 40x, trigger 1.5x maintenance, top up 100 USDC, trim 25%, 1% slippage, 60s cooldown
    const cfg = [true, 0, 5, 40, 15000, 100_000_000n, 2500, 100, 60, await token.getAddress(), 10n];
    await (await exec(4, GUARD_TYPES, [cfg])).wait();

    // notional $10,000 -> maintenance $125 ; account value $150 -> 150 <= 125 * 1.5 = 187.5 -> need
    await summary.setResponse(coder.encode(['int64', 'uint64', 'uint64', 'int64'], [150_000_000n, 500_000_000n, 10_000_000_000n, 0n]));
    // spot USDC: 60 USDC available (8 decimals)
    await spot.setResponse(coder.encode(['uint64', 'uint64', 'uint64'], [6_000_000_000n, 0n, 0n]));
    // position: long 0.19 BTC (szDecimals 5), mark $51,437.4 -> raw 514374
    await pos.setResponse(coder.encode(['int64', 'uint64', 'int64', 'uint32', 'bool'], [19000n, 0n, 0n, 20, false]));
    await mark.setResponse(coder.encode(['uint64'], [514374n]));

    const st = await vault.guardStatus();
    assert.equal(st.need, true);
    assert.equal(st.maintenance, 125_000_000n);
    assert.equal(st.reserveNtl, 60_000_000n);

    const before = await writer.count();
    const rc = await (await vault.connect(keeper).guard()).wait();
    console.log('      guard gas:', rc.gasUsed.toString());
    // reserve (60) < topUp (100): moves 60 to perp, then trims 25% with a reduce-only IOC sell
    assert.equal(await writer.count(), before + 2n);
    const t = decodeAction(await writer.actions(before));
    assert.equal(t.id, 7);
    assert.deepEqual([...coder.decode(['uint64', 'bool'], t.data)], [60_000_000n, true]);
    const o = decodeAction(await writer.actions(before + 1n));
    assert.equal(o.id, 1);
    const f = coder.decode(['uint32', 'bool', 'uint64', 'uint64', 'bool', 'uint8', 'uint128'], o.data);
    // 1% below 51437.4 = 50923.026 -> raw 509230 -> 5 sig figs 509230 (5 digits after trim) -> $50,923.0
    assert.equal(f[1], false);              // sell to close long
    assert.equal(f[2], 5092300000000n);    // 50923.0 * 1e8
    assert.equal(f[3], 4750n * 1000n);     // 0.0475 BTC * 1e8 = 4,750,000
    assert.equal(f[4], true);              // reduce only
    assert.equal(f[5], 3n);                // IOC
    assert.equal(await token.balanceOf(keeper.address), 10n);

    await assert.rejects(vault.connect(keeper).guard(), /cooldown/);
    await network.provider.send('evm_increaseTime', [61]);
    await network.provider.send('evm_mine', []);
    await summary.setResponse(coder.encode(['int64', 'uint64', 'uint64', 'int64'], [900_000_000n, 500_000_000n, 10_000_000_000n, 0n]));
    await assert.rejects(vault.connect(keeper).guard(), /healthy/);
  });

  it('withdraws ERC20 and HYPE on HyperEVM with a signature', async () => {
    const token = await (await ethers.getContractFactory('MockERC20')).deploy();
    await token.mint(await vault.getAddress(), 500n);
    await (await exec(5, ['address', 'address', 'uint256'], [await token.getAddress(), user.address, 200n])).wait();
    assert.equal(await token.balanceOf(user.address), 200n);
    await (await keeper.sendTransaction({ to: await vault.getAddress(), value: ethers.parseEther('1') })).wait();
    const balBefore = await ethers.provider.getBalance(user.address);
    await (await exec(5, ['address', 'address', 'uint256'], [ethers.ZeroAddress, user.address, ethers.parseEther('0.4')])).wait();
    assert.equal((await ethers.provider.getBalance(user.address)) - balBefore, ethers.parseEther('0.4'));
  });

  it('sends spot USDC out on HyperCore', async () => {
    const before = await writer.count();
    await (await exec(2, ['address', 'uint64', 'uint64'], [user.address, 0n, 1_000_000_000n])).wait();
    const a = decodeAction(await writer.actions(before));
    assert.equal(a.id, 6);
    assert.deepEqual([...coder.decode(['address', 'uint64', 'uint64'], a.data)], [user.address, 0n, 1_000_000_000n]);
  });
});
