# V7 Logging Architecture

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-25  
**Last Updated:** 2025-08-01  
**Status:** Final

## Purpose
Document the high-performance logging architecture for the V7 trading infrastructure, including design decisions, implementation details, and usage guidelines.

## Overview
The V7 logging system is designed for minimal latency impact on trading operations while providing comprehensive system observability. It uses in-memory buffering with asynchronous batch writes to achieve microsecond-level logging overhead.

## Architecture Design

### Core Components

1. **Ring Buffer**
   - Fixed-size circular buffer (default: 10,000 entries)
   - Zero allocation after initialization
   - Non-blocking write operations
   - Automatic overflow handling (drops oldest entries)

2. **Async Writer Thread**
   - Dedicated background thread for disk I/O
   - Batch writes (default: 1,000 entries or 100ms intervals)
   - File rotation support (100MB per file, max 10 files)
   - 8KB OS buffer for efficient writes

3. **Component-Based Logging**
   - Hierarchical logging with subsystem tags
   - Currently implemented: `FEED_HANDLER`
   - Future components (planned):
     - `ORDER_ENGINE` - Order management system
     - `SMART_ROUTER` - Smart order routing
     - `RISK_CHECK` - Risk management layer
     - `EXEC_GATEWAY` - Execution gateway

### Performance Characteristics

- **Logging Overhead**: ~200-500 nanoseconds per log entry
- **Memory Usage**: ~500 bytes per buffered entry
- **Write Throughput**: >1M messages/second
- **Latency Impact**: Non-blocking on critical path

## Implementation Details

### Log Levels

```python
DEBUG    = 10  # Normal operations (BBO updates, latency measurements)
INFO     = 20  # System flow, configuration changes
WARNING  = 30  # Recoverable issues
ERROR    = 40  # Failed operations needing attention
CRITICAL = 50  # Severe issues requiring immediate action
```

### Log Format

```
YYYY-MM-DD HH:MM:SS.mmm LEVEL    [COMPONENT]          Message
2025-07-25 14:23:45.123 DEBUG    [FEED_HANDLER]       (received=1724211123456, ts=1724211123456, symbol='BTC-USDT', bid_px=50123.45000000, bid_qty=123.45, ask_px=50124.50000000, ask_qty=110.00, exchange='HTX')
```

### Price Precision
- **Price Fields**: All price fields (`bid_px`, `ask_px`) are logged with 8 decimal places
- **HTX**: Prices converted to float with `%.8f` formatting
- **Binance**: Original string format preserved to maintain full precision
- **Spread Monitor**: All price displays use `%.8f` for consistency

### File Rotation

- **Size Limit**: 100MB per file
- **Rotation Count**: Maximum 10 files
- **Naming Convention**: 
  - Current: `trading.log`
  - Rotated: `trading.log.1` through `trading.log.10`
- **Rotation Strategy**: Oldest file deleted when limit reached

## Usage Guidelines

### Initialization

```python
import logger
from logger import LogLevel

# Default initialization
logger.init_logger()

# Custom configuration
logger.init_logger(
    filename="custom.log",
    buffer_size=20000,
    batch_size=2000,
    flush_interval=0.05,
    min_level=LogLevel.INFO
)
```

### Logging Messages

```python
# Get logger instance
log = logger.get_logger()

# Log with appropriate levels
log.debug(logger.TradingLogger.FEED_HANDLER, "BBO update: %s", bbo_data)
log.info(logger.TradingLogger.FEED_HANDLER, "Connected to exchange")
log.error(logger.TradingLogger.FEED_HANDLER, "Connection failed: %s", error)
```

### Runtime Configuration

```python
# Filter debug messages at runtime
python3 main.py BTCUSDT no-debug

# Normal operation with all log levels
python3 main.py BTCUSDT
```

## Best Practices

### 1. Component Naming
- Use predefined component constants
- Add new components to logger.py as class constants
- Maintain consistent naming across subsystems

### 2. Log Level Selection
- **DEBUG**: Market data updates, latency measurements
- **INFO**: Connection status, configuration changes
- **WARNING**: Reconnection attempts, degraded performance
- **ERROR**: Failed operations, invalid data
- **CRITICAL**: System failures, data corruption

### 3. Performance Considerations
- Avoid string formatting in hot paths (use %s placeholders)
- Batch related log entries when possible
- Monitor dropped message count in production
- Consider increasing buffer size for high-frequency components

### 4. Integration Guidelines
When implementing new components:

1. Add component constant to `TradingLogger` class
2. Initialize logger in component constructor
3. Replace all `print()` statements with appropriate log calls
4. Use consistent log levels across similar operations
5. Include relevant context in log messages

## Monitoring

### Logger Statistics

```python
stats = log.get_stats()
# Returns:
# {
#     'buffer_size': 1234,        # Current entries in buffer
#     'dropped_count': 0,         # Messages dropped due to overflow
#     'write_count': 45678,       # Total messages written
#     'min_level': 'DEBUG',       # Current minimum level
#     'current_file_size': 10485760,  # Current log file size
#     'max_file_size': 104857600,     # Maximum file size (100MB)
#     'max_files': 10             # Maximum rotated files
# }
```

### Production Monitoring Points
- Track `dropped_count` for capacity planning
- Monitor file rotation frequency
- Measure actual logging overhead in critical paths
- Set up alerts for CRITICAL level messages

## Future Enhancements

### Planned Improvements
1. Binary logging format for ultra-low latency
2. Memory-mapped file support
3. Network logging sink for centralized collection
4. Structured logging with native JSON output
5. Per-component log level configuration

### Component Roadmap
As new trading components are added, update the logger with:
- New component constants in `TradingLogger` class
- Component-specific formatting requirements
- Specialized log levels if needed

## Related Documents
- [Architecture Overview](overview.md) - System design principles
- [Setup Guide](../implementation/setup.md) - Installation instructions
- [Iteration Process](../dev/iteration-process.md) - Development workflow

---
*Part of the [V7 Project](../../ROOT_PROMPT.md)*