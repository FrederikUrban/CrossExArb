# Symbol Metadata Integration

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-28  
**Last Updated:** 2025-07-28  
**Status:** Active

## Purpose
Document the symbol metadata retrieval and integration system that provides contract specifications and leverage information for trading operations.

## Overview
The symbol metadata system fetches and manages contract specifications from HTX's REST API, providing essential information like contract size, price tick, and available leverage options. This data is crucial for proper order sizing and leverage selection.

## Architecture

### Components
1. **HTXRestClient** (`htx_rest_client.py`) - REST API client
2. **SymbolMetadata** (`symbol_metadata.py`) - Data structures
3. **fetch_symbol_metadata()** (`main.py`) - Integration function

### Data Flow
```
┌─────────────────────┐
│   main.py startup   │
│                     │
└──────────┬──────────┘
           │
┌──────────▼──────────┐
│ fetch_symbol_metadata()
│ - Format symbol     │
│ - Make API calls    │
└──────────┬──────────┘
           │
┌──────────▼──────────┐     ┌─────────────────────┐
│  HTXRestClient      │────►│  HTX REST API       │
│ - Public endpoint   │     │ /linear-swap/api/v1 │
│ - Private endpoint  │     │ /contract_info      │
└──────────┬──────────┘     │ /cross/order_limit  │
           │                └─────────────────────┘
┌──────────▼──────────┐
│  SymbolMetadata     │
│ - Contract specs    │
│ - Leverage options  │
│ - Trading limits    │
└─────────────────────┘
```

## Implementation Details

### Symbol Metadata Structure
```python
@dataclass
class SymbolMetadata:
    """Contract specifications and metadata"""
    symbol: str                    # e.g., "BTC-USDT"
    contract_code: str             # e.g., "BTC-USDT"
    contract_size: float           # e.g., 0.001 BTC
    price_tick: float              # e.g., 0.1 USDT
    delivery_date: Optional[str]   # None for perpetuals
    create_date: str               # Contract creation date
    contract_status: int           # 1 = trading
    leverage_available: List[int]  # [1, 2, 3, 5, 10, 20, 30, 50, 75, 100, 125]
    open_limit: Optional[int]      # Max contracts per order
    close_limit: Optional[int]     # Max contracts per close
```

### API Endpoints

#### Public Endpoint (Contract Info)
```
GET https://api.hbdm.com/linear-swap-api/v1/swap_contract_info
```

Response includes:
- Basic contract specifications
- Contract size and price tick
- Trading status
- Symbol mappings

#### Private Endpoint (Leverage & Limits)
```
POST https://api.hbdm.com/linear-swap-api/v1/swap_cross_order_limit
```

Requires authentication and provides:
- Available leverage options
- Order size limits
- Position limits

### Authentication
The private endpoint uses the same HMAC-SHA256 authentication as the WebSocket API:
```python
def _generate_signature(self, method: str, path: str, params: dict) -> str:
    """Generate HMAC-SHA256 signature"""
    timestamp = datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%S')
    params_str = urlencode(sorted(params.items()))
    
    payload = f"{method}\napi.hbdm.com\n{path}\n{params_str}"
    signature = hmac.new(
        self.api_secret.encode('utf-8'),
        payload.encode('utf-8'),
        hashlib.sha256
    ).digest()
    
    return base64.b64encode(signature).decode()
```

## Integration with Trading System

### Startup Sequence
1. **Symbol Conversion**: Convert BTCUSDT → BTC-USDT format
2. **Metadata Fetch**: Retrieve contract specs and leverage
3. **Validation**: Ensure symbol is tradeable
4. **Configuration**: Pass metadata to order client

### Usage in Order Placement
```python
# Leverage selection (uses maximum available)
lever_rate = metadata.leverage_available[-1] if metadata.leverage_available else 20

# Order placement with metadata
await order_client.place_order(
    symbol=symbol,
    direction="buy",
    offset="open",
    volume=POSITION_SIZE,
    lever_rate=lever_rate  # From metadata
)
```

## Special Cases

### Single-Letter Symbols
HTX supports single-letter perpetuals (e.g., M-USDT):
```python
# Format conversion handles single letters
"MUSDT" → "M-USDT"  # Correct
"BTCUSDT" → "BTC-USDT"  # Standard
```

### Leverage Availability
Different symbols have different maximum leverage:
- BTC-USDT: Up to 125x
- ETH-USDT: Up to 100x
- M-USDT: Up to 20x

The system automatically uses the maximum available leverage from metadata.

## Error Handling

### API Failures
```python
try:
    metadata = await fetch_symbol_metadata(symbol, api_key, api_secret)
except Exception as e:
    logger.error(f"Failed to fetch metadata: {e}")
    # System continues but may use defaults
```

### Missing Data
- If leverage data unavailable: Defaults to 20x
- If contract info missing: Trading halts with error

## Logging

All metadata operations are logged under `SYMBOL_METADATA` component:
```
2025-07-28 10:00:00.123 [SYMBOL_METADATA] Fetching symbol metadata for BTC-USDT
2025-07-28 10:00:00.456 [SYMBOL_METADATA] Contract info: size=0.001, tick=0.1
2025-07-28 10:00:00.789 [SYMBOL_METADATA] Leverage available: [1, 2, 3, 5, 10, 20, 30, 50, 75, 100, 125]
```

## Performance Considerations

### Caching
Currently no caching implemented. Metadata fetched once at startup.

### Future Improvements
1. **Cache metadata** with TTL (e.g., 1 hour)
2. **Periodic refresh** for long-running processes
3. **Fallback values** for critical parameters

## Testing

### Manual Testing
```bash
# Test metadata retrieval
python3 -c "
import asyncio
from htx_rest_client import HTXRestClient

async def test():
    client = HTXRestClient('api-key', 'api-secret')
    metadata = await client.get_symbol_metadata('BTC-USDT')
    print(metadata)

asyncio.run(test())
"
```

### Verification
1. Check contract size matches exchange
2. Verify leverage options are current
3. Confirm order limits are respected

## Configuration Impact

The metadata system enables:
1. **Dynamic leverage selection** based on symbol
2. **Proper position sizing** using contract size
3. **Order validation** against limits
4. **Multi-symbol support** with different specs

## Related Documents
- [Architecture Overview](../architecture/overview.md) - System integration
- [HTX REST API](../api/htx-rest-api.md) - API specifications
- [Trading Cycle](trading-cycle.md) - Metadata usage in trading
- [Iteration 04](../project/iterations/iteration-04.md) - Implementation details

---
*Part of the [V7 Project](../../ROOT_PROMPT.md)*