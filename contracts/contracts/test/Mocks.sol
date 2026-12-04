// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @dev Stand-in for a HyperCore read precompile: returns whatever bytes were set.
contract MockPrecompile {
    bytes public response;

    function setResponse(bytes calldata r) external {
        response = r;
    }

    fallback(bytes calldata) external returns (bytes memory) {
        return response;
    }
}

/// @dev Stand-in for CoreWriter: records every raw action.
contract MockCoreWriter {
    event RawAction(address indexed sender, bytes data);
    bytes[] public actions;

    function sendRawAction(bytes calldata data) external {
        actions.push(data);
        emit RawAction(msg.sender, data);
    }

    function count() external view returns (uint256) {
        return actions.length;
    }
}

contract MockERC20 {
    mapping(address => uint256) public balanceOf;

    function mint(address to, uint256 amount) external {
        balanceOf[to] += amount;
    }

    function transfer(address to, uint256 amount) external returns (bool) {
        require(balanceOf[msg.sender] >= amount, "balance");
        balanceOf[msg.sender] -= amount;
        balanceOf[to] += amount;
        return true;
    }
}
