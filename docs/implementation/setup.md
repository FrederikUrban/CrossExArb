# V7 Trading System Setup Guide

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-25  
**Last Updated:** 2025-07-29  
**Status:** Active

## Purpose
Provide setup and installation instructions for the V7 automated trading system, which includes dual-exchange market data feeds (HTX + Binance), order execution, and automated trading cycles.

## Prerequisites

### System Requirements
- Python 3.12 or higher
- Unix-like operating system (Linux/macOS)
- Internet connectivity for WebSocket connections
- Terminal with UTF-8 support

### Python Dependencies
```bash
# External dependencies
pip install websockets orjson aiohttp
```

### API Requirements
- HTX API credentials (API Key and Secret)
- Permissions: Trade and Read
- IP whitelist recommended for production

## Installation

### 1. Clone or Download
```bash
# If using git
git clone <repository-url> v7
cd v7

# Or create directory manually
mkdir -p v7
cd v7
# Copy main.py to this directory
```

### 2. Install Dependencies

**Option A: Use existing hft-env (Recommended for AWS EC2)**
```bash
# Activate the pre-configured virtual environment
source /home/ec2-user/hft-env/bin/activate

# Verify dependencies are installed
pip list | grep -E "(websockets|orjson|aiohttp)"
```

**Option B: Create new virtual environment**
```bash
# Create virtual environment
python3.12 -m venv venv
source venv/bin/activate

# Install dependencies
pip install websockets orjson aiohttp
```

### 3. Set Up API Credentials

**CRITICAL: Never hardcode credentials in source code!**

```bash
# Set environment variables (temporary)
export HTX_API_KEY="your-api-key-here"
export HTX_API_SECRET="your-api-secret-here"

# Or create .env file (DO NOT commit to git)
echo "HTX_API_KEY=your-api-key-here" > .env
echo "HTX_API_SECRET=your-api-secret-here" >> .env
echo ".env" >> .gitignore  # Ensure it's ignored
```

### 4. Verify Installation
```bash
# Check Python version
python3 --version
# Should show: Python 3.12.x

# Check all dependencies
python3 -c "import websockets, orjson, aiohttp; print('All dependencies installed')"

# Verify credentials are set
python3 -c "import os; assert os.getenv('HTX_API_KEY'), 'HTX_API_KEY not set'"
```

## Usage

### ⚠️ WARNING: Live Trading System
**This system executes real trades with real money. Use with caution!**

### Basic Usage
```bash
# Ensure virtual environment is activated
source /home/ec2-user/hft-env/bin/activate  # or your venv path

# Set credentials (if not already set)
export HTX_API_KEY="your-api-key"
export HTX_API_SECRET="your-api-secret"

# Run the trading system
python3 main.py SYMBOL
```

**Parameters:**
- `SYMBOL`: HTX linear perpetual contract symbol 
  - Accepts both formats: XXXUSDT or XXX-USDT
  - Examples: BTCUSDT, BTC-USDT, ETHUSDT, ETH-USDT
  - Automatically converts XXXUSDT to XXX-USDT format
- `no-debug` (optional): Suppress DEBUG level log messages
  - When specified, only INFO, WARNING, ERROR, and CRITICAL messages are logged
  - Useful for production environments or when reducing log verbosity

### Trading Behavior
The system will:
1. Connect to dual market data feeds:
   - HTX WebSocket for HTX BBO data
   - Binance WebSocket for Binance futures BBO data
2. Fetch symbol metadata (leverage, contract size) from HTX
3. Start automated trading cycle on HTX:
   - Every hour: Open long and short positions (10 contracts each)
   - Hold for 10 seconds
   - Close both positions
   - Wait for next cycle

**Note:** Currently, orders are only executed on HTX. Binance feed provides additional market data for future cross-exchange strategies.

### Examples
```bash
# Always activate environment and set credentials first
source /home/ec2-user/hft-env/bin/activate
export HTX_API_KEY="your-api-key"
export HTX_API_SECRET="your-api-secret"

# Trade Bitcoin perpetual (both formats work)
python3 main.py BTCUSDT    # Automatically converted to BTC-USDT
python3 main.py BTC-USDT   # Direct format

# Trade Ethereum perpetual
python3 main.py ETHUSDT    # Automatically converted to ETH-USDT

# Trade smaller contracts (less capital required)
python3 main.py MUSDT      # M perpetual (single letter symbols supported)
python3 main.py DOGEUSDT   # Dogecoin perpetual

# Run with reduced logging (no DEBUG messages)
python3 main.py BTCUSDT no-debug

# Test mode (no real trades - NOT YET IMPLEMENTED)
# python3 main.py BTCUSDT --test  # Future feature
```

### Expected Output

**System Startup:**
```
2025-07-28 10:00:00.123 INFO     [FEED_HANDLER]       Starting HTX + Binance integrated system for symbol: BTCUSDT
2025-07-28 10:00:00.234 INFO     [SYMBOL_METADATA]    Fetching symbol metadata for BTC-USDT
2025-07-28 10:00:00.456 INFO     [SYMBOL_METADATA]    Symbol BTC-USDT: contract_size=0.001, leverage_available=[1, 2, 3, 5, 10, 20, 30, 50, 75, 100, 125]
2025-07-28 10:00:00.567 INFO     [FEED_HANDLER]       HTX: Connecting to wss://api.hbdm.vn/linear-swap-ws
2025-07-28 10:00:00.578 INFO     [FEED_HANDLER]       Binance: Connecting to wss://fstream.binance.com/ws/btcusdt@bookTicker
2025-07-28 10:00:00.678 INFO     [ORDER_ENGINE]       Order client connecting to wss://api.hbdm.vn/linear-swap-trade
2025-07-28 10:00:00.789 INFO     [ORDER_ENGINE]       Authentication successful for user 54321821
2025-07-28 10:00:00.890 INFO     [FEED_HANDLER]       HTX: Subscription successful: market.BTC-USDT.bbo
2025-07-28 10:00:00.891 INFO     [FEED_HANDLER]       Binance: Subscribed to btcusdt@bookTicker via URL
```

**Trading Cycle:**
```
2025-07-28 10:00:00.890 INFO     [ORDER_ENGINE]       Opening trading positions...
2025-07-28 10:00:00.891 INFO     [ORDER_ENGINE]       Placing order: buy open 10 @ market (leverage: 125)
2025-07-28 10:00:00.892 INFO     [ORDER_ENGINE]       Placing order: sell open 10 @ market (leverage: 125)
2025-07-28 10:00:10.900 INFO     [ORDER_ENGINE]       Closing trading positions...
2025-07-28 10:00:10.901 INFO     [ORDER_ENGINE]       Placing order: sell close 10 @ market (leverage: 125)
2025-07-28 10:00:10.902 INFO     [ORDER_ENGINE]       Placing order: buy close 10 @ market (leverage: 125)
2025-07-28 10:00:10.903 INFO     [ORDER_ENGINE]       Trading cycle complete. Next cycle in 3590 seconds
```

**Market Data (DEBUG level):**
```
2025-07-28 10:00:01.123 DEBUG    [FEED_HANDLER]       (received=1753449097643, ts=1753449097640, symbol='BTC-USDT', bid_px=116133.5, bid_qty=10180, ask_px=116133.6, ask_qty=5148, exchange='HTX')
2025-07-28 10:00:01.124 DEBUG    [FEED_HANDLER]       (received=1753449097644, ts=1753449097642, symbol='BTC-USDT', bid_px=116133.4, bid_qty=4.531, ask_px=116133.5, ask_qty=13.986, exchange='BINANCE')
```

**Note:** BBO data is received from both exchanges simultaneously. The 'exchange' field identifies the source.

## Troubleshooting

### API Credential Issues
```
ValueError: HTX_API_KEY and HTX_API_SECRET must be set in environment
```
**Solution:** Set environment variables:
```bash
export HTX_API_KEY="your-api-key"
export HTX_API_SECRET="your-api-secret"
```

### Authentication Failed
```
Authentication failed: err-code=403
```
**Solution:** 
- Verify API key and secret are correct
- Check API permissions include Trade and Read
- Ensure IP whitelist includes your server IP

### Order Placement Errors
```
Order error: {'err-code': 1047, 'err-msg': 'Insufficient margin'}
```
**Solution:** 
- Check account balance
- Reduce position size
- Lower leverage

### Connection Issues
```
Connection failed: [Errno -3] Temporary failure in name resolution. Retrying in 1.0s
```
**Solution:** Check internet connectivity and DNS resolution

### Invalid Symbol
```
# HTX Error:
Subscription error: {'id': 'bbo_INVALID', 'status': 'error', 'err-code': 'bad-request', 'err-msg': 'invalid topic market.INVALID.bbo'}

# Binance Error:
Binance error: code=-1121, msg=Invalid symbol.
Symbol musdt does not exist on Binance
```
**Solution:** 
- Verify symbol exists on the exchange
- HTX uses XXX-USDT format internally
- Binance uses lowercase xxxusdt format
- If symbol only exists on one exchange, that feed will stop but the other continues

### Missing Dependencies
```
ModuleNotFoundError: No module named 'aiohttp'
```
**Solution:** Install all dependencies: `pip install websockets orjson aiohttp`

## Performance Tuning

### Network Optimization
```bash
# Check network latency to HTX (using AWS-optimized endpoint)
ping api.hbdm.vn

# Monitor bandwidth usage
nethogs python3
```

**Note:** The system now uses `api.hbdm.vn` endpoint which is optimized for AWS users, providing better latency and reliability compared to the standard `api.hbdm.com` endpoint.

### Process Priority (Linux)
```bash
# Run with higher priority
nice -n -10 python3 main.py BTCUSDT

# Or use real-time scheduling (requires permissions)
chrt -f 50 python3 main.py BTCUSDT
```

### CPU Affinity
```bash
# Pin to specific CPU core
taskset -c 0 python3 main.py BTCUSDT
```

## Monitoring

### Trading Activity
```bash
# Monitor all trading operations
tail -f trading.log | grep ORDER_ENGINE

# Watch for order placements
tail -f trading.log | grep "Placing order"

# Track trading cycles
tail -f trading.log | grep "Trading cycle"

# Monitor for errors
tail -f trading.log | grep -E "(ERROR|CRITICAL|err-code)"
```

### Market Data Monitoring
```bash
# Monitor both exchanges
tail -f trading.log | grep "exchange=" | grep -E "(HTX|BINANCE)"

# Count messages per exchange
tail -n 1000 trading.log | grep "exchange=" | awk -F"exchange='" '{print $2}' | awk -F"'" '{print $1}' | sort | uniq -c

# Watch Binance feed only
tail -f trading.log | grep "BINANCE"

# Watch HTX feed only  
tail -f trading.log | grep "exchange='HTX'"
```

### Position Tracking
```bash
# Count open/close operations
grep -c "open" trading.log | grep "Placing order"
grep -c "close" trading.log | grep "Placing order"

# Check order confirmations
grep "order_id" trading.log
```

### Log File Management
```bash
# Monitor log file in real-time
tail -f trading.log

# Check log file size
ls -lh trading.log*

# Count messages by component
grep -c "FEED_HANDLER" trading.log
grep -c "ORDER_ENGINE" trading.log
grep -c "SYMBOL_METADATA" trading.log
```

### Log Rotation
- Logs automatically rotate at 100MB
- Maximum 10 log files kept (trading.log, trading.log.1, ..., trading.log.10)
- Oldest logs are automatically deleted

## Integration Examples

### Pipe to Another Process
```bash
# Send to data processor
python3 main.py BTCUSDT | python3 process_bbo.py

# Send to file with rotation
python3 main.py BTCUSDT | rotatelogs -n 10 bbo_data.log 100M
```

### Systemd Service (Linux)
```ini
[Unit]
Description=V7 HTX Feed Handler
After=network.target

[Service]
Type=simple
User=trader
WorkingDirectory=/opt/v7
Environment="PATH=/home/ec2-user/hft-env/bin:/usr/local/bin:/usr/bin:/bin"
ExecStart=/home/ec2-user/hft-env/bin/python /opt/v7/main.py BTCUSDT
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

## Security Considerations

### API Credentials
- **NEVER hardcode credentials in source code**
- Use environment variables or secure vaults
- Rotate API keys regularly
- Set IP whitelist on HTX account
- Use read-only keys for monitoring

### Network Security
- All connections use TLS/WSS
- Authentication uses HMAC-SHA256
- Consider firewall rules for production
- Monitor for unusual API activity

### Process Isolation
```bash
# Run with limited privileges
sudo useradd -r -s /bin/false v7trader
sudo -u v7trader python3 main.py BTCUSDT
```

### Risk Management
- Start with small position sizes
- Monitor account balance regularly
- Set up alerts for large losses
- Have emergency stop procedures

## Risk Warning

**IMPORTANT:** This is a live trading system that executes real trades with real money. By running this system:
- You accept full responsibility for any trading losses
- You understand the risks of automated trading
- You have tested the system thoroughly
- You have appropriate risk management in place

## Related Documents
- [Architecture Overview](../architecture/overview.md) - System design
- [Trading Cycle](trading-cycle.md) - Automated trading logic
- [API Security](../security/api-credentials.md) - Credential management
- [Configuration](configuration.md) - System parameters
- [HTX Order API](../api/htx-order-api.md) - Order execution details
- [Symbol Metadata](../project/iterations/iteration-04.md) - Metadata integration

---
*Part of the [V7 Project](../../ROOT_PROMPT.md)*