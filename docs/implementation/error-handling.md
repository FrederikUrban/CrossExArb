# HTX Order Error Handling and System Shutdown

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-31  
**Last Updated:** 2025-07-31  
**Status:** Active

## Purpose
Document the critical error handling mechanism that immediately stops the trading system when HTX order execution errors occur, preventing potential losses from failed orders.

## Overview

The trading system implements a fail-fast approach for HTX order execution errors. When any order placement fails on HTX exchange, the system immediately terminates to prevent:
- Unhedged positions
- Cascading failures
- Financial losses from incomplete trades

## Implementation

### Error Detection Points

1. **Order Response Errors** (`main.py:724-743`)
   - Detects when HTX returns non-ok status for order placement
   - Captures error code and message from exchange response
   - Triggers immediate system shutdown

2. **Send Failures** (`main.py:642-646`)
   - Catches WebSocket send errors during order transmission
   - Prevents orders from being lost in transit
   - Ensures system stops if orders cannot be sent

### Shutdown Mechanism

```python
# Order response error handling
if data.get('status') != 'ok':
    # Log full error details
    self.log.error(TradingLogger.ORDER_ENGINE,
                  f'FATAL ORDER ERROR - Full response: {data}')
    self.log.error(TradingLogger.ORDER_ENGINE,
                  f'Order failed {client_order_id}: err_code={data.get("err_code", "unknown")}, err_msg={data.get("err_msg", "unknown error")}')
    # Ensure logs are flushed
    sys.stderr.flush()
    sys.stdout.flush()
    # Final shutdown message
    self.log.critical(TradingLogger.ORDER_ENGINE, 
                    f'SYSTEM SHUTDOWN: HTX order error - {data.get("err_msg", "unknown error")} (err_code={data.get("err_code", "unknown")})')
    # Force logger to flush
    if hasattr(self.log, 'flush'):
        self.log.flush()
    time.sleep(0.1)  # Give logger time to write
    # Immediate system exit
    os._exit(1)
```

### Key Features

1. **Immediate Termination**: Uses `os._exit(1)` for fastest possible shutdown
2. **Comprehensive Logging**: Records full error details before exit
3. **Zero Performance Impact**: No overhead during normal operation
4. **Log Flushing**: Ensures error messages are written before termination

## Error Codes

Common HTX error codes that trigger shutdown:

- `1047`: Insufficient margin available
- `1048`: Order quantity exceeds limit
- `500`: System exception
- `2001`: Invalid operation/channel

## Testing

To test the error handling:

```bash
# Run with a symbol that will fail due to insufficient margin
python3 main.py BTCUSDT no-debug

# Check the log for shutdown message
tail -n 100 trading.log | grep "SYSTEM SHUTDOWN"
```

Expected output:
```
2025-07-31 07:52:53.976 CRITICAL [ORDER_ENGINE]       SYSTEM SHUTDOWN: HTX order error - Insufficient margin available. (err_code=1047)
```

## Rationale

### Why Immediate Shutdown?

1. **Risk Prevention**: Failed orders can lead to unhedged positions
2. **Data Integrity**: Prevents system from operating in undefined state
3. **Clear Signal**: Exit code 1 signals to monitoring systems that intervention is needed
4. **Fast Response**: Microsecond-level shutdown prevents further operations

### Why `os._exit()` Instead of Graceful Shutdown?

- **Speed**: Bypasses cleanup for fastest termination
- **Reliability**: Ensures shutdown even if event loop is blocked
- **Simplicity**: No complex shutdown sequences that could fail
- **Trading Context**: In trading, stopping immediately is more important than cleanup

## Integration with System

The error handling integrates with:
- **Logger**: All errors are logged with CRITICAL level
- **Trading Cycle**: Interrupts the automated trading loop
- **WebSocket Handlers**: Works with both order placement and send operations
- **Process Monitoring**: Exit code 1 can trigger alerts

## Monitoring

System administrators should:
1. Monitor process exit codes
2. Set up alerts for CRITICAL log messages
3. Check for "SYSTEM SHUTDOWN" messages in logs
4. Investigate the specific error code before restarting

## Future Considerations

While the current implementation uses hard exit, future enhancements could include:
- Configurable error handling strategies
- Attempt to close open positions before shutdown
- Send alerts to external monitoring systems
- Automatic restart with backoff for transient errors

However, the current fail-fast approach is optimal for protecting against financial losses in a low-latency trading environment.

## Related Documents
- [HTX Order API](../api/htx-order-api.md) - Order placement documentation
- [Architecture Overview](../architecture/overview.md) - System design
- [Trading Cycle](./trading-cycle.md) - Automated trading logic

---
*Part of the [V7 Project](../../ROOT_PROMPT.md)*