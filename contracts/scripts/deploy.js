// Deploys the vault implementation and the factory.
//   $env:DEPLOYER_PRIVATE_KEY = "0x..."   (a wallet with a little HYPE for gas on HyperEVM)
//   npx hardhat run scripts/deploy.js --network hyperevmTestnet
const fs = require('node:fs');
const path = require('node:path');
const hre = require('hardhat');

async function main() {
  const [deployer] = await hre.ethers.getSigners();
  if (!deployer) throw new Error('Set DEPLOYER_PRIVATE_KEY first.');
  const net = await hre.ethers.provider.getNetwork();
  console.log(`Deployer ${deployer.address} on chain ${net.chainId}`);

  const Verifier = await hre.ethers.getContractFactory('WotsVerifier');
  const verifier = await Verifier.deploy();
  const verRc = await verifier.deploymentTransaction().wait();
  console.log(`W-OTS verifier ${await verifier.getAddress()} (gas ${verRc.gasUsed})`);

  const Actions = await hre.ethers.getContractFactory('QuantumGuardActions');
  const actions = await Actions.deploy();
  const actRc = await actions.deploymentTransaction().wait();
  console.log(`Actions module ${await actions.getAddress()} (gas ${actRc.gasUsed})`);

  const Vault = await hre.ethers.getContractFactory('QuantumGuardVault');
  const impl = await Vault.deploy(await verifier.getAddress(), await actions.getAddress());
  const implRc = await impl.deploymentTransaction().wait();
  console.log(`Vault implementation ${await impl.getAddress()} (gas ${implRc.gasUsed})`);

  const Factory = await hre.ethers.getContractFactory('QuantumGuardFactory');
  const factory = await Factory.deploy(await impl.getAddress());
  const facRc = await factory.deploymentTransaction().wait();
  console.log(`Factory ${await factory.getAddress()} (gas ${facRc.gasUsed})`);

  const out = {
    chainId: Number(net.chainId),
    verifier: await verifier.getAddress(),
    actions: await actions.getAddress(),
    implementation: await impl.getAddress(),
    factory: await factory.getAddress(),
    deployedAtBlock: facRc.blockNumber,
    deployedAt: new Date().toISOString()
  };
  const dir = path.join(__dirname, '..', 'deployments');
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, `${hre.network.name}.json`), JSON.stringify(out, null, 2));
  console.log(`\nSaved deployments/${hre.network.name}.json`);
  console.log(`Paste into the app's QNTG_DEPLOYMENTS: ${out.chainId}: { factory: '${out.factory}', fromBlock: ${out.deployedAtBlock} }`);
}

main().catch(e => { console.error(e); process.exitCode = 1; });
