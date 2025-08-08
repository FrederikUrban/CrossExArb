# Binance REST API Integration

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-30  
**Last Updated:** 2025-07-30  
**Status:** Final

## Purpose
Document the Binance Futures REST API integration for symbol metadata retrieval, including contract specifications and leverage information.

## Architecture

### Client Structure
The `BinanceRestClient` follows the same patterns as `HTXRestClient`:
- Async context manager for session lifecycle
- orjson for fast JSON parsing
- HMAC-SHA256 authentication
- Comprehensive error handling
- Component-based logging

### Key Components

```python
class BinanceRestClient:
    - __init__(base_url, api_key, api_secret)
    - get_exchange_info() -> Dict  # Public endpoint
    - get_leverage_brackets(symbol) -> List  # Authenticated endpoint
    - get_symbol_info(symbol) -> Dict  # Combined data
```

## API Endpoints

### 1. Exchange Information (Public)
```
GET /fapi/v1/exchangeInfo
```

Returns all futures contracts with specifications:
- Symbol details (base/quote assets)
- Price and quantity precision
- Trading filters (price tick, lot size, etc.)
- Contract status

### 2. Leverage Brackets (Authenticated)
```
GET /fapi/v1/leverageBracket?symbol={symbol}
```

Returns position-based leverage tiers:
- Notional brackets with corresponding max leverage
- Maintenance margin requirements
- Position size limits

## Authentication

### HMAC-SHA256 Signature
```python
def _generate_signature(self, params: Dict[str, Any]) -> str:
    query_string = urlencode(sorted(params.items()))
    return hmac.new(
        self.api_secret.encode('utf-8'),
        query_string.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()
```

### Request Flow
1. Add timestamp to parameters
2. Sort parameters alphabetically
3. Generate HMAC signature
4. Append signature to query string
5. Include API key in X-MBX-APIKEY header

## Data Structures

### Symbol Metadata Mapping
```
Binance Field → SymbolMetadata Field
symbol → symbol (with format conversion BTCUSDT → BTC-USDT)
contractSize → 1 (implicit for perp futures)
tickSize → price_tick (from PRICE_FILTER)
contractType → contract_type (lowercase)
status → contract_status (mapped to HTX codes)
leverageBrackets → available_leverages (extracted unique values)
```

### Leverage Bracket Structure
```json
{
  "symbol": "BTCUSDT",
  "brackets": [
    {
      "bracket": 1,
      "initialLeverage": 125,
      "notionalCap": 300000,
      "notionalFloor": 0,
      "maintMarginRatio": 0.004
    }
  ]
}
```

## Error Handling

### Common Error Codes
- `-1022`: Invalid signature
- `-2015`: Invalid API key
- `-1121`: Invalid symbol
- `-1102`: Mandatory parameter missing

### Error Response Format
```json
{
  "code": -1022,
  "msg": "Signature for this request is not valid."
}
```

## Integration Pattern

### Metadata Fetching Flow
1. Fetch exchange info (public)
2. Find symbol in response
3. Extract basic metadata
4. If authenticated, fetch leverage brackets
5. Parse and combine data
6. Return SymbolMetadata object

### Symbol Format Conversion
- Input: `BTCUSDT` or `BTC-USDT`
- Binance API: `BTCUSDT` (uppercase, no dash)
- Output: `BTC-USDT` (uppercase with dash)

## Performance Considerations

### Optimizations
- Single HTTP session reused
- orjson for 2-3x faster JSON parsing
- Minimal object allocations
- Direct field extraction
- 10-second timeout for all requests

### Rate Limits
- 1200 request weight per minute
- Exchange info: 40 weight
- Leverage brackets: 1 weight

## Example Usage

```python
async with BinanceRestClient(api_key=KEY, api_secret=SECRET) as client:
    # Get symbol metadata
    info = await client.get_symbol_info('BTCUSDT')
    
    # Parse into SymbolMetadata
    metadata = parse_binance_symbol_info(info)
    
    print(f"Symbol: {metadata.symbol}")
    print(f"Contract Size: {metadata.contract_size}")
    print(f"Price Tick: {metadata.price_tick}")
    print(f"Max Leverage: {metadata.max_leverage}x")
```

## Key Differences from HTX

| Feature | HTX | Binance |
|---------|-----|---------|
| Auth Method | HMAC-SHA256 with custom format | HMAC-SHA256 standard |
| Contract Size | Explicit field | Implicit (always 1) |
| Leverage Info | Single leverage list | Position-based brackets |
| API Structure | Nested data field | Direct response |
| Error Format | status field | code/msg format |

## Related Documents
- [Binance WebSocket API](binance-websocket.md) - WebSocket implementation
- [Symbol Metadata](../implementation/symbol-metadata.md) - Metadata system design
- [Architecture Overview](../architecture/overview.md) - System design

---
*Part of the [V7 Project](../../ROOT_PROMPT.md)*