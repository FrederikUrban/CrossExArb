# Binance WebSocket API Integration

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-29  
**Last Updated:** 2025-07-29  
**Status:** Final

## Purpose
Document the Binance futures WebSocket API integration for BBO (Best Bid/Offer) data streaming, following the same architectural patterns as the HTX implementation.

## API Endpoint

**Futures WebSocket Endpoint:**
```
wss://fstream.binance.com/ws/{symbol}@bookTicker
```

**Parameters:**
- `symbol`: Contract symbol in lowercase format (e.g., "btcusdt", "ethusdt")
- Stream type: `@bookTicker` for real-time best bid/ask updates

## Connection Protocol

### 1. WebSocket Connection
- Direct WebSocket connection with TLS encryption
- URL-based subscription (no separate subscription message needed)
- Reuses optimized TCP settings from HTX implementation

### 2. Symbol Format Conversion
The handler automatically converts various input formats:
- `BTCUSDT` → `btcusdt` (for Binance API)
- `BTC-USDT` → `btcusdt` (for Binance API)
- Output format maintains consistency: `BTC-USDT`

### 3. Connection Characteristics
- No compression (unlike HTX's gzip)
- Plain JSON messages
- Automatic reconnection with exponential backoff (1s → 30s)

## Message Format

### BookTicker Event
```json
{
  "e": "bookTicker",      // Event type
  "u": 400900217,         // Order book updateId
  "E": 1568014460893,     // Event time
  "T": 1568014460891,     // Transaction time
  "s": "BTCUSDT",         // Symbol
  "b": "25.35190000",     // Best bid price
  "B": "31.21000000",     // Best bid quantity
  "a": "25.36520000",     // Best ask price
  "A": "40.66000000"      // Best ask quantity
}
```

### Error Messages
```json
{
  "code": -1121,
  "msg": "Invalid symbol."
}
```

Common error codes:
- `-1121`: Invalid symbol (symbol doesn't exist on Binance)

## Heartbeat Protocol

### Ping/Pong Mechanism
- Binance sends ping frames every 3 minutes
- Client must respond with pong within 10 minutes
- Implementation sends unsolicited pong every 2 minutes as safety margin

### Connection Health
- WebSocket ping interval: 180 seconds
- Ping timeout: 60 seconds
- Automatic reconnection on connection loss

## Normalized Output Format

The handler outputs the same BBO format as HTX for consistency:

```
(received=1753790265494, ts=1753790265492, symbol='BTC-USDT', bid_px=118516.5, bid_qty=14.531, ask_px=118516.6, ask_qty=3.898, exchange='BINANCE')
```

**Field Mapping:**
- `received`: Client-side timestamp (ms)
- `ts`: Exchange transaction time (`T` field)
- `symbol`: Normalized symbol format (e.g., 'BTC-USDT')
- `bid_px`: Best bid price (converted to float)
- `bid_qty`: Best bid quantity (converted to float)
- `ask_px`: Best ask price (converted to float)
- `ask_qty`: Best ask quantity (converted to float)
- `exchange`: Fixed value 'BINANCE'

## Implementation Design

### Key Design Decisions
1. **Minimal Dependencies**: Only websockets, orjson, asyncio
2. **Reuse Infrastructure**: Uses same logger, optimized websocket creation
3. **Consistent Interface**: Same class structure as HTXFeedHandler
4. **Error Resilience**: Handles invalid symbols gracefully

### Performance Characteristics
- No decompression overhead (plain JSON)
- Direct field extraction without intermediate objects
- Single timestamp call per message
- Lock-free message processing

## Error Handling

### Connection Errors
- Exponential backoff: 1s, 2s, 4s, 8s, 16s, 30s (max)
- Automatic reconnection attempts
- Clear logging of connection failures

### Invalid Symbols
- Detects error code -1121
- Logs error and stops reconnection attempts
- Allows HTX feed to continue independently

### Message Errors
- JSON decode errors logged
- Unknown event types logged at debug level
- Malformed messages handled gracefully

## Testing

### Test with Valid Symbol
```bash
python3 main.py BTCUSDT
# Both HTX and Binance feeds will start
# Check logs for: exchange='BINANCE'
```

### Test with HTX-Only Symbol
```bash
python3 main.py MUSDT
# HTX feed continues normally
# Binance logs error and stops
```

### Expected Output Pattern
```
2025-07-29 12:01:28.010 INFO     [FEED_HANDLER]       Binance: Connecting to wss://fstream.binance.com/ws/btcusdt@bookTicker
2025-07-29 12:01:28.058 INFO     [FEED_HANDLER]       Binance WebSocket connected with TCP optimizations
2025-07-29 12:01:28.059 INFO     [FEED_HANDLER]       Binance: Subscribed to btcusdt@bookTicker via URL
```

## Comparison with HTX Implementation

| Feature | HTX | Binance |
|---------|-----|---------|
| Compression | Gzip required | None |
| Subscription | JSON message after connect | URL-based |
| Heartbeat | 5-second ping/pong | 3-minute ping frames |
| Symbol Format | BTC-USDT (uppercase, dash) | btcusdt (lowercase, no dash) |
| Message Wrapper | `ch`/`tick` structure | Direct event objects |
| Timestamp Fields | `ts` only | `E` (event), `T` (transaction) |
| Error Format | Status in response | Code/msg format |

## Rate Limits
- No explicit connection limits for individual streams
- Maximum 1024 WebSocket connections per IP
- No message rate limits for market data

## Related Documents
- [HTX WebSocket API](htx-websocket.md) - Comparison implementation
- [Architecture Overview](../architecture/overview.md) - System design
- [Setup Guide](../implementation/setup.md) - Installation instructions
- [Binance Official Docs](https://binance-docs.github.io/apidocs/futures/en/#websocket-market-streams) - External reference

---
*Part of the [V7 Project](../../ROOT_PROMPT.md)*