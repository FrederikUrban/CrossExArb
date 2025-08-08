# Value-Based Trading Calculations

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-30  
**Last Updated:** 2025-07-31  
**Status:** Implemented (Harmonized)

## Purpose
Document the value-based trading calculation methodology for HTX and Binance exchanges, explaining the differences in contract specifications and quantity calculations.

## Overview
Value-based trading allows traders to specify a target USDT amount to trade, with the system automatically calculating the appropriate quantity for each exchange based on their different contract specifications.

## Exchange Differences

### HTX (Huobi)
- **Trading Unit**: Contracts
- **Contract Size**: Variable per symbol (e.g., 0.001 BTC per contract for BTC-USDT)
- **Quantity Type**: Integer number of contracts
- **Value Formula**: `USDT Value = Quantity × Contract_Size × Price`

### Binance
- **Trading Unit**: Direct asset amount
- **Contract Size**: 1 (implicit, no contract multiplier)
- **Quantity Type**: Decimal amount of base asset
- **Value Formula**: `USDT Value = Quantity × Price`

## Calculation Formulas

### HTX Quantity Calculation
Given a target USDT value, calculate the number of contracts:

```
Quantity = Target_Value_USDT / (Price × Contract_Size)
```

Example:
- Target: 100 USDT
- BTC Price: 43,500 USDT
- Contract Size: 0.001 BTC
- Calculation: 100 / (43,500 × 0.001) = 2.299
- Result: 2 contracts (rounded to nearest integer)
- Actual Value: 2 × 0.001 × 43,500 = 87 USDT

### Binance Quantity Calculation
Given a target USDT value, calculate the asset amount:

```
Quantity = Target_Value_USDT / Price
```

Example:
- Target: 100 USDT
- BTC Price: 43,500 USDT
- Calculation: 100 / 43,500 = 0.002299
- Result: 0.002 BTC (rounded to 3 decimals)
- Actual Value: 0.002 × 43,500 = 87 USDT

## Implementation Details

### ValueBasedCalculator Class
The `value_calculator.py` module provides:

1. **calculate_htx_quantity()**: Calculates HTX contract quantity
2. **calculate_binance_quantity()**: Calculates Binance asset quantity
3. **calculate_matching_quantities()**: Ensures both exchanges trade the same USDT value
4. **get_actual_value()**: Calculates actual USDT value for verification

### Key Considerations

1. **Rounding**:
   - HTX: Always round to integer contracts
   - Binance: Round to asset's decimal precision (e.g., 3 for BTC)

2. **Minimum Quantities**:
   - HTX: Minimum 1 contract
   - Binance: Exchange-specific minimums (e.g., 0.001 BTC)

3. **Value Matching**:
   - Calculate HTX quantity first (integer constraint)
   - Match Binance quantity to HTX's actual value
   - Ensures identical USDT exposure on both exchanges

## Usage Example

```python
from value_calculator import ValueBasedCalculator

# Create calculator for $1000 target
calculator = ValueBasedCalculator(1000.0)

# With current BTC price and HTX contract size
price = 43500.0
htx_contract_size = 0.001

# Calculate quantities
htx_qty, binance_qty, actual_value = calculator.calculate_matching_quantities(
    price, htx_contract_size, binance_precision=3
)

print(f"HTX: {htx_qty} contracts")
print(f"Binance: {binance_qty:.3f} BTC")
print(f"Value: ${actual_value:.2f} USDT")
```

## Integration Points

Value-based trading is now fully integrated into the main system with harmonized calculations:

1. **Feed Handlers**: Track current bid/ask prices for calculation
2. **Order Placement**: Both HTXOrderClient and BinanceOrderExecutor use matched quantities
3. **Trading Cycle**: Quantities are calculated at startup before trading begins
4. **Configuration**: VALUE_TARGET_USDT constant defines target trade size

### Implementation Flow

1. At startup, `perform_value_calculations()` waits for market prices
2. Calculates separate quantities for HTX and Binance initially
3. **CRITICAL**: Uses `calculate_matching_quantities()` to ensure identical USDT exposure
4. Returns the matched quantities to main()
5. Both HTXOrderClient and BinanceOrderExecutor receive their respective matched quantities
6. All orders use these pre-calculated matched quantities

### Harmonization Update (2025-07-31)

The system now ensures both exchanges trade identical USDT values:

- Previously: HTX and Binance calculated quantities independently, resulting in different values
- Now: `calculate_matching_quantities()` ensures both exchanges have the same USDT exposure
- Implementation: 3-line change in `main.py` to use matched quantities instead of separate calculations
- Result: Zero difference in traded values between exchanges (previously ~3.8% difference)

### Key Changes

- Removed hardcoded `POSITION_SIZE = 1` from order placement
- OrderMessagePool accepts dynamic volume parameter
- HTXOrderClient stores and uses `calculated_quantity`
- BinanceOrderExecutor uses matched quantity for identical value
- Order creation and logging use calculated values

## Performance Considerations

- Calculations are lightweight (microsecond-level)
- No impact on latency-critical paths
- Price updates can be cached for calculation efficiency

## Related Documents
- [Architecture Overview](../architecture/overview.md)
- [Symbol Metadata](symbol-metadata.md)
- [HTX Order API](../api/htx-order-api.md)
- [Binance WebSocket API](../api/binance-websocket.md)