# Iteration 04: HTX Symbol Metadata and Leverage Retrieval

**Parent:** [V7 Project](../../../ROOT_PROMPT.md)  
**Created:** 2025-07-27  
**Status:** Complete  
**Duration:** 2 hours

## Objective
Implement a minimal startup-only module to retrieve trading symbol metadata and leverage information from HTX (Huobi) API, including both public and authenticated endpoints.

## Scope
### In Scope
- Retrieve contract information at system startup
- Extract and display all available data fields
- Retrieve leverage information using authenticated API
- Handle errors gracefully without retry
- Support single-letter symbols (e.g., MUSDT → M-USDT)

### Out of Scope
- Retry logic or caching
- Periodic refresh of metadata
- Other authenticated endpoints beyond leverage retrieval

## Implementation

### Files Created
1. **htx_rest_client.py** - Async HTTP client for HTX REST API
   - Uses aiohttp for non-blocking requests
   - Implements context manager pattern
   - Returns raw API responses

2. **symbol_metadata.py** - Data structures and parsing
   - NamedTuple for lightweight metadata storage
   - Parse contract info responses
   - Pretty-print functions for debugging

3. **requirements.txt** - Added aiohttp dependency

### Files Modified
1. **logger.py** - Added SYMBOL_METADATA component
2. **main.py** - Integrated metadata fetch at startup
   - Added symbol format conversion logic
   - Calls metadata retrieval before WebSocket connection
   - Added HTX API credentials for authenticated requests
   - Integrated leverage retrieval in startup flow
3. **htx_rest_client.py** - Enhanced with authentication support
   - Added API key/secret parameters
   - Implemented signature generation for authenticated requests
   - Added get_cross_available_level_rate method for leverage retrieval
4. **symbol_metadata.py** - Extended with leverage information
   - Added LeverageInfo namedtuple
   - Updated SymbolMetadata to include leverage fields
   - Added parse_leverage_info function
   - Enhanced display to show leverage data

## Key Design Decisions

### Symbol Format Handling
- HTX API expects symbols in XXX-USDT format
- Implemented conversion logic:
  - BTCUSDT → BTC-USDT (multi-letter)
  - MUSDT → M-USDT (single-letter)
  - Already formatted symbols pass through unchanged

### Error Handling
- Errors are logged but don't prevent system startup
- WebSocket connection proceeds regardless of metadata fetch outcome
- No retry logic as per requirements

### Data Retrieved
The contract info API provides:
- **contract_code**: Symbol identifier
- **contract_size**: Size per contract unit (e.g., 10.0 for M-USDT)
- **price_tick**: Minimum price increment (e.g., 0.0001)
- **contract_type**: Type of contract (swap, future)
- **contract_status**: 1=normal, 5-8=settling
- **support_margin_mode**: Margin modes supported
- Other metadata fields

### Leverage Information Implementation
**The implementation now successfully retrieves leverage information** using the HTX authenticated API endpoint `/linear-swap-api/v1/swap_cross_available_level_rate`.

Key aspects:
- Uses POST method with authentication parameters in URL
- Requires API key and secret for access
- Returns available leverage levels for cross margin trading
- Field name is `available_level_rate` (matching endpoint name)
- For BTC-USDT: returns leverages from 1x to 200x

## Testing Results

Successfully tested with multiple symbols:

### MUSDT (M-USDT)
- Contract size: 10.0
- Price tick: 0.0001
- Max leverage: Limited or no leverage data available
- WebSocket connection established and receiving BBO updates

### BTCUSDT (BTC-USDT)
- Contract size: 0.001
- Price tick: 0.1
- Max leverage: 200x
- Available leverages: 1-200 (all integer values)
- Successfully retrieved comprehensive leverage data

## Performance Impact
- Minimal - two HTTP requests at startup (contract info + leverage)
- Non-blocking async implementation
- No impact on WebSocket message processing
- Authentication adds negligible overhead

## Future Considerations
1. Consider caching metadata for multi-symbol scenarios
2. Add support for futures contracts (not just perpetual swaps)
3. Implement metadata refresh on reconnection
4. Add support for isolated margin leverage rates
5. Handle rate limiting for authenticated endpoints

## Code Quality
- Follows existing patterns (async-first, minimal abstractions)
- Integrated with existing logging infrastructure
- Maintains separation of concerns
- No external dependencies beyond aiohttp
- Proper error handling for authentication failures
- Clean separation between public and authenticated API calls

## Technical Details

### Authentication Implementation
- HMAC-SHA256 signature generation
- Timestamp-based authentication
- Parameters sorted alphabetically for signature
- POST requests use authentication params in URL query string

### API Endpoints Used
1. **Public**: `/linear-swap-api/v1/swap_contract_info` (GET)
   - No authentication required
   - Returns contract specifications
   
2. **Private**: `/linear-swap-api/v1/swap_cross_available_level_rate` (POST)
   - Requires API key authentication
   - Returns available leverage levels for cross margin
   - Response field: `available_level_rate`

## Related Documents
- [Architecture Overview](../../architecture/overview.md)
- [Logging Architecture](../../architecture/logging.md)
- [Setup Guide](../../implementation/setup.md)
- [Iteration 01](iteration-01.md) - Feed Handler
- [Iteration 02](iteration-02.md) - Logger Implementation
- [Iteration 03](iteration-03.md) - HTX Endpoint Optimization

---
*Part of the [V7 Trading Infrastructure](../../../ROOT_PROMPT.md)*