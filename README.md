# QuantumGuard ($QNTG)

**The post-quantum perp vault on Hyperliquid with a built-in liquidation guard.**

Live site: https://qntg.fun

## What it is

- **No private key.** Each vault is a smart contract on HyperEVM, and its Hyperliquid trading account belongs to the contract. There is no ECDSA key for a quantum computer to recover.
- **One-time hash-based signatures.** The owner controls the vault with Winternitz one-time signatures (w=16, keccak256). The vault rotates to a new key after every action.
- **Liquidation guard.** Anyone can call `guard()`. When the position nears liquidation, it moves reserve USDC into perp margin or trims the position.

The $QNTG token launches on Elysium, Hyperliquid's L2. It is separate from the vault. Trading funds never touch the token.

## Repo layout

| Path | What |
|---|---|
| `contracts/` | Hardhat project: Solidity contracts, tests, deploy script, keeper bot |
| `contracts/tools/` | Offline Python renderers for the black hole art and launch video |
| `site/` | Static site (`index.html`) and vault app (`app.html`), deployed on Cloudflare Pages |
| `scripts/set_launch.py` | Fills the token CA and links into the site config |

## Quick start

```bash
cd contracts
npm install
npx hardhat test
```

Deployment and keeper instructions are in [contracts/README.md](contracts/README.md).

## Status

The contracts are **unaudited** and not yet deployed to mainnet. Use at your own risk.
