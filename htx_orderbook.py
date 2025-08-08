#!/usr/bin/env python3
"""
HTX High-Performance Order Book Implementation
Handles incremental updates, snapshots, and trade validation
"""

import numpy as np
import time
from typing import Dict, Any, Tuple, Optional, List
from dataclasses import dataclass
import bisect

@dataclass
class OrderBookStats:
    """Performance and accuracy metrics"""
    update_count: int = 0
    incremental_updates: int = 0
    snapshot_updates: int = 0
    trade_validations: int = 0
    trade_adjustments: int = 0
    stale_book_warnings: int = 0
    version_gaps: int = 0
    out_of_order_updates: int = 0
    last_update_latency_us: float = 0.0
    avg_update_latency_us: float = 0.0

class HTXOrderBook:
    """
    High-performance order book with dual-stream updates and trade validation.
    Maintains both full depth and fast-access top levels.
    """
    
    def __init__(self, symbol: str, execution_levels: int = 20):
        self.symbol = symbol
        self.execution_levels = execution_levels
        
        # Fast execution arrays (pre-allocated)
        self.bid_prices = np.zeros(execution_levels, dtype=np.float64)
        self.bid_sizes = np.zeros(execution_levels, dtype=np.float64)
        self.ask_prices = np.zeros(execution_levels, dtype=np.float64)
        self.ask_sizes = np.zeros(execution_levels, dtype=np.float64)
        
        # Full book state (all levels)
        self._full_bids: Dict[float, float] = {}  # price -> size
        self._full_asks: Dict[float, float] = {}  # price -> size
        
        # Timing and sequencing
        self.last_tick_id = 0  # HTX timestamp (seconds)
        self.last_update_time_ns = 0  # Local time
        self.last_incremental_time_ns = 0
        self.last_snapshot_time_ns = 0
        self.last_version = None  # Incremental version tracking
        
        # Trade tracking
        self.last_trade_price = 0.0
        self.last_trade_time_ns = 0
        self.last_trade_side = ""
        self.last_trade_valid = True
        
        # Performance tracking
        self.stats = OrderBookStats()
        self._update_latencies = np.zeros(1000, dtype=np.float64)
        self._latency_idx = 0
        
    def update_from_incremental(self, data: Dict[Any, Any], receive_time_ns: int) -> None:
        """
        Process incremental depth update.
        Only changed levels are sent after initial snapshot.
        """
        start_time_ns = time.perf_counter_ns()
        
        tick = data.get('tick', {})
        tick_id = tick.get('id', 0)  # HTX timestamp
        version = tick.get('version')
        event = tick.get('event', 'update')
        
        # Check timestamp ordering
        if tick_id <= self.last_tick_id:
            self.stats.out_of_order_updates += 1
            return  # Ignore old update
            
        # Track version gaps
        if self.last_version is not None and version and version != self.last_version + 1:
            self.stats.version_gaps += 1
            
        self.last_version = version
        self.last_tick_id = tick_id
        
        if event == 'snapshot':
            # Initial full book snapshot
            self._apply_full_snapshot(tick)
        else:
            # Incremental update - only changed levels
            self._apply_incremental_update(tick)
            
        # Update timing
        self.last_update_time_ns = receive_time_ns
        self.last_incremental_time_ns = receive_time_ns
        
        # Track performance
        latency_us = (time.perf_counter_ns() - start_time_ns) / 1000
        self._track_latency(latency_us)
        self.stats.incremental_updates += 1
        self.stats.update_count += 1
        
    def update_from_snapshot(self, data: Dict[Any, Any], receive_time_ns: int) -> None:
        """
        Process full snapshot update.
        Complete book replacement.
        """
        start_time_ns = time.perf_counter_ns()
        
        tick = data.get('tick', {})
        tick_id = tick.get('id', 0)
        
        # Check timestamp ordering
        if tick_id <= self.last_tick_id:
            self.stats.out_of_order_updates += 1
            return
            
        self.last_tick_id = tick_id
        
        # Apply full snapshot
        self._apply_full_snapshot(tick)
        
        # Update timing
        self.last_update_time_ns = receive_time_ns
        self.last_snapshot_time_ns = receive_time_ns
        
        # Track performance
        latency_us = (time.perf_counter_ns() - start_time_ns) / 1000
        self._track_latency(latency_us)
        self.stats.snapshot_updates += 1
        self.stats.update_count += 1
        
    def _apply_full_snapshot(self, tick: Dict[Any, Any]) -> None:
        """Apply complete book snapshot"""
        bids = tick.get('bids', [])
        asks = tick.get('asks', [])
        
        # Clear and rebuild full state
        self._full_bids.clear()
        self._full_asks.clear()
        
        # Populate full book
        for price, size in bids:
            self._full_bids[float(price)] = float(size)
            
        for price, size in asks:
            self._full_asks[float(price)] = float(size)
            
        # Update execution arrays directly (already sorted)
        self._update_execution_arrays_direct(bids, asks)
        
    def _apply_incremental_update(self, tick: Dict[Any, Any]) -> None:
        """Apply incremental changes to book"""
        bids = tick.get('bids', [])
        asks = tick.get('asks', [])
        
        # Update bid levels
        for price, size in bids:
            price = float(price)
            size = float(size)
            if size > 0:
                self._full_bids[price] = size
            elif price in self._full_bids:
                del self._full_bids[price]
                
        # Update ask levels
        for price, size in asks:
            price = float(price)
            size = float(size)
            if size > 0:
                self._full_asks[price] = size
            elif price in self._full_asks:
                del self._full_asks[price]
                
        # Rebuild execution arrays from full state
        self._rebuild_execution_arrays()
        
    def _update_execution_arrays_direct(self, bids: List, asks: List) -> None:
        """Direct update of execution arrays from sorted data"""
        # Reset arrays
        self.bid_prices.fill(0)
        self.bid_sizes.fill(0)
        self.ask_prices.fill(0)
        self.ask_sizes.fill(0)
        
        # Fill bid levels (already sorted descending)
        for i, (price, size) in enumerate(bids[:self.execution_levels]):
            self.bid_prices[i] = float(price)
            self.bid_sizes[i] = float(size)
            
        # Fill ask levels (already sorted ascending)
        for i, (price, size) in enumerate(asks[:self.execution_levels]):
            self.ask_prices[i] = float(price)
            self.ask_sizes[i] = float(size)
            
    def _rebuild_execution_arrays(self) -> None:
        """Rebuild execution arrays from full book state"""
        # Sort and extract top bid levels
        sorted_bids = sorted(self._full_bids.items(), key=lambda x: x[0], reverse=True)
        self.bid_prices.fill(0)
        self.bid_sizes.fill(0)
        
        for i, (price, size) in enumerate(sorted_bids[:self.execution_levels]):
            self.bid_prices[i] = price
            self.bid_sizes[i] = size
            
        # Sort and extract top ask levels
        sorted_asks = sorted(self._full_asks.items(), key=lambda x: x[0])
        self.ask_prices.fill(0)
        self.ask_sizes.fill(0)
        
        for i, (price, size) in enumerate(sorted_asks[:self.execution_levels]):
            self.ask_prices[i] = price
            self.ask_sizes[i] = size
            
    def process_trade(self, trade_data: Dict[Any, Any], receive_time_ns: int) -> Dict[str, Any]:
        """
        Validate trade against book and adjust if necessary.
        Returns dict with validation results and any adjustments made.
        """
        price = float(trade_data.get('price', 0))
        amount = float(trade_data.get('amount', 0))
        direction = trade_data.get('direction', '')
        
        # Get current best levels
        best_bid = self.bid_prices[0]
        best_bid_size = self.bid_sizes[0]
        best_ask = self.ask_prices[0]
        best_ask_size = self.ask_sizes[0]
        
        result = {
            'valid': False,
            'adjusted': False,
            'warning': None,
            'adjustment': None
        }
        
        if direction == 'buy':  # Buy trade (lifted ask)
            if best_ask == 0:
                result['warning'] = f"No ask levels in book for buy trade at {price}"
            elif abs(price - best_ask) < 0.01:  # Trade at best ask
                # Valid trade at best ask - reduce liquidity
                result['valid'] = True
                new_size = max(0, best_ask_size - amount)
                self.ask_sizes[0] = new_size
                if new_size == 0 and best_ask in self._full_asks:
                    del self._full_asks[best_ask]
                    self._rebuild_execution_arrays()
            elif price > best_ask:  # Trade above ask (stale book)
                result['warning'] = f"Buy trade at {price} above best ask {best_ask} - book stale"
                result['adjusted'] = True
                result['adjustment'] = f"Set ask to {price} (size unknown)"
                # Adjust book - trade price becomes new best ask
                self.ask_prices[0] = price
                self.ask_sizes[0] = 0  # Unknown liquidity
                self._full_asks[price] = 0
                self.stats.stale_book_warnings += 1
                self.stats.trade_adjustments += 1
            elif best_bid < price < best_ask:  # Trade inside spread
                result['warning'] = f"Buy trade at {price} inside spread [{best_bid}, {best_ask}] - book stale"
                result['adjusted'] = True
                result['adjustment'] = f"Set ask to {price} (size unknown)"
                # Adjust ask to trade price
                self.ask_prices[0] = price
                self.ask_sizes[0] = 0
                self._full_asks[price] = 0
                self.stats.stale_book_warnings += 1
                self.stats.trade_adjustments += 1
            else:
                result['warning'] = f"Buy trade at {price} below best bid {best_bid} - unusual"
                
        elif direction == 'sell':  # Sell trade (hit bid)
            if best_bid == 0:
                result['warning'] = f"No bid levels in book for sell trade at {price}"
            elif abs(price - best_bid) < 0.01:  # Trade at best bid
                # Valid trade at best bid - reduce liquidity
                result['valid'] = True
                new_size = max(0, best_bid_size - amount)
                self.bid_sizes[0] = new_size
                if new_size == 0 and best_bid in self._full_bids:
                    del self._full_bids[best_bid]
                    self._rebuild_execution_arrays()
            elif price < best_bid:  # Trade below bid (stale book)
                result['warning'] = f"Sell trade at {price} below best bid {best_bid} - book stale"
                result['adjusted'] = True
                result['adjustment'] = f"Set bid to {price} (size unknown)"
                # Adjust book - trade price becomes new best bid
                self.bid_prices[0] = price
                self.bid_sizes[0] = 0  # Unknown liquidity
                self._full_bids[price] = 0
                self.stats.stale_book_warnings += 1
                self.stats.trade_adjustments += 1
            elif best_bid < price < best_ask:  # Trade inside spread
                result['warning'] = f"Sell trade at {price} inside spread [{best_bid}, {best_ask}] - book stale"
                result['adjusted'] = True
                result['adjustment'] = f"Set bid to {price} (size unknown)"
                # Adjust bid to trade price
                self.bid_prices[0] = price
                self.bid_sizes[0] = 0
                self._full_bids[price] = 0
                self.stats.stale_book_warnings += 1
                self.stats.trade_adjustments += 1
            else:
                result['warning'] = f"Sell trade at {price} above best ask {best_ask} - unusual"
                
        # Update trade tracking
        self.last_trade_price = price
        self.last_trade_time_ns = receive_time_ns
        self.last_trade_side = direction
        self.last_trade_valid = result['valid']
        self.stats.trade_validations += 1
        
        return result
        
    def get_best_bid_ask(self) -> Tuple[float, float, float, float]:
        """Get best bid/ask with O(1) access"""
        return (self.bid_prices[0], self.bid_sizes[0],
                self.ask_prices[0], self.ask_sizes[0])
                
    def get_spread_bps(self) -> float:
        """Calculate current spread in basis points"""
        bid = self.bid_prices[0]
        ask = self.ask_prices[0]
        if bid > 0 and ask > 0:
            return (ask - bid) / bid * 10000
        return 0.0
        
    def get_mid_price(self) -> float:
        """Calculate mid price"""
        bid = self.bid_prices[0]
        ask = self.ask_prices[0]
        if bid > 0 and ask > 0:
            return (bid + ask) / 2
        return 0.0
        
    def get_effective_update_rate(self) -> float:
        """Calculate effective update rate from dual streams"""
        if self.last_incremental_time_ns and self.last_snapshot_time_ns:
            gap_ms = abs(self.last_incremental_time_ns - self.last_snapshot_time_ns) / 1_000_000
            return gap_ms
        return 0.0
        
    def _track_latency(self, latency_us: float) -> None:
        """Track update latency with rolling window"""
        self._update_latencies[self._latency_idx] = latency_us
        self._latency_idx = (self._latency_idx + 1) % 1000
        
        self.stats.last_update_latency_us = latency_us
        
        # Calculate rolling average
        if self.stats.update_count < 1000:
            self.stats.avg_update_latency_us = np.mean(self._update_latencies[:self.stats.update_count])
        else:
            self.stats.avg_update_latency_us = np.mean(self._update_latencies)
            
    def get_book_depth(self) -> Dict[str, int]:
        """Get current book depth info"""
        return {
            'full_bids': len(self._full_bids),
            'full_asks': len(self._full_asks),
            'execution_bids': np.count_nonzero(self.bid_prices),
            'execution_asks': np.count_nonzero(self.ask_prices)
        }
        
    def get_liquidity_at_distance(self, distance_bps: int = 10) -> Tuple[float, float]:
        """Calculate total liquidity within distance from best prices"""
        best_bid = self.bid_prices[0]
        best_ask = self.ask_prices[0]
        
        if best_bid == 0 or best_ask == 0:
            return 0.0, 0.0
            
        bid_threshold = best_bid * (1 - distance_bps / 10000)
        ask_threshold = best_ask * (1 + distance_bps / 10000)
        
        # Sum liquidity within threshold
        bid_liquidity = sum(size for price, size in self._full_bids.items() 
                           if price >= bid_threshold)
        ask_liquidity = sum(size for price, size in self._full_asks.items() 
                           if price <= ask_threshold)
                           
        return bid_liquidity, ask_liquidity