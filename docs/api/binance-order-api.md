# Binance Order WebSocket API Integration

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-31  
**Last Updated:** 2025-07-31  
**Status:** Active

## Purpose
Document the Binance perpetual futures order placement via WebSocket API, including authentication, message formats, and response handling.

## API Endpoint

**Order Trading Endpoint:**
```
wss://ws-fapi.binance.com/ws-fapi/v1
```

## Authentication Protocol

### 1. WebSocket Connection
Establish secure WebSocket connection to the trading endpoint with TCP optimizations.

### 2. Ed25519 Authentication
```json
{
    "id": "auth_request",
    "method": "session.logon",
    "params": {
        "apiKey": "your-api-key",
        "timestamp": 1753951243388,
        "recvWindow": 5000,
        "signature": "base64-encoded-ed25519-signature"
    }
}
```

**Signature Generation:**
1. Create parameter string with sorted key-value pairs
2. Sign with Ed25519 private key
3. Base64 encode the signature

### 3. Authentication Response
```json
{
    "id": "auth_request",
    "status": 200,
    "result": {
        "userId": "12345678"
    }
}
```

**Success:** `status: 200`  
**Failure:** Non-200 status with error details

## Order Placement

### Limit Order Request (Aggressive Pricing)

**Note:** Despite the method name `place_market_order()`, the system places LIMIT orders with aggressive pricing:
- **BUY orders**: Placed at `ask - 1 tick` (better than current ask)
- **SELL orders**: Placed at `bid + 1 tick` (better than current bid)

This "one tick better" strategy provides competitive market-making prices while maintaining order book presence.
```json
{
    "id": "v7b_1753951338090250_1",
    "method": "order.place",
    "params": {
        "symbol": "BTCUSDT",
        "side": "BUY",
        "type": "LIMIT",
        "price": "67891.01",
        "timeInForce": "GTC",
        "quantity": "0.001",
        "positionSide": "LONG",
        "newClientOrderId": "v7b_1753951338090250_1",
        "timestamp": 1753951338090,
        "recvWindow": 5000
    }
}
```

**Field Definitions:**
- `id`: Unique request ID (also used as client order ID)
- `method`: Must be `"order.place"` for order placement
- `params.symbol`: Trading pair in uppercase without dash
- `params.side`: "BUY" or "SELL"
- `params.type`: "LIMIT" for limit orders
- `params.price`: Calculated as bid+tick for SELL, ask-tick for BUY
- `params.timeInForce`: "GTC" (Good Till Cancelled)
- `params.quantity`: Order quantity with correct precision
- `params.positionSide`: "LONG", "SHORT", or "BOTH"
- `params.newClientOrderId`: Client-assigned order ID

### Order Response
```json
{
    "id": "v7b_1753951338090250_1",
    "status": 200,
    "result": {
        "orderId": 12345678901,
        "symbol": "BTCUSDT",
        "status": "NEW",
        "clientOrderId": "v7b_1753951338090250_1",
        "price": "0",
        "avgPrice": "0",
        "origQty": "0.001",
        "executedQty": "0.001",
        "cumQty": "0.001",
        "cumQuote": "67.89",
        "timeInForce": "GTC",
        "type": "MARKET",
        "reduceOnly": false,
        "closePosition": false,
        "side": "BUY",
        "positionSide": "LONG",
        "stopPrice": "0",
        "workingType": "CONTRACT_PRICE",
        "priceProtect": false,
        "origType": "MARKET",
        "updateTime": 1753951338123
    },
    "rateLimits": [...]
}
```

**Success Indicators:**
- `status`: 200
- `result.orderId`: Exchange-assigned order ID
- `result.status`: Order status (NEW, FILLED, etc.)

### Error Response
```json
{
    "id": "v7b_1753951338090250_1",
    "status": 400,
    "error": {
        "code": -1111,
        "msg": "Precision is over the maximum defined for this asset."
    }
}
```

**Common Error Codes:**
- `-1111`: Precision error (quantity decimal places exceed allowed)
- `-2110`: Invalid order type
- `-1102`: Mandatory parameter missing
- `-1021`: Timestamp outside recv window

## Message Handling

### Execution Reports
After order placement, execution updates arrive as:
```json
{
    "e": "executionReport",
    "E": 1753951338125,
    "T": 1753951338123,
    "s": "BTCUSDT",
    "c": "v7b_1753951338090250_1",
    "S": "BUY",
    "o": "MARKET",
    "f": "GTC",
    "q": "0.001",
    "p": "0",
    "P": "0",
    "F": "0",
    "g": -1,
    "C": "",
    "x": "TRADE",
    "X": "FILLED",
    "r": "NONE",
    "i": 12345678901,
    "l": "0.001",
    "z": "0.001",
    "L": "67890.00",
    "n": "0.05",
    "N": "USDT",
    "T": 1753951338123,
    "t": 987654321,
    "I": 87654321,
    "w": false,
    "m": false,
    "M": false,
    "O": 1753951338090,
    "Z": "67.89",
    "Y": "67.89",
    "Q": "0"
}
```

## Implementation Notes

### Critical: Quantity Precision
**IMPORTANT:** Each symbol has specific quantity precision requirements:
- Must query exchange info to get `quantityPrecision`
- Format quantities with exact decimal places required
- Example: MUSDT might require 0 decimals, BTCUSDT might allow 3

### Message Serialization
- Use orjson for performance
- Must decode to string before sending (WebSocket doesn't accept binary)
- Example: `await ws.send(orjson.dumps(msg).decode('utf-8'))`

### Latency Optimizations
- Pre-allocated message pool for zero allocation
- TCP_NODELAY and custom buffer sizes
- Fire-and-forget pattern with async execution
- Simple timestamp-based latency tracking

### Error Handling
- Fail-fast approach: system exits immediately on order errors
- All errors logged before shutdown
- Exit code 1 for monitoring systems

## Integration with Trading System

### Trading Cycle
The Binance order executor is integrated into the hourly trading cycle:
1. Opens long and short positions on both HTX and Binance
2. Holds for 10 seconds
3. Closes all positions
4. Reports latency statistics

### Parallel Execution
All orders (HTX and Binance) are executed in parallel using `asyncio.gather()` for minimum latency.

## Key Differences from HTX

| Feature | HTX | Binance |
|---------|-----|---------|
| Authentication | HMAC-SHA256 via message | Ed25519 via session.logon |
| Order Method | op: "create_cross_order" | method: "order.place" |
| Position Types | offset: "open"/"close" | positionSide: "LONG"/"SHORT" |
| Quantity | Integer contracts | Decimal with precision |
| Response Format | Status in message | HTTP-style status code |
| Compression | Gzip required | None |

## Testing

### Connection Test
```bash
python3 main.py BTCUSDT
# Check logs for:
# - "Binance authentication successful"
# - "Binance order executor ready"
```

### Order Placement
Monitor logs for order execution:
```bash
tail -f trading.log | grep -E "Binance|v7b_"
```

## Troubleshooting

### Common Issues

1. **Binary frames error**
   - Cause: Sending bytes instead of string
   - Fix: Use `.decode('utf-8')` on orjson output

2. **Precision error (-1111)**
   - Cause: Incorrect quantity decimal places
   - Fix: Use symbol's `quantityPrecision` from exchange info

3. **Authentication timeout**
   - Cause: Invalid Ed25519 signature
   - Fix: Verify private key format and signature generation

## Related Documents
- [Binance WebSocket API](binance-websocket.md) - Market data integration
- [HTX Order API](htx-order-api.md) - Comparison implementation
- [Architecture Overview](../architecture/overview.md) - System design
- [Spread Execution](../implementation/spread-execution.md) - Arbitrage trading logic

---
*Part of the [V7 Project](../../ROOT_PROMPT.md)*