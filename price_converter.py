"""
Ultra-low latency price converter for dual-exchange trading.
Uses the finest tick granularity across exchanges to preserve precision.
"""

from typing import Dict, Tuple, Optional

class IntegerPriceEngine:
    """
    Converts bid/ask prices to integers using finest tick across exchanges.
    Example: HTX tick=0.1, Binance tick=0.01 → use 0.01 (multiplier=100)
    """
    
    __slots__ = ('_multipliers', '_min_ticks')
    
    def __init__(self):
        # Symbol → (multiplier, min_tick)
        self._multipliers: Dict[str, int] = {}
        self._min_ticks: Dict[str, float] = {}
    
    def register_symbol(self, symbol: str, htx_tick: float, binance_tick: float) -> None:
        """
        Register symbol with ticks from both exchanges.
        Uses the smaller tick (more decimal places) as the base.
        
        Args:
            symbol: Unified symbol (e.g., 'BTC-USDT')
            htx_tick: HTX minimal price tick (e.g., 0.1)
            binance_tick: Binance minimal price tick (e.g., 0.01)
        """
        # Use the smaller tick for finer granularity
        min_tick = min(htx_tick, binance_tick)
        
        # Pre-compute multiplier
        if min_tick >= 1.0:
            multiplier = 1
        else:
            # Count decimal places reliably
            tick_str = f"{min_tick:.10f}".rstrip('0')
            decimal_places = len(tick_str.split('.')[-1])
            multiplier = 10 ** decimal_places
        
        self._multipliers[symbol] = multiplier
        self._min_ticks[symbol] = min_tick
    
    def to_int(self, symbol: str, price: float) -> int:
        """
        Convert float price to integer using finest tick.
        
        Example: BTC-USDT price=45678.95, min_tick=0.01, multiplier=100
        Result: 4567895
        """
        multiplier = self._multipliers.get(symbol, 100)  # Default 0.01 tick
        return int(price * multiplier + 0.5)  # Round to nearest
    
    def to_float(self, symbol: str, price_int: int) -> float:
        """Convert integer price back to float."""
        multiplier = self._multipliers.get(symbol, 100)
        return price_int / multiplier
    


# Optimized BBO with integer prices
class BBO:
    """
    Book Best Offer with integer prices.
    Pre-allocated slots for zero-allocation updates.
    """
    __slots__ = ('received', 'ts', 'symbol', 'bid_px_int', 'bid_qty',
                 'ask_px_int', 'ask_qty', 'exchange')
    
    def __init__(self):
        self.received = 0      # Receipt timestamp (ns)
        self.ts = 0           # Exchange timestamp (ms)
        self.symbol = ''      # Symbol
        self.bid_px_int = 0   # Bid price as integer
        self.bid_qty = 0.0    # Bid quantity (unchanged)
        self.ask_px_int = 0   # Ask price as integer
        self.ask_qty = 0.0    # Ask quantity (unchanged)
        self.exchange = ''    # Exchange name


# Global engine instance
_engine: Optional[IntegerPriceEngine] = None

def initialize_engine() -> IntegerPriceEngine:
    """Initialize at startup after loading metadata from both exchanges."""
    global _engine
    _engine = IntegerPriceEngine()
    return _engine

def get_engine() -> IntegerPriceEngine:
    """Get global engine instance."""
    if _engine is None:
        raise RuntimeError("Price engine not initialized")
    return _engine