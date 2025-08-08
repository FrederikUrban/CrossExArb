# HTX Order WebSocket API Integration

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-28  
**Last Updated:** 2025-07-28  
**Status:** Active

## Purpose
Document the HTX linear perpetual futures order placement via WebSocket API, including authentication, message formats, and response handling.

## API Endpoint

**Order Trading Endpoint:**
```
wss://api.hbdm.vn/linear-swap-trade
```

## Authentication Protocol

### 1. WebSocket Connection
Establish secure WebSocket connection to the trading endpoint.

### 2. Authentication Message
```json
{
    "op": "auth",
    "type": "api",
    "AccessKeyId": "your-api-key",
    "SignatureMethod": "HmacSHA256",
    "SignatureVersion": "2",
    "Timestamp": "2025-07-28T12:00:00",
    "Signature": "base64-encoded-signature"
}
```

**Signature Generation:**
1. Create parameters string: `AccessKeyId={key}&SignatureMethod=HmacSHA256&SignatureVersion=2&Timestamp={timestamp}`
2. Create payload: `GET\napi.hbdm.vn\n/linear-swap-trade\n{params_string}`
3. Sign with HMAC-SHA256 using API secret
4. Base64 encode the signature

### 3. Authentication Response
```json
{
    "op": "auth",
    "type": "api",
    "ts": 1753704455977,
    "data": {
        "user-id": "54321821"
    },
    "err-code": 0
}
```

**Success:** `err-code: 0`  
**Failure:** Non-zero `err-code` with `err-msg`

## Order Placement

### Limit Order Request (One-Tick-Better Strategy)
```json
{
    "op": "create_cross_order",
    "cid": "v7_1753704457814048_1",
    "data": {
        "contract_code": "BTC-USDT",
        "volume": 10,
        "direction": "buy",
        "offset": "open",
        "order_price_type": "limit",
        "price": "67890.50",
        "lever_rate": 20
    }
}
```

**Field Definitions:**
- `op`: Must be `"create_cross_order"` for cross margin orders
- `cid`: Client order ID (unique identifier)
- `data.contract_code`: Trading pair in format "XXX-USDT"
- `data.volume`: Number of contracts (integer)
- `data.direction`: "buy" or "sell"
- `data.offset`: "open" or "close"
- `data.order_price_type`: "limit" for limit orders (previously "market")
- `data.price`: Limit order price (string with proper decimal precision)
- `data.lever_rate`: Leverage (1-20 depending on symbol)

### Pricing Strategy: One-Tick-Better

The system uses a "one-tick-better" pricing strategy for limit orders:
- **Buy orders**: Placed at `ask_price - price_tick`
- **Sell orders**: Placed at `bid_price + price_tick`

This strategy provides:
- Better execution prices than market orders
- High fill probability while capturing spread
- Consistent with Binance implementation

### Order Response
```json
{
    "status": "ok",
    "data": {
        "order_id": 1399483459267784704,
        "order_id_str": "1399483459267784704",
        "client_order_id": "v7_1753704457814048_1"
    },
    "ts": 1753704457837,
    "cid": "v7_1753704457814048_1"
}
```

**Success Indicators:**
- `status`: "ok"
- `data.order_id`: Exchange-assigned order ID
- `data.client_order_id`: Echo of submitted client order ID

### Error Response
```json
{
    "ts": 1753704166693,
    "err-code": 500,
    "err-msg": "系统异常:"
}
```

**Common Error Codes:**
- `2001`: Invalid operation/channel (wrong `op` field)
- `500`: System exception
- `1047`: Insufficient margin
- `1048`: Order quantity exceeds limit

## Heartbeat Protocol

### Ping (from server)
```json
{
    "op": "ping",
    "ts": "1753704458354"
}
```

### Pong (client response)
```json
{
    "op": "pong",
    "ts": "1753704458354"
}
```

**Important:** Must respond with exact timestamp string within timeout period.

## Implementation Notes

### Critical: JSON Encoding Compatibility
**IMPORTANT:** HTX WebSocket order API requires specific JSON encoding:
- **Must use `json.dumps()`** for sending messages, NOT `orjson.dumps()`
- HTX server rejects orjson's byte output format
- This differs from the market data feed which works with orjson

```python
# CORRECT - Works with HTX order API
import json
message = json.dumps(order_data)
await websocket.send(message)

# INCORRECT - Fails with HTX order API
import orjson
message = orjson.dumps(order_data)  # Returns bytes
await websocket.send(message)  # HTX rejects this
```

### Message Processing
1. All messages arrive gzip compressed
2. Decompress before JSON parsing
3. Use `orjson` for parsing incoming messages (faster)
4. Use standard `json.dumps()` for sending messages (compatibility)

### Order ID Generation
```python
def _generate_client_order_id(self) -> str:
    timestamp = int(time.time() * 1000000)  # Microseconds
    counter = self.order_counter
    return f"v7_{timestamp}_{counter}"
```

### Volume Precision
- HTX expects integer number of contracts
- Contract size varies by symbol (e.g., 10.0 for M-USDT)
- Always round to integer contracts

### Connection Management
- Exponential backoff on connection failure
- Authenticate immediately after connection
- Wait for auth response before sending orders

## Testing

### Test Order Placement

**Note:** The standalone `htx_order_client.py` exists but the main trading system uses the integrated HTXOrderClient in `main.py`.

```bash
# Run the full trading system (includes order placement)
python3 main.py BTC-USDT

# Or test standalone order client (if needed)
python3 htx_order_client.py MUSDT

# Expected output:
# Authentication successful for user 54321821
# Order placed: v7_1753704457814048_1 buy open 10 contracts @ 20x leverage
# Order v7_1753704457814048_1 confirmed: order_id=1399483459267784704
```

### Verification Commands
```bash
# Check order logs
tail -n 50 trading.log | grep ORDER_ENGINE

# Monitor real-time orders
tail -f trading.log | grep -E "order_id|err-code"
```

## Troubleshooting

### Common Issues

1. **"invalid.op/ch" error**
   - Cause: Using wrong operation name
   - Fix: Use `"op": "create_cross_order"` not `"op": "order"`

2. **System exception (500)**
   - Cause: Missing `cid` field at top level
   - Fix: Include `"cid"` alongside `"op"` field

3. **No order response**
   - Cause: Not handling correct response format
   - Fix: Check for both `status="ok"` responses and order notifications

4. **WebSocket send() failure**
   - Cause: Using orjson.dumps() which returns bytes
   - Fix: Use json.dumps() for all order messages
   - Note: This is different from market data feed requirements

## Integration with Trading System

### Current Implementation Status
- HTXOrderClient is integrated into `main.py` as part of the trading system
- Uses limit orders with one-tick-better pricing strategy
- The integrated version is used for automated trading cycles
- Fire-and-forget pattern: orders sent without waiting for confirmation
- Requires feed handler reference for real-time pricing

### Trading Cycle Integration
The order client is used in the spread-based arbitrage system:
1. Monitors HTX/Binance spreads in real-time
2. Places limit orders when spread exceeds 19 bps threshold
3. Uses one-tick-better pricing for optimal execution
4. Manages positions with fail-fast error handling

See [Trading Cycle Documentation](../implementation/trading-cycle.md) for details.

## Related Documents
- [HTX WebSocket API](./htx-websocket.md) - Market data integration
- [Architecture Overview](../architecture/overview.md) - System design
- [Trading Cycle](../implementation/trading-cycle.md) - Automated trading logic
- [API Security](../security/api-credentials.md) - Credential management
- [HTX Official Docs](https://www.htx.com/en-us/opend/newApiPages/) - External reference

---
*Part of the [V7 Project](../../ROOT_PROMPT.md)*