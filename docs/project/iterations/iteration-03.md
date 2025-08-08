# Iteration 03: HTX Endpoint Optimization for AWS

**Parent:** [ROOT_PROMPT.md](../../../ROOT_PROMPT.md)  
**Started:** 2025-07-27  
**Completed:** 2025-07-27  
**Status:** Complete

## Goals
- [x] Update HTX WebSocket endpoint to AWS-optimized domain
- [x] Test and verify functionality with new endpoint
- [x] Update all documentation to reflect changes
- [x] Document hft-env virtual environment usage

## Deliverables
- [x] Updated feed handler with new HTX endpoint (main.py)
- [x] Updated setup documentation with hft-env instructions
- [x] Updated architecture documentation with endpoint change
- [x] Updated API documentation with primary/alternative endpoints

## Changes Made

### 1. HTX Endpoint Update
- **Old Endpoint:** `wss://api.hbdm.com/linear-swap-ws`
- **New Endpoint:** `wss://api.hbdm.vn/linear-swap-ws`
- **Reason:** The `.vn` endpoint is optimized for AWS users, providing better latency and reliability

### 2. Virtual Environment Documentation
- Added instructions to use existing `/home/ec2-user/hft-env` environment
- Updated all example commands to include environment activation
- Added environment path to systemd service configuration

### 3. Documentation Updates
- **setup.md:** Added hft-env usage instructions and updated network optimization section
- **overview.md:** Updated architecture diagram and latency discussion
- **htx-websocket.md:** Added primary/alternative endpoint documentation

## Technical Verification
- Successfully connected to new endpoint
- Confirmed BBO data flow with correct format
- Verified subscription mechanism works properly
- Tested with BTCUSDT symbol

## Test Results
```
2025-07-27 16:24:33.199 INFO     [FEED_HANDLER]       Subscription successful
2025-07-27 16:24:33.199 DEBUG    [FEED_HANDLER]       (received=1753633473199, ts=1753633473110, symbol='BTC-USDT', bid_px=119338.8, bid_qty=14730, ask_px=119338.9, ask_qty=598, exchange='HTX')
```

## Benefits
- **Reduced Latency:** AWS-optimized endpoint provides faster response times
- **Improved Reliability:** Better connectivity for AWS EC2 instances
- **No Code Changes Required:** Only endpoint URL needed updating

## Notes
- The change is backward compatible - old endpoint still works if needed
- All existing functionality remains unchanged
- Performance characteristics remain the same

## Related Documents
- [Setup Guide](../../implementation/setup.md) - Updated with new instructions
- [Architecture Overview](../../architecture/overview.md) - Updated with endpoint info
- [HTX WebSocket API](../../api/htx-websocket.md) - Updated with endpoint documentation

---
*Part of the [V7 Project](../../../ROOT_PROMPT.md)*