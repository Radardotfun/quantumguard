# QuantumGuard ($QNTG) — keyless post-quantum perp vault for Hyperliquid

A vault is an EIP-1167 clone on HyperEVM. Its Hyperliquid (HyperCore) account belongs to the contract, so **no private key exists for it**. The owner controls it only with **Winternitz one-time signatures** (hash-based, keccak256), rotating to a new key after every action. Anyone can call `guard()` to move reserve USDC into perp margin, or trim the position, when it nears liquidation.

| Contract | Role |
|---|---|
| `WotsVerifier` | Verifies Winternitz (w=16, 67 chains) signatures |
| `QuantumGuardActions` | Owner actions, run by the vault via `delegatecall` (orders, margin moves, spot send, cancel, guard settings, HyperEVM withdraw). No API-wallet or raw CoreWriter action exists. |
| `QuantumGuardVault` | Implementation: signature check + key rotation, `guard()` using HyperCore read precompiles |
| `QuantumGuardFactory` | `createVault(pkHash)` deploys a clone |

All deploys fit HyperEVM small blocks (largest ≈ 1.70M gas).

## Test

```powershell
npm install
npx hardhat test
```

## Deploy (testnet first)

```powershell
$env:DEPLOYER_PRIVATE_KEY = "<your deployer key>"
npx hardhat run scripts/deploy.js --network hyperevmTestnet
```

Paste the printed `factory` and `fromBlock` into `QNTG_DEPLOYMENTS` at the bottom of `quantumguard/app.html`, then redeploy the site.

## Run a keeper

```powershell
$env:RPC_URL = "https://rpc.hyperliquid-testnet.xyz/evm"
$env:FACTORY = "<factory address>"
$env:KEEPER_PRIVATE_KEY = "<keeper key with a little HYPE>"
node keeper/keeper.js
```

## Check on testnet before real money

These units come from Hyperliquid's docs and are covered by local tests against mocks, but only HyperCore itself can confirm them:

1. Fund a new vault with a few USDC (Hyperliquid app → Send → vault address).
2. `Move USDC` 1 USDC spot → perp. Confirm the perp balance changes by exactly 1 (perp USD has 6 decimals).
3. Open and close a tiny position. Confirm the size and price land as expected (CoreWriter uses 1e8 units).
4. Turn the guard on with a high trigger (e.g. 10x maintenance) so it fires, run the keeper, and watch the top-up arrive.
5. Withdraw 1 USDC (spot USDC is 8 decimals).

The contracts are unaudited.
