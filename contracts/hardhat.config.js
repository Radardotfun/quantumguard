require('@nomicfoundation/hardhat-ethers');

const accounts = process.env.DEPLOYER_PRIVATE_KEY ? [process.env.DEPLOYER_PRIVATE_KEY] : [];

/** @type import('hardhat/config').HardhatUserConfig */
module.exports = {
  solidity: {
    version: '0.8.24',
    settings: { optimizer: { enabled: true, runs: 1 }, evmVersion: 'paris' }
  },
  networks: {
    hyperevmTestnet: { url: 'https://rpc.hyperliquid-testnet.xyz/evm', chainId: 998, accounts },
    hyperevm: { url: 'https://rpc.hyperliquid.xyz/evm', chainId: 999, accounts }
  }
};
