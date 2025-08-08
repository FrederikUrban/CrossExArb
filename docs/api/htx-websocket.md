# HTX WebSocket API Integration

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-25  
**Last Updated:** 2025-07-27  
**Status:** Review

## Purpose
Document the HTX linear perpetual futures WebSocket API integration, message formats, and subscription protocols.

## API Endpoint

**Primary Endpoint (AWS Optimized):**
```
wss://api.hbdm.vn/linear-swap-ws
```

**Alternative Endpoint:**
```
wss://api.hbdm.com/linear-swap-ws
```

**Note:** The `.vn` endpoint is recommended for AWS users as it provides better latency and reliability. The system is configured to use this endpoint by default.

## Connection Protocol

### 1. WebSocket Handshake
Standard WebSocket connection with TLS encryption required.

### 2. Subscription Message
```json
{
    "sub": "market.{SYMBOL}.bbo",
    "id": "bbo_{SYMBOL}"
}
```

**Parameters:**
- `SYMBOL`: Contract code in format XXX-USDT (e.g., "BTC-USDT", "ETH-USDT", "M-USDT")
- `id`: Client-defined subscription identifier

**Note:** The feed handler automatically converts XXXUSDT format to XXX-USDT (e.g., BTCUSDT → BTC-USDT)

### 3. Subscription Response
```json
{
    "id": "bbo_BTC-USDT",
    "status": "ok",
    "subbed": "market.BTC-USDT.bbo",
    "ts": 1724211123456
}
```

## Message Types

### BBO Update Message
```json
{
    "ch": "market.BTC-USDT.bbo",
    "ts": 1724211123456,
    "tick": {
        "bid": [1.2345, 123.45],
        "ask": [1.2350, 110.00],
        "ts": 1724211123456,
        "version": 123456789
    }
}
```

**Field Definitions:**
- `ch`: Channel identifier
- `ts`: Exchange timestamp (milliseconds since epoch)
- `tick.bid`: [price, quantity] array for best bid
- `tick.ask`: [price, quantity] array for best ask
- `tick.version`: Order book version number

### Heartbeat Messages

#### Ping (from server)
```json
{
    "ping": 1724211123456
}
```

#### Pong (client response)
```json
{
    "pong": 1724211123456
}
```

**Important:** Client MUST respond with matching timestamp value within 5 seconds or connection will be terminated.

## Normalized Output Format

The feed handler normalizes HTX messages to this internal format:

```python
BBO = namedtuple('BBO', [
    'received',  # Client receipt timestamp (ms)
    'ts',        # Exchange timestamp (ms)
    'symbol',    # Trading symbol
    'bid_px',    # Best bid price
    'bid_qty',   # Best bid quantity
    'ask_px',    # Best ask price
    'ask_qty',   # Best ask quantity
    'exchange'   # Exchange identifier ('HTX')
])
```

**Example Output:**
```
(received=1724211123456, ts=1724211123456, symbol='BTC-USDT', bid_px=50123.45, bid_qty=123.45, ask_px=50124.50, ask_qty=110.00, exchange='HTX')
```

## Error Handling

### Connection Errors
- WebSocket connection failures trigger exponential backoff
- Backoff sequence: 1s, 2s, 4s, 8s, 16s, 30s (max)

### Message Errors
- Malformed JSON logged to stderr
- Missing fields handled with defaults (0 for prices/quantities)
- Unknown message types ignored

### Subscription Errors
```json
{
    "id": "bbo_INVALID",
    "status": "error",
    "err-code": "bad-request",
    "err-msg": "invalid symbol"
}
```

## Rate Limits
- Maximum 100 subscriptions per connection
- No explicit message rate limits
- Heartbeat required every 5 seconds

## Implementation Notes

### Message Processing Flow
```
WebSocket Message
    ↓
Gzip Decompression (if needed)
    ↓
JSON Decode
    ↓
Message Type Detection
    ├─ Ping → Send Pong
    ├─ Subscription Response → Log Status
    └─ BBO Update → Normalize → Print
```

### Performance Considerations
- Messages arrive gzipped (detected by 0x1f8b magic bytes and decompressed)
- Typical message size: 100-200 bytes
- Update frequency: 10-100 messages/second depending on market activity

## Testing

### Manual Testing
```bash
# Connect to Bitcoin perpetual (accepts both formats)
python3 main.py BTCUSDT  # Automatically converted to BTC-USDT
python3 main.py BTC-USDT # Direct format also supported

# Expected output pattern
Subscription successful: {'id': 'bbo_BTC-USDT', 'status': 'ok', ...}
(received=1724211123456, ts=1724211123456, symbol='BTC-USDT', ...)
```

### Common Test Symbols
- `BTCUSDT` or `BTC-USDT`: High liquidity, frequent updates
- `ETHUSDT` or `ETH-USDT`: Medium liquidity
- `SOLUSDT` or `SOL-USDT`: Lower liquidity

**Note:** The feed handler accepts both XXXUSDT and XXX-USDT formats

## Related Documents
- [Architecture Overview](../architecture/overview.md) - System design
- [Setup Guide](../implementation/setup.md) - Installation instructions
- [HTX Official Docs](https://github.com/hbdmapi/hbdm_swap_Docs) - External reference

---
*Part of the [V7 Project](../../ROOT_PROMPT.md)*