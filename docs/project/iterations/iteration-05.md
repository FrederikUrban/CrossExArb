# Iteration 05 - HTX WebSocket Order Execution

**Parent:** [ROOT_PROMPT.md](../../../ROOT_PROMPT.md)  
**Created:** 2025-07-28  
**Last Updated:** 2025-07-28  
**Status:** Complete

## Purpose
Implement HTX WebSocket Cross Order execution logic with ultra-low latency focus, enabling market order placement via WebSocket trading endpoint.

## Implementation Summary

### Architecture Decisions
1. **Separate Trading Client**: Created dedicated `HTXOrderClient` instead of mixing with market data
2. **Fire-and-Forget Pattern**: Async order placement returns immediately with client_order_id
3. **No Heartbeat Task**: HTX sends pings; we only respond with pongs (no client-initiated heartbeat)
4. **Metadata Integration**: Reuses existing symbol metadata for leverage and precision

### Key Features
- WebSocket connection to `wss://api.hbdm.vn/linear-swap-trade`
- HMAC-SHA256 authentication matching REST API pattern
- Market orders only with automatic max leverage
- Automatic reconnection with exponential backoff
- Debug logging for all WebSocket messages including ping/pong
- Volume fixed at 10 contracts for testing

### Order Flow
```
1. place_market_order() → Generate client_order_id → Send order → Return ID (non-blocking)
2. Exchange processes order asynchronously
3. _receive_task() handles response in background
4. Order confirmations logged with status and exchange order_id
```

### Performance Characteristics
- **Sub-millisecond order serialization**: Using standard json (orjson incompatible with HTX)
- **Zero blocking**: Fully async with fire-and-forget pattern
- **Minimal overhead**: Direct field access, no abstractions
- **Lock-free logging**: Integrated with existing high-performance logger
- **Immediate auth response**: ~20ms round-trip for authentication
- **Optimized Implementation** (as of 2025-01-29):
  - Message pool operations: ~1.12 microseconds
  - Pre-allocated message dictionaries with lock-free deque
  - TCP_NODELAY enabled for minimum latency
  - Connection health monitoring with 2-second idle detection
  - See [order-executor-latency-optimization.md](../../optimization/order-executor-latency-optimization.md)

## Testing Instructions
```bash
# Test with MUSDT (M-USDT) symbol
python3 htx_order_client.py MUSDT

# Expected behavior:
# 1. Connects and authenticates
# 2. Places long and short market orders (10 contracts each)
# 3. Waits 10 seconds
# 4. Closes both positions
# 5. Shuts down cleanly
```

## Future Goals

### Immediate Next Steps
1. **Implement receiving endpoint** for order status updates and fills
2. **Add position tracking** to maintain current exposure
3. **Set USDT price of order in constant** and recalculate to volume for order
4. **Add latency measuring for RTT** (round-trip time) of order placement
5. **Optimize message encoding** - Investigate why HTX rejects orjson-encoded messages and find high-performance alternative

### Long Term  
1. **Latency monitoring** and optimization
2. **Circuit breakers** and kill switches
3. **Migrated to `wss://api.hbdm.vn`** endpoint for improved stability

## Known Limitations
- No order status tracking beyond initial response
- No partial fill handling
- Single symbol operation only
- No position size validation
- No balance/margin checks
- Using standard json.dumps() instead of orjson for compatibility (performance impact)

## Files Modified
- Created `/htx_order_client.py` - WebSocket order execution client
- Created `/docs/project/iterations/iteration-05.md` - This documentation

## Implementation Notes

### Critical Fix: JSON Encoding Issue
HTX WebSocket server closes connections when receiving orjson-encoded messages. The issue was discovered during debugging:
- **Problem**: Using `orjson.dumps()` causes immediate connection closure after authentication
- **Solution**: Switch to standard `json.dumps()` for all outgoing WebSocket messages
- **Impact**: Slight performance degradation but ensures compatibility
- **Root Cause**: HTX server likely expects specific JSON formatting that orjson doesn't provide

### Authentication Flow
1. Connect to WebSocket endpoint
2. Wait 100ms for connection stabilization
3. Send auth message with HMAC-SHA256 signature
4. Receive auth response within ~20ms (gzip compressed)
5. Check err-code=0 for success

### Message Compression
All HTX WebSocket messages are gzip compressed. The client automatically:
- Detects gzip magic bytes (0x1f 0x8b)
- Decompresses incoming messages
- Handles both compressed and uncompressed messages gracefully

## Related Documents
- [Iteration 03](iteration-03.md) - HTX Endpoint Optimization
- [Iteration 04](iteration-04.md) - HTX Symbol Metadata Implementation
- [Architecture Overview](../../architecture/overview.md) - System design
- [HTX WebSocket API](../../api/htx-websocket.md) - Market data WebSocket docs

---
*Part of the [V7 Project](../../../ROOT_PROMPT.md)*