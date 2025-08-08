# Iteration 01: HTX Linear Perpetual Feed Handler

**Parent:** [ROOT_PROMPT.md](../../../ROOT_PROMPT.md)  
**Started:** 2025-07-25  
**Completed:** 2025-07-25  
**Status:** Complete

## Goals
- [x] Implement minimal WebSocket connection to HTX linear swap stream
- [x] Handle BBO (best bid/offer) subscription for CLI-specified symbol
- [x] Implement heartbeat (ping/pong) mechanism per HTX specs
- [x] Create reconnection logic with exponential backoff
- [x] Output normalized BBO data to stdout

## Deliverables
- [x] Feed handler implementation (main.py)
- [x] Architecture documentation (docs/architecture/overview.md)
- [x] API documentation (docs/api/htx-websocket.md)
- [x] Setup guide (docs/implementation/setup.md)

## Design Decisions
- **WebSocket Library**: Using standard `websockets` library for asyncio compatibility
- **Data Structure**: namedtuple for BBO data (lightweight, immutable)
- **Heartbeat**: Separate asyncio task to ensure non-blocking operation
- **Reconnection**: Exponential backoff (1s, 2s, 4s... max 30s)
- **Error Handling**: Comprehensive exception catching with stderr output

## Progress Log
| Date | Progress | Blockers |
|------|----------|----------|
| 2025-07-25 | Created implementation plan and tradeoff analysis | None |
| 2025-07-25 | Implemented core feed handler with all requirements | None |
| 2025-07-25 | Modified to print subscription success messages | None |
| 2025-07-25 | Fixed gzip decompression for HTX messages | None |
| 2025-07-25 | Fixed WebSocket heartbeat handler attribute error | None |
| 2025-07-25 | Added automatic symbol format conversion (XXXUSDT → XXX-USDT) | None |
| 2025-07-25 | Optimized deserialization: replaced json with orjson, removed BBO namedtuple allocation | None |
| 2025-07-25 | Fixed orjson encoding: WebSocket.send() requires string, not bytes - added .decode('utf-8') | None |

## Technical Specifications
### Performance Optimizations
- orjson for 2-3x faster JSON parsing (note: requires .decode('utf-8') for WebSocket.send())
- Direct field access without intermediate BBO object allocation
- Single timestamp call per message
- Direct string formatting to stdout
- Async message processing without blocking

### Connection Parameters
- URL: `wss://api.hbdm.com/linear-swap-ws`
- Subscription format: `market.{SYMBOL}.bbo` (where SYMBOL is in XXX-USDT format)
- Symbol conversion: XXXUSDT input automatically converted to XXX-USDT
- Message compression: Gzip (automatically handled)
- Heartbeat interval: HTX sends ping every ~5s, we check every 3s

### Output Format
```
(received=1724211123456, ts=1724211123456, symbol='BTC-USDT', bid_px=115562.6, bid_qty=9502, ask_px=115562.7, ask_qty=7007, exchange='HTX')
```

## Next Steps
- Performance profiling and optimization
- Consider adding metrics collection
- Evaluate need for connection pooling in future iterations

## Related Documents
- [Architecture Overview](../../architecture/overview.md) - System design
- [HTX WebSocket API](../../api/htx-websocket.md) - API documentation
- [Setup Guide](../../implementation/setup.md) - Installation instructions

---
*Part of the [V7 Project](../../../ROOT_PROMPT.md)*