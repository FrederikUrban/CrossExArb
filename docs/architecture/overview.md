# V7 Architecture Overview

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-25  
**Last Updated:** 2025-08-01  
**Status:** Active

## Purpose
Document the high-level architecture of the V7 low-latency trading infrastructure, which has evolved from a feed handler to a fully integrated automated trading system.

## System Overview
V7 is a high-performance trading infrastructure designed for minimal latency and maximum reliability. The system has evolved to support multi-exchange market data feeds while maintaining automated trading on HTX (Huobi) linear perpetual futures. The current implementation features:
- Dual-exchange BBO feeds: HTX and Binance simultaneous market data
- Real-time BBO market data processing with sub-millisecond latency
- Value-based trading calculations for target USDT amounts
- WebSocket-based order execution with fire-and-forget pattern
- Automated trading cycles with configurable parameters
- Symbol metadata integration for contract specifications
- High-performance logging with ~3.5μs overhead
- Automatic symbol format conversion between exchanges
- Price tracking in feed handlers for real-time calculations

## Architecture Principles
1. **Minimal Latency**: Every design decision prioritizes speed
2. **Surgical Implementation**: No unnecessary abstractions or features
3. **Async-First**: Leveraging Python's asyncio for concurrent operations
4. **Memory Efficiency**: Using lightweight data structures (namedtuple, etc.)
5. **Resilient Connectivity**: Automatic reconnection with exponential backoff

## Component Architecture

### System Overview
```
┌─────────────────────┐
│   main.py           │
│   Entry Point       │
└──────────┬──────────┘
           │
┌──────────▼────────────────────────────────────────────┐
│  Integrated Trading System                             │
│  ┌─────────────────┐  ┌──────────────────┐           │
│  │ HTXFeedHandler  │  │BinanceFeedHandler│           │
│  │ - HTX BBO data  │  │ - Binance BBO    │           │
│  │ - Gzip support  │  │ - Plain JSON     │           │
│  │ - 5s heartbeat  │  │ - 3min heartbeat │           │
│  └────────┬────────┘  └────────┬─────────┘           │
│           │                     │                      │
│  ┌────────▼─────────────────────▼────────┐            │
│  │         Unified BBO Output             │            │
│  │    (exchange-agnostic format)          │            │
│  └────────────────┬──────────────────────┘            │
│                   │                                    │
│  ┌────────────────▼────────────┐  ┌──────────────────┐│
│  │  ValueBasedCalculator        │  │  trading_cycle() ││
│  │  - Target USDT calculations  │  │  - Hourly exec   ││
│  │  - Exchange qty conversion   │  │  - Open/close    ││
│  │  - Price-based sizing        │  │  - Risk limits  ││
│  └────────────────┬─────────────┘  └──────────────────┘│
│                   │                                    │
│  ┌────────────────▼────────────┐                      │
│  │     HTXOrderClient           │                      │
│  │  - Order execution           │                      │
│  │  - Position management       │                      │
│  │  - WebSocket auth            │                      │
│  └──────────────────────────────┘                      │
└────────────────────────────────────────────────────────┘
               │               │
     ┌─────────▼────────┐  ┌───▼──────────────┐
     │ TradingLogger  │  │ Symbol Metadata  │
     │ - Ring buffer  │  │ - REST client    │
     │ - Async writer │  │ - Leverage data  │
     │ - Components   │  │ - Contract specs │
     └─────────┬────────┘  └──────────────────┘
               │
     ┌─────────▼────────┐
     │ trading.log    │
     │ (100MB rotate) │
     └──────────────────┘

 External Connections:
 ┌─────────────────────┐  ┌─────────────────────┐  ┌─────────────────────┐
 │  HTX WebSocket      │  │  Binance WebSocket  │  │  HTX REST API       │
 │  Market Data        │  │  Market Data        │  │  Symbol Metadata    │
 │  (api.hbdm.vn)      │  │  (fstream.binance)  │  │  (api.hbdm.com)     │
 └─────────────────────┘  └─────────────────────┘  └─────────────────────┘
```

### Core Components

#### Integrated Trading System (main.py)
The main module now contains a fully integrated trading system with multi-exchange support:

##### Feed Handlers
**HTXFeedHandler (main.py)**
- Handles WebSocket connection to HTX exchange (using AWS-optimized endpoint api.hbdm.vn)
- Processes BBO (Best Bid/Offer) messages in real-time
- Manages 5-second heartbeat/ping-pong protocol
- Implements automatic reconnection with exponential backoff
- Symbol format conversion (BTCUSDT → BTC-USDT)
- Gzip message decompression
- Tracks bid/ask prices for value calculations

**BinanceFeedHandler (binance_feed_handler.py)**
- Connects to Binance futures WebSocket (fstream.binance.com)
- URL-based subscription pattern
- Plain JSON messages (no compression)
- 3-minute ping frame handling
- Graceful handling of invalid symbols
- Outputs identical BBO format as HTX
- Tracks bid/ask prices for value calculations

##### HTXOrderClient (Embedded)
- WebSocket connection to HTX trading endpoint (api.hbdm.com)
- HMAC-SHA256 authentication for secure trading
- Market order placement (buy/sell, open/close)
- Fire-and-forget async execution pattern
- Uses standard `json.dumps()` for HTX compatibility (not orjson)

##### Trading Cycle Logic
- Automated hourly trading cycles (3600 seconds)
- Opens simultaneous long and short positions
- Dynamic position size based on VALUE_TARGET_USDT (10 USDT)
- 10-second position hold time
- Automatic position closure
- Continuous operation with error recovery

##### Value-Based Calculator
- **value_calculator.py**: Calculates quantities for target USDT value
- Handles HTX contract-based vs Binance direct quantity differences
- Ensures both exchanges trade same USDT value
- Uses real-time prices from feed handlers
- Executes at startup to show calculated quantities

#### Symbol Metadata System
- **htx_rest_client.py**: REST API client for HTX contract specifications
- **binance_rest_client.py**: REST API client for Binance futures metadata
- **symbol_metadata.py**: Unified data structures and parsing functions
- Retrieves leverage options, contract size, price tick from both exchanges
- Authenticated endpoints for complete leverage information
- Integrated at startup for trading configuration

### Logger Module (logger.py)
- **High-performance logging** with ~3.5μs overhead per call
- **Ring buffer** for in-memory message queuing
- **Async writer thread** for non-blocking disk I/O
- **File rotation** at 100MB with max 10 files
- **Component-based** logging for subsystem identification
- **Runtime filtering** via no-debug flag

### Data Flow

#### 1. Initialization Phase
- CLI receives symbol argument (e.g., BTC-USDT)
- Symbol metadata fetched via REST API
  - Contract specifications (size, tick)
  - Available leverage options
- Feed handlers started for price discovery
- Value-based calculations performed:
  - Wait for real-time prices
  - Calculate quantities for target USDT value
  - Display results for both exchanges
- WebSocket connections established:
  - Market data feed (api.hbdm.vn)
  - Order execution (api.hbdm.com)
- Authentication performed for order client

#### 2. Market Data Processing
- Raw WebSocket messages from both HTX and Binance feeds
- JSON parsing with orjson for speed
- Exchange-specific message handling:
  - HTX: Gzip decompression, ping/pong, subscription confirmations
  - Binance: Direct JSON, bookTicker events, error codes
- Unified BBO output format:
  ```
  (received, ts, symbol, bid_px, bid_qty, ask_px, ask_qty, exchange)
  ```
- BBO data logged at DEBUG level with exchange identifier
- Real-time price updates from multiple exchanges

#### 3. Trading Execution Flow
- Trading cycle runs every hour:
  1. Open long position (market buy)
  2. Open short position (market sell)
  3. Hold positions for 10 seconds
  4. Close long position (market sell)
  5. Close short position (market buy)
- Orders sent via WebSocket with:
  - HMAC-SHA256 signed messages
  - Leverage from symbol metadata (max available)
  - Fixed 10-contract size
- Fire-and-forget pattern (no order confirmation wait)

#### 4. Error Handling & Recovery
- Market data disconnections:
  - Automatic reconnection with exponential backoff
  - Max 60-second retry delay
- Order execution failures:
  - Logged but don't stop trading cycle
  - Next cycle attempts fresh positions
- Logger overflow protection:
  - Ring buffer drops messages rather than blocking
  - Stats tracking for monitoring

## Performance Considerations

### Memory Layout
- **Direct field extraction**: No intermediate BBO object allocation
- **orjson native types**: Faster parsing with less memory overhead
- **Pre-allocated where possible**: Future optimization target

### Latency Sources
1. **Network RTT**: Minimized by using AWS-optimized endpoint (api.hbdm.vn) and persistent connection
2. **JSON Parsing**: Optimized with orjson (2-3x faster)
3. **Python GIL**: Single-threaded processing (sufficient for single feed)

### Implemented Optimizations
- **orjson**: 2-3x faster JSON parsing (implemented with UTF-8 encoding for WebSocket compatibility)
- Direct field access without intermediate objects
- Single timestamp call per message
- **Non-blocking logger**: ~3.5μs overhead with ring buffer
- **Async log writes**: Separate thread for disk I/O
- **Efficient file rotation**: Automatic 100MB file limits
- **Order Executor Optimizations** (Completed 2025-01-29):
  - Phase 1: Surgical fixes achieved 21% latency reduction
  - Phase 2: Message pool operations at ~1.12μs
  - Phase 3: TCP_NODELAY and socket buffer optimizations
  - Phase 4: Connection reliability with health monitoring
  - See [order-executor-latency-optimization.md](../optimization/order-executor-latency-optimization.md) for details

### Future Optimizations
- Investigate `uvloop` for better async performance
- Connection pooling for multiple symbols
- Binary output format for downstream consumers
- If sub-25μs required:
  - Binary Protocol Wrapper (Option C)
  - C++ Extension for critical path (Option D)
  - Kernel bypass networking (Option E)

## Scalability Path

### Horizontal Scaling
```
Symbol A ──┐
Symbol B ──┼── Feed Manager ── Normalized Output
Symbol C ──┘   (future)
```

### Vertical Scaling
- Multiple exchange support
- Unified data model
- Central order book aggregation

## Security Considerations

### Current Issues (CRITICAL)
- **API credentials hardcoded in main.py** - Major security risk
- Credentials should be moved to environment variables or secure vault
- No credential rotation mechanism

### Implemented Security
- TLS WebSocket connections for all communications
- HMAC-SHA256 authentication for order execution
- Input validation on symbol names
- No arbitrary file I/O or command execution

### Recommendations
1. **Immediate**: Remove hardcoded credentials from source
2. **Use environment variables**: `HTX_API_KEY`, `HTX_API_SECRET`
3. **Implement secure config**: Encrypted configuration file
4. **Add credential rotation**: Periodic key updates
5. **Audit logging**: Track all trading operations

## Monitoring Points
Current instrumentation:
- **Logger statistics**: Buffer usage, dropped messages, write counts
- **Log levels**: DEBUG, INFO, WARNING, ERROR, CRITICAL
- **File rotation**: Automatic at 100MB boundaries
- **Component tagging**: FEED_HANDLER (more to come)

Future iterations should instrument:
- Connection uptime metrics
- Message latency (exchange timestamp vs receipt)
- Reconnection frequency
- Message processing rate

## Configuration & Parameters

### Current Trading Parameters
```python
VALUE_TARGET_USDT = 10.0  # Target value per position (dynamically calculated to contracts)
POSITION_HOLD_TIME = 10  # seconds
TRADING_CYCLE_INTERVAL = 3600  # 1 hour
```

### Future Configuration System
- Environment-based configuration
- Runtime parameter adjustment
- Per-symbol configuration support
- Risk limits and controls

## Known Issues & Technical Debt

1. **Code Organization**
   - Monolithic main.py with multiple responsibilities
   - Duplicate HTXOrderClient in htx_order_client.py
   - Should refactor into separate modules

2. **JSON Encoding**
   - Order messages require `json.dumps()` not orjson
   - HTX WebSocket doesn't accept orjson's byte output
   - Different from market data feed requirements

3. **Configuration Management**
   - No configuration files despite planned architecture
   - All parameters hardcoded
   - No runtime adjustment capability

## Related Documents
- [Logging Architecture](logging.md) - Detailed logging system design
- [Components Detail](components.md) - Deep dive into each component
- [Data Flow](data-flow.md) - Detailed message flow analysis
- [HTX WebSocket API](../api/htx-websocket.md) - Exchange-specific details
- [HTX Order API](../api/htx-order-api.md) - Order execution details
- [Setup Guide](../implementation/setup.md) - Installation and usage
- [Iteration 05](../project/iterations/iteration-05.md) - HTX Order execution
- [Iteration 08](../project/iterations/iteration-08.md) - Value-based calculations
- [Value-Based Trading](../implementation/value-based-trading.md) - Calculation methodology
- [Spread Execution](../implementation/spread-execution.md) - Real-time arbitrage execution logic

---
*Part of the [V7 Project](../../ROOT_PROMPT.md)*