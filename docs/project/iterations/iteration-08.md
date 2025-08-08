# Iteration 08: Value-Based Trading Calculations

**Parent:** [ROOT_PROMPT.md](../../../ROOT_PROMPT.md)  
**Created:** 2025-07-30  
**Last Updated:** 2025-07-30  
**Status:** Completed

## Purpose
Implement value-based trading calculations that compute the appropriate quantity to trade on HTX and Binance exchanges given a target USDT value, ensuring both exchanges trade the same value despite different contract specifications.

## Requirements
1. Add a constant `VALUE_TARGET_USDT` representing the target trading value in USDT
2. Calculate appropriate quantities for both HTX (contract-based) and Binance (direct quantity)
3. Use real-time market prices from feed handlers
4. Display calculations at startup before trading begins
5. Ensure both exchanges trade the same USDT value

## Implementation

### 1. Value Calculator Module (`value_calculator.py`)
Created a dedicated module for value-based calculations:

```python
class ValueBasedCalculator:
    """Calculate contract quantities based on target USDT value"""
    
    def calculate_htx_quantity(self, price: float, contract_size: float) -> int:
        """HTX: quantity = target_value / (price × contract_size)"""
        
    def calculate_binance_quantity(self, price: float, precision: int) -> float:
        """Binance: quantity = target_value / price"""
        
    def calculate_matching_quantities(...) -> Tuple[int, float, float]:
        """Ensure both exchanges trade same USDT value"""
```

### 2. Price Tracking in Feed Handlers
Added price tracking to both feed handlers:

**HTXFeedHandler:**
- Tracks `last_bid`, `last_ask`
- Sets `price_event` when first price received

**BinanceFeedHandler:**
- Same price tracking implementation
- Compatible with Binance's bookTicker format

### 3. Startup Calculations
Modified `main.py` to:
1. Start feed handlers first
2. Wait for real market prices (5-second timeout)
3. Perform value calculations using real prices
4. Display results before starting trading

### 4. Configuration
Added `VALUE_TARGET_USDT = 10.0` to trading configuration

## Key Differences Between Exchanges

### HTX (Huobi)
- **Unit**: Contracts (integer only)
- **Value**: `contracts × contract_size × price`
- **Example**: 3 contracts × 10 MUSDT × $0.32 = $9.60

### Binance
- **Unit**: Direct asset amount (decimal)
- **Value**: `quantity × price`
- **Example**: 30.855 MUSDT × $0.32 = $9.87

## Results

Example output for MUSDT at $0.32:
```
VALUE-BASED TRADING CALCULATIONS
Target Value: 10.0 USDT
Symbol: MUSDT
HTX Ask Price: $0.32
Binance Ask Price: $0.32
Using Average Price: $0.32

HTX CONTRACT CALCULATIONS:
  Contract Size: 10.0 MUSDT
  Quantity: 3 contracts
  Actual Value: $9.72 USDT

BINANCE CALCULATIONS:
  Quantity: 30.85467448 MUSDT
  Actual Value: $10.00 USDT

MATCHED QUANTITIES (SAME VALUE ON BOTH EXCHANGES):
  HTX: 3 contracts
  Binance: 30.00000000 MUSDT
  Both exchanges will trade: $9.72 USDT
```

## Technical Details

### Performance Impact
- Minimal: Calculations run once at startup
- ~5 second wait for market prices
- No impact on trading latency

### Error Handling
- Graceful timeout if prices unavailable
- Falls back to available prices
- Clear error messages if no prices

## Files Modified
1. `main.py` - Added price tracking, startup calculations
2. `binance_feed_handler.py` - Added price tracking
3. `value_calculator.py` - New module for calculations
4. `docs/implementation/value-based-trading.md` - Documentation

## Future Enhancements
1. Dynamic value adjustment during trading
2. Configuration file support for VALUE_TARGET_USDT
3. Per-symbol value targets
4. Historical value tracking and reporting

## Related Documents
- [Value-Based Trading Documentation](../../implementation/value-based-trading.md)
- [Architecture Overview](../../architecture/overview.md)
- [Symbol Metadata](../../implementation/symbol-metadata.md)