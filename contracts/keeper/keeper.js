// QuantumGuard keeper: watches every vault from the factory and calls guard() when one is near liquidation.
//   $env:RPC_URL = "https://rpc.hyperliquid-testnet.xyz/evm"
//   $env:FACTORY = "0x..."
//   $env:KEEPER_PRIVATE_KEY = "0x..."   (a wallet with a little HYPE for gas)
//   node keeper/keeper.js
const { ethers } = require('ethers');

const RPC_URL = process.env.RPC_URL || 'https://rpc.hyperliquid-testnet.xyz/evm';
const FACTORY = process.env.FACTORY;
const KEY = process.env.KEEPER_PRIVATE_KEY;
const POLL_MS = Number(process.env.POLL_MS || 5000);

const FACTORY_ABI = ['function vaultsCount() view returns (uint256)', 'function vaults(uint256) view returns (address)'];
const VAULT_ABI = [
  'function guardStatus() view returns (bool need, int64 accountValue, uint64 maintenance, uint64 reserveNtl, uint64 ntlPos)',
  'function guardConfig() view returns (bool enabled, uint16 perp, uint8 szDecimals, uint8 maxLeverage, uint32 triggerBps, uint64 topUpNtl, uint16 trimBps, uint16 slippageBps, uint32 cooldown, address rewardToken, uint96 rewardAmount)',
  'function lastGuardAt() view returns (uint64)',
  'function guard()'
];

if (!FACTORY || !KEY) {
  console.error('Set FACTORY and KEEPER_PRIVATE_KEY.');
  process.exit(1);
}

const provider = new ethers.JsonRpcProvider(RPC_URL);
const wallet = new ethers.Wallet(KEY, provider);
const factory = new ethers.Contract(FACTORY, FACTORY_ABI, provider);
const usd = v => '$' + (Number(v) / 1e6).toFixed(2);
let vaults = [];

async function refreshVaults() {
  const n = Number(await factory.vaultsCount());
  for (let i = vaults.length; i < n; i++) vaults.push(await factory.vaults(i));
}

async function check(addr) {
  const v = new ethers.Contract(addr, VAULT_ABI, wallet);
  const cfg = await v.guardConfig();
  if (!cfg.enabled) return;
  const [st, last, block] = await Promise.all([v.guardStatus(), v.lastGuardAt(), provider.getBlock('latest')]);
  if (!st.need) return;
  if (BigInt(block.timestamp) < last + BigInt(cfg.cooldown)) return;
  console.log(`[${new Date().toISOString()}] ${addr} at risk: value ${usd(st.accountValue)} vs maintenance ${usd(st.maintenance)}, reserve ${usd(st.reserveNtl)}. Saving…`);
  try {
    const tx = await v.guard();
    const rc = await tx.wait();
    console.log(`  saved in ${tx.hash} (gas ${rc.gasUsed})`);
  } catch (e) {
    console.log(`  guard failed: ${e.shortMessage || e.message}`);
  }
}

async function tick() {
  try {
    await refreshVaults();
    for (const a of vaults) await check(a).catch(e => console.log(`  ${a}: ${e.shortMessage || e.message}`));
  } catch (e) {
    console.log('tick error:', e.shortMessage || e.message);
  }
  setTimeout(tick, POLL_MS);
}

console.log(`QuantumGuard keeper ${wallet.address} watching factory ${FACTORY} on ${RPC_URL}`);
tick();
