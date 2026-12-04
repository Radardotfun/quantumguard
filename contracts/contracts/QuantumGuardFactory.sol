// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {QuantumGuardVault} from "./QuantumGuardVault.sol";

/// @title QuantumGuard factory
/// @notice Deploys vaults as EIP-1167 minimal clones (cheap enough for HyperEVM small blocks).
contract QuantumGuardFactory {
    address public immutable implementation;
    address[] public vaults;

    event VaultCreated(address indexed vault, address indexed creator, bytes32 pkHash);

    constructor(address _implementation) {
        require(_implementation.code.length > 0, "QGF: no implementation");
        implementation = _implementation;
    }

    function createVault(bytes32 pkHash) external returns (address vault) {
        vault = _clone(implementation);
        QuantumGuardVault(payable(vault)).initialize(pkHash);
        vaults.push(vault);
        emit VaultCreated(vault, msg.sender, pkHash);
    }

    function vaultsCount() external view returns (uint256) {
        return vaults.length;
    }

    function _clone(address impl) internal returns (address instance) {
        assembly {
            let ptr := mload(0x40)
            mstore(ptr, 0x3d602d80600a3d3981f3363d3d373d3d3d363d73000000000000000000000000)
            mstore(add(ptr, 0x14), shl(0x60, impl))
            mstore(add(ptr, 0x28), 0x5af43d82803e903d91602b57fd5bf30000000000000000000000000000000000)
            instance := create(0, ptr, 0x37)
        }
        require(instance != address(0), "QGF: clone failed");
    }
}
