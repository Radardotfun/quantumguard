const hre = require('hardhat');
(async () => {
  const dep = async (name, ...args) => { const c = await (await hre.ethers.getContractFactory(name)).deploy(...args); const r = await c.deploymentTransaction().wait(); console.log(name.padEnd(22), 'deploy gas', r.gasUsed.toString()); return c; };
  const w = await dep('WotsVerifier');
  const a = await dep('QuantumGuardActions');
  const v = await dep('QuantumGuardVault', await w.getAddress(), await a.getAddress());
  await dep('QuantumGuardFactory', await v.getAddress());
})();
