// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @notice Guard settings, chosen by the vault owner.
struct GuardConfig {
    bool enabled;
    uint16 perp;          // perp asset index on HyperCore
    uint8 szDecimals;     // of that perp
    uint8 maxLeverage;    // of that perp; maintenance margin = 1 / (2 * maxLeverage)
    uint32 triggerBps;    // act when account value <= maintenance * triggerBps / 10000 (>= 10000)
    uint64 topUpNtl;      // max USDC (6 decimals) moved spot -> perp per save
    uint16 trimBps;       // share of position closed when reserve can't cover the top-up
    uint16 slippageBps;   // limit price distance from mark for the trim order
    uint32 cooldown;      // seconds between saves
    address rewardToken;  // optional keeper reward (ERC20 on HyperEVM), 0 = none
    uint96 rewardAmount;
}

/// @dev Shared storage layout for the vault and its delegatecalled actions module. Append only.
abstract contract QGStorage {
    bytes32 public pkHash;
    uint64 public nonce;
    bool internal _initialized;
    GuardConfig public guardConfig;
    uint64 public lastGuardAt;
}
