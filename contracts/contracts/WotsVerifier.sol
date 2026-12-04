// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {WOTS} from "./WOTS.sol";

/// @title Stand-alone Winternitz verifier
/// @notice Split out of the vault so every contract fits HyperEVM's 2M-gas small blocks.
contract WotsVerifier {
    function recoverPkHash(bytes32 message, bytes32[67] calldata sig) external pure returns (bytes32) {
        return WOTS.recoverPkHash(message, sig);
    }
}
