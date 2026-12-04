// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {QGStorage, GuardConfig} from "./QGStorage.sol";
import {HyperCore} from "./HyperCore.sol";

interface IERC20Transfer {
    function transfer(address to, uint256 amount) external returns (bool);
}

/// @title QuantumGuard owner actions
/// @notice Only ever runs via delegatecall from a vault, after the vault has verified the
///         owner's Winternitz signature. There is deliberately no "add API wallet" or raw
///         CoreWriter action, so no ECDSA key can ever be attached to a vault's account.
contract QuantumGuardActions is QGStorage {
    uint8 public constant KIND_ORDER = 0;        // (uint32 asset, bool isBuy, uint64 limitPx1e8, uint64 sz1e8, bool reduceOnly, uint8 tif)
    uint8 public constant KIND_USD_CLASS = 1;    // (uint64 ntl1e6, bool toPerp)
    uint8 public constant KIND_SPOT_SEND = 2;    // (address destination, uint64 token, uint64 wei)
    uint8 public constant KIND_CANCEL = 3;       // (uint32 asset, uint64 oid)
    uint8 public constant KIND_SET_GUARD = 4;    // (GuardConfig)
    uint8 public constant KIND_EVM_WITHDRAW = 5; // (address token or 0 for HYPE, address to, uint256 amount)

    address private immutable self;

    event GuardSet(uint16 indexed perp, bool enabled);

    constructor() {
        self = address(this);
    }

    function run(uint8 kind, bytes calldata params) external {
        require(address(this) != self, "QGA: delegatecall only");

        if (kind == KIND_ORDER) {
            (uint32 asset, bool isBuy, uint64 limitPx, uint64 sz, bool reduceOnly, uint8 tif) =
                abi.decode(params, (uint32, bool, uint64, uint64, bool, uint8));
            require(tif >= HyperCore.TIF_ALO && tif <= HyperCore.TIF_IOC, "QGA: tif");
            require(limitPx > 0 && sz > 0, "QGA: order");
            HyperCore.send(HyperCore.ACTION_LIMIT_ORDER, abi.encode(asset, isBuy, limitPx, sz, reduceOnly, tif, uint128(0)));
        } else if (kind == KIND_USD_CLASS) {
            (uint64 ntl, bool toPerp) = abi.decode(params, (uint64, bool));
            require(ntl > 0, "QGA: amount");
            HyperCore.send(HyperCore.ACTION_USD_CLASS_TRANSFER, abi.encode(ntl, toPerp));
        } else if (kind == KIND_SPOT_SEND) {
            (address destination, uint64 token, uint64 amount) = abi.decode(params, (address, uint64, uint64));
            require(destination != address(0) && amount > 0, "QGA: send");
            HyperCore.send(HyperCore.ACTION_SPOT_SEND, abi.encode(destination, token, amount));
        } else if (kind == KIND_CANCEL) {
            (uint32 asset, uint64 oid) = abi.decode(params, (uint32, uint64));
            HyperCore.send(HyperCore.ACTION_CANCEL_BY_OID, abi.encode(asset, oid));
        } else if (kind == KIND_SET_GUARD) {
            GuardConfig memory g = abi.decode(params, (GuardConfig));
            require(g.triggerBps >= 10000 && g.triggerBps <= 100000, "QGA: trigger");
            require(g.trimBps <= 10000 && g.slippageBps <= 2000, "QGA: bps");
            require(g.maxLeverage > 0 && g.szDecimals <= 8, "QGA: asset");
            guardConfig = g;
            emit GuardSet(g.perp, g.enabled);
        } else if (kind == KIND_EVM_WITHDRAW) {
            (address token, address to, uint256 amount) = abi.decode(params, (address, address, uint256));
            require(to != address(0) && amount > 0, "QGA: withdraw");
            if (token == address(0)) {
                (bool ok, ) = payable(to).call{value: amount}("");
                require(ok, "QGA: HYPE transfer");
            } else {
                require(IERC20Transfer(token).transfer(to, amount), "QGA: token transfer");
            }
        } else {
            revert("QG: unknown kind");
        }
    }
}
