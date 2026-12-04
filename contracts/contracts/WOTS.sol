// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title Winternitz one-time signatures (w = 16) over keccak256
/// @notice 64 message nibbles + 3 checksum nibbles = 67 hash chains of length 15.
///         Security rests only on keccak256 (preimage / second-preimage resistance),
///         which is believed to hold against quantum computers. Each key signs ONCE.
/// @dev Chain step: H(x, i, j) = keccak256(abi.encodePacked(bytes32 x, uint16 i, uint8 j)).
///      Mirrors lib/wots.js exactly.
library WOTS {
    uint256 internal constant LEN = 67;
    uint256 internal constant STEPS = 15;

    /// @dev Applies `steps` chain steps to `x` on chain `i`, starting at position `from`.
    function chain(bytes32 x, uint256 i, uint256 from, uint256 steps) internal pure returns (bytes32 r) {
        assembly {
            r := x
            let end := add(from, steps)
            for { let j := from } lt(j, end) { j := add(j, 1) } {
                mstore(0x00, r)
                mstore8(0x20, and(shr(8, i), 0xff))
                mstore8(0x21, and(i, 0xff))
                mstore8(0x22, and(j, 0xff))
                r := keccak256(0x00, 0x23)
            }
        }
    }

    /// @dev Base-16 digits of the message followed by a 3-digit checksum.
    function digits(bytes32 m) internal pure returns (uint8[67] memory d) {
        uint256 csum;
        for (uint256 i = 0; i < 32; i++) {
            uint8 b = uint8(m[i]);
            uint8 hi = b >> 4;
            uint8 lo = b & 0x0f;
            d[2 * i] = hi;
            d[2 * i + 1] = lo;
            csum += 30 - hi - lo;
        }
        d[64] = uint8((csum >> 8) & 0x0f);
        d[65] = uint8((csum >> 4) & 0x0f);
        d[66] = uint8(csum & 0x0f);
    }

    /// @notice Recomputes the public key hash a signature commits to.
    function recoverPkHash(bytes32 m, bytes32[67] calldata sig) internal pure returns (bytes32) {
        uint8[67] memory d = digits(m);
        bytes32[67] memory ends;
        for (uint256 i = 0; i < LEN; i++) {
            ends[i] = chain(sig[i], i, d[i], STEPS - d[i]);
        }
        return keccak256(abi.encodePacked(ends));
    }
}
