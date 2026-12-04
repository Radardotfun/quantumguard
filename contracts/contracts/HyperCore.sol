// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface ICoreWriter {
    function sendRawAction(bytes calldata data) external;
}

/// @title Minimal HyperCore bindings for HyperEVM
/// @dev Read precompiles return raw ABI-encoded data. Perp USD values are 6-decimal.
///      Perp size `szi` is scaled by 10^szDecimals, mark price by 10^(6 - szDecimals).
///      Spot USDC (token 0) balances are in wei with 8 decimals.
library HyperCore {
    address internal constant POSITION = 0x0000000000000000000000000000000000000800;
    address internal constant SPOT_BALANCE = 0x0000000000000000000000000000000000000801;
    address internal constant MARK_PX = 0x0000000000000000000000000000000000000806;
    address internal constant ACCOUNT_MARGIN_SUMMARY = 0x000000000000000000000000000000000000080F;
    address internal constant CORE_WRITER = 0x3333333333333333333333333333333333333333;

    uint64 internal constant USDC_TOKEN = 0;
    /// @dev Spot USDC wei (8 decimals) -> perp USD (6 decimals).
    uint64 internal constant SPOT_WEI_PER_NTL = 100;

    uint24 internal constant ACTION_LIMIT_ORDER = 1;
    uint24 internal constant ACTION_SPOT_SEND = 6;
    uint24 internal constant ACTION_USD_CLASS_TRANSFER = 7;
    uint24 internal constant ACTION_CANCEL_BY_OID = 10;

    uint8 internal constant TIF_ALO = 1;
    uint8 internal constant TIF_GTC = 2;
    uint8 internal constant TIF_IOC = 3;

    struct Position {
        int64 szi;
        uint64 entryNtl;
        int64 isolatedRawUsd;
        uint32 leverage;
        bool isIsolated;
    }

    struct SpotBalance {
        uint64 total;
        uint64 hold;
        uint64 entryNtl;
    }

    struct AccountMarginSummary {
        int64 accountValue;
        uint64 marginUsed;
        uint64 ntlPos;
        int64 rawUsd;
    }

    function position(address user, uint16 perp) internal view returns (Position memory) {
        (bool ok, bytes memory res) = POSITION.staticcall(abi.encode(user, perp));
        require(ok, "HC: position");
        return abi.decode(res, (Position));
    }

    function spotBalance(address user, uint64 token) internal view returns (SpotBalance memory) {
        (bool ok, bytes memory res) = SPOT_BALANCE.staticcall(abi.encode(user, token));
        require(ok, "HC: spotBalance");
        return abi.decode(res, (SpotBalance));
    }

    function markPx(uint32 perp) internal view returns (uint64) {
        (bool ok, bytes memory res) = MARK_PX.staticcall(abi.encode(perp));
        require(ok, "HC: markPx");
        return abi.decode(res, (uint64));
    }

    function accountMarginSummary(uint32 perpDex, address user) internal view returns (AccountMarginSummary memory) {
        (bool ok, bytes memory res) = ACCOUNT_MARGIN_SUMMARY.staticcall(abi.encode(perpDex, user));
        require(ok, "HC: marginSummary");
        return abi.decode(res, (AccountMarginSummary));
    }

    /// @dev Raw action = version byte 0x01 | 3-byte big-endian action id | abi-encoded fields.
    function send(uint24 actionId, bytes memory fields) internal {
        ICoreWriter(CORE_WRITER).sendRawAction(abi.encodePacked(uint8(1), actionId, fields));
    }
}
