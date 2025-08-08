"""
Integration example for price converter with existing feed handlers.
Shows minimal changes required for integer price conversion.
"""

# Example integration points:

# 1. During startup (main.py), after loading metadata:
async def initialize_price_conversion(htx_metadata, binance_metadata):
    """Initialize price engine with finest ticks from both exchanges."""
    from price_converter import initialize_engine
    
    engine = initialize_engine()
    
    # Register each symbol with ticks from both exchanges
    for symbol in ['BTC-USDT', 'ETH-USDT']:  # Your symbol list
        htx_tick = htx_metadata.get(symbol, {}).get('price_tick', 0.1)
        binance_tick = binance_metadata.get(symbol, {}).get('price_tick', 0.01)
        engine.register_symbol(symbol, htx_tick, binance_tick)
    
    return engine


# 2. In HTXFeedHandler._process_bbo():
def _process_bbo_with_int(self, data, engine):
    """Modified BBO processing with integer conversion."""
    # Original parsing
    ch = data.get('ch', '')
    if not ch.endswith('.bbo'):
        return
    
    tick = data.get('tick', {})
    symbol = self._extract_symbol(ch)
    
    # Get float prices
    bid_price = float(tick.get('bid', [0])[0])
    ask_price = float(tick.get('ask', [0])[0])
    
    # Convert to integers immediately
    bid_int = engine.to_int(symbol, bid_price)
    ask_int = engine.to_int(symbol, ask_price)
    
    # Store for order execution (keep both for compatibility)
    self.last_bid = bid_price  # For API calls that need float
    self.last_ask = ask_price
    self.last_bid_int = bid_int  # For calculations
    self.last_ask_int = ask_int
    
    # Log with integer prices
    self.log.debug(
        f"BBO|{symbol}|bid:{bid_int}|ask:{ask_int}|"
        f"bidQ:{tick.get('bid', [0, 0])[1]}|askQ:{tick.get('ask', [0, 0])[1]}"
    )


# 3. In BinanceFeedHandler._handle_book_ticker():
def _handle_book_ticker_with_int(self, msg, engine):
    """Modified Binance book ticker with integer conversion."""
    # Original parsing
    bid_price = float(msg.get('b', 0))
    ask_price = float(msg.get('a', 0))
    symbol = self._normalize_symbol(msg.get('s', ''))
    
    # Convert to integers
    bid_int = engine.to_int(symbol, bid_price)
    ask_int = engine.to_int(symbol, ask_price)
    
    # Store both representations
    self.last_bid = bid_price
    self.last_ask = ask_price
    self.last_bid_int = bid_int
    self.last_ask_int = ask_int
    
    # Signal price update
    self.price_event.set()


# 4. For value calculations (now using integers):
def calculate_value_with_int_prices(
    target_value_cents: int,  # $10 = 1000 cents
    bid_int: int,
    ask_int: int,
    engine,
    symbol: str,
    contract_size: float = None
):
    """
    Calculate order size using integer prices.
    Eliminates floating-point errors in value calculations.
    """
    # Use ask price for buy value calculations (conservative)
    # Convert back to float for order API (required by exchanges)
    price_for_calc = engine.to_float(symbol, ask_int)
    
    if contract_size:  # HTX
        # contracts = value / (price * contract_size)
        contracts = int(target_value_cents / (price_for_calc * contract_size * 100))
        return max(1, contracts)
    else:  # Binance
        # quantity = value / price
        quantity = target_value_cents / (price_for_calc * 100)
        return quantity


# 5. For order pricing (one tick better):
def get_order_price_int(
    side: str,
    bid_int: int,
    ask_int: int,
    aggressive: bool = True
) -> int:
    """
    Get order price as integer.
    Returns price one tick better than market if aggressive.
    """
    if side == 'BUY':
        # For buy: use ask - 1 tick (more aggressive than bid)
        return ask_int - 1 if aggressive else bid_int
    else:
        # For sell: use bid + 1 tick (more aggressive than ask)
        return bid_int + 1 if aggressive else ask_int