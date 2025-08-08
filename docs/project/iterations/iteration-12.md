# Iteration 12: HTX Limit Order Implementation

**Parent:** [ROOT_PROMPT.md](../../../ROOT_PROMPT.md)  
**Created:** 2025-08-03  
**Status:** Completed

## Overview
Converted HTX order execution from market orders to limit orders using the same "one-tick-better" pricing strategy as Binance for optimal execution and spread capture.

## Objectives
1. Implement limit order support for HTX
2. Add one-tick-better pricing strategy
3. Maintain ultra-low latency performance
4. Ensure consistency with Binance implementation

## Implementation Details

### 1. Order Structure Changes
Updated the HTX order message structure to support limit orders:
```json
{
    "op": "create_cross_order",
    "cid": "v7_1753704457814048_1",
    "data": {
        "contract_code": "BTC-USDT",
        "volume": 10,
        "direction": "buy",
        "offset": "open",
        "order_price_type": "limit",  // Changed from "market"
        "price": "67890.50",          // New field
        "lever_rate": 20
    }
}
```

### 2. Pricing Strategy
Implemented one-tick-better pricing:
- **Buy orders**: `ask_price - price_tick`
- **Sell orders**: `bid_price + price_tick`
- Dynamic precision formatting based on symbol tick size

### 3. Key Changes

#### OrderMessagePool
- Changed `order_price_type` from `'market'` to `'limit'`
- Added `'price'` field for limit order pricing
- Maintained pre-allocation pattern for zero runtime overhead

#### HTXOrderClient
- Added `feed_handler` reference for real-time price access
- Modified `place_market_order` to implement limit order logic
- Price calculation with proper decimal precision
- Preserved all performance optimizations

#### Integration
- Connected HTX feed handler to order client in main.py
- Updated order template to support limit orders

### 4. Performance Considerations
- Maintained orjson for fastest serialization
- Minimal additional operations (only price calculation)
- Lock-free implementation preserved
- Message pool pattern maintained
- Fire-and-forget execution pattern unchanged

## Benefits
1. **Cost Savings**: Captures spread instead of paying it
2. **Better Execution**: One tick better than market prices
3. **Consistency**: Matches Binance implementation exactly
4. **Performance**: No degradation in latency
5. **Simplicity**: Single execution path for all orders

## Testing Considerations
- Verify limit orders are accepted by HTX API
- Monitor fill rates compared to market orders
- Ensure price formatting matches HTX requirements
- Test behavior during fast market movements

## Next Steps
1. Monitor order fill rates in production
2. Consider adjustable tick offset for different market conditions
3. Add metrics for spread capture value
4. Implement order timeout/cancellation logic if needed

## Related Documents
- [HTX Order API](../../api/htx-order-api.md) - Updated API documentation
- [Binance Order API](../../api/binance-order-api.md) - Reference implementation
- [Architecture Overview](../../architecture/overview.md) - System design

---
*Part of the [V7 Project](../../../ROOT_PROMPT.md)*