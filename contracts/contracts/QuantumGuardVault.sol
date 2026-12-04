// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {QGStorage, GuardConfig} from "./QGStorage.sol";
import {HyperCore} from "./HyperCore.sol";

interface IWotsVerifier {
    function recoverPkHash(bytes32 message, bytes32[67] calldata sig) external pure returns (bytes32);
}

interface IERC20Min {
    function transfer(address to, uint256 amount) external returns (bool);
    function balanceOf(address who) external view returns (uint256);
}

/// @title QuantumGuard vault
/// @notice Holds a Hyperliquid perp account that has no private key. The only way to move
///         funds or trade is a Winternitz one-time signature, which depends on keccak256 alone.
///         Every action rotates to the next one-time key. Anyone can call `guard()` to move
///         reserve USDC into perp margin, or trim the position, when it nears liquidation.
/// @dev Deployed as EIP-1167 clones by QuantumGuardFactory. Verifier and actions module are
///      immutables in the implementation code, so every clone shares them.
contract QuantumGuardVault is QGStorage {
    bytes32 public constant DOMAIN = keccak256("QuantumGuard/v1");

    address public immutable verifier;
    address public immutable actions;

    event Initialized(bytes32 pkHash);
    event Executed(uint64 indexed nonce, uint8 indexed kind, bytes32 nextPkHash);
    event Guarded(address indexed keeper, int64 accountValue, uint64 maintenance, uint64 toppedUpNtl, uint64 trimmedSz);

    constructor(address _verifier, address _actions) {
        require(_verifier.code.length > 0 && _actions.code.length > 0, "QG: deps");
        verifier = _verifier;
        actions = _actions;
        _initialized = true; // lock the implementation; clones are initialized by the factory
    }

    receive() external payable {}

    function initialize(bytes32 _pkHash) external {
        require(!_initialized, "QG: initialized");
        require(_pkHash != bytes32(0), "QG: empty key");
        _initialized = true;
        pkHash = _pkHash;
        emit Initialized(_pkHash);
    }

    // ------------------------------------------------------------------ owner actions

    /// @notice The digest the owner's current one-time key must sign for the next action.
    function actionDigest(uint8 kind, bytes calldata params, bytes32 nextPkHash) public view returns (bytes32) {
        return keccak256(abi.encode(DOMAIN, block.chainid, address(this), nonce, kind, keccak256(params), nextPkHash));
    }

    /// @notice Runs one owner action authorised by a Winternitz signature, then rotates the key.
    function execute(uint8 kind, bytes calldata params, bytes32[67] calldata sig, bytes32 nextPkHash) external {
        require(nextPkHash != bytes32(0) && nextPkHash != pkHash, "QG: bad next key");
        bytes32 digest = actionDigest(kind, params, nextPkHash);
        require(IWotsVerifier(verifier).recoverPkHash(digest, sig) == pkHash, "QG: bad signature");

        uint64 n = nonce;
        pkHash = nextPkHash;
        nonce = n + 1;

        (bool ok, bytes memory ret) = actions.delegatecall(abi.encodeWithSignature("run(uint8,bytes)", kind, params));
        if (!ok) {
            assembly {
                revert(add(ret, 32), mload(ret))
            }
        }
        emit Executed(n, kind, nextPkHash);
    }

    // ------------------------------------------------------------------ guard

    /// @notice Whether the vault's perp account is close enough to liquidation for `guard()`.
    function guardStatus()
        public
        view
        returns (bool need, int64 accountValue, uint64 maintenance, uint64 reserveNtl, uint64 ntlPos)
    {
        GuardConfig memory g = guardConfig;
        if (!g.enabled) return (false, 0, 0, 0, 0);
        HyperCore.AccountMarginSummary memory s = HyperCore.accountMarginSummary(0, address(this));
        HyperCore.SpotBalance memory b = HyperCore.spotBalance(address(this), HyperCore.USDC_TOKEN);
        accountValue = s.accountValue;
        ntlPos = s.ntlPos;
        maintenance = s.ntlPos / (2 * uint64(g.maxLeverage));
        reserveNtl = b.total > b.hold ? (b.total - b.hold) / HyperCore.SPOT_WEI_PER_NTL : 0;
        need = s.ntlPos > 0 && int256(accountValue) * 10000 <= int256(uint256(maintenance)) * int256(uint256(g.triggerBps));
    }

    /// @notice Anyone can call. Moves reserve into margin, or trims the position if reserve is short.
    function guard() external {
        GuardConfig memory g = guardConfig;
        require(g.enabled, "QG: guard off");
        require(block.timestamp >= uint256(lastGuardAt) + g.cooldown, "QG: cooldown");
        (bool need, int64 av, uint64 mm, uint64 reserve, ) = guardStatus();
        require(need, "QG: healthy");
        lastGuardAt = uint64(block.timestamp);

        uint64 topped;
        if (reserve > 0 && g.topUpNtl > 0) {
            topped = reserve < g.topUpNtl ? reserve : g.topUpNtl;
            HyperCore.send(HyperCore.ACTION_USD_CLASS_TRANSFER, abi.encode(topped, true));
        }
        uint64 trimmed;
        if (topped < g.topUpNtl && g.trimBps > 0) {
            trimmed = _trim(g);
        }
        require(topped > 0 || trimmed > 0, "QG: nothing to do");

        _payKeeper(g);
        emit Guarded(msg.sender, av, mm, topped, trimmed);
    }

    function _trim(GuardConfig memory g) internal returns (uint64 cut) {
        HyperCore.Position memory p = HyperCore.position(address(this), g.perp);
        if (p.szi == 0) return 0;
        bool isLong = p.szi > 0;
        uint64 absSz = uint64(isLong ? p.szi : -p.szi);
        cut = uint64((uint256(absSz) * g.trimBps) / 10000);
        if (cut == 0) return 0;

        uint256 px = HyperCore.markPx(uint32(g.perp)); // scaled 10^(6 - szDecimals)
        uint256 lim = isLong ? (px * (10000 - g.slippageBps)) / 10000 : (px * (10000 + g.slippageBps)) / 10000;
        lim = _fiveSigFigs(lim, !isLong);
        uint64 limitPx = uint64(lim * 10 ** (2 + uint256(g.szDecimals)));   // -> 1e8 scale
        uint64 sz = uint64(uint256(cut) * 10 ** (8 - uint256(g.szDecimals))); // -> 1e8 scale
        HyperCore.send(
            HyperCore.ACTION_LIMIT_ORDER,
            abi.encode(uint32(g.perp), !isLong, limitPx, sz, true, HyperCore.TIF_IOC, uint128(0))
        );
    }

    /// @dev Hyperliquid prices allow at most 5 significant figures.
    function _fiveSigFigs(uint256 v, bool roundUp) internal pure returns (uint256) {
        uint256 d;
        for (uint256 t = v; t > 0; t /= 10) d++;
        if (d <= 5) return v;
        uint256 f = 10 ** (d - 5);
        uint256 r = (v / f) * f;
        if (roundUp && r < v) r += f;
        return r;
    }

    function _payKeeper(GuardConfig memory g) internal {
        if (g.rewardToken == address(0) || g.rewardAmount == 0) return;
        if (IERC20Min(g.rewardToken).balanceOf(address(this)) < g.rewardAmount) return;
        // best effort: a failing reward token never blocks a save
        (bool ok, ) = g.rewardToken.call(abi.encodeWithSelector(IERC20Min.transfer.selector, msg.sender, uint256(g.rewardAmount)));
        ok;
    }
}
