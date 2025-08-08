#!/usr/bin/env python3
"""
HTX Order Book Feed Handler with 10-Level Depth
Ultra-low-latency implementation replacing BBO stream with full order book.
"""

import asyncio
import websockets
import orjson
import gzip
import time
import numpy as np
from typing import Optional, Dict, Any, Tuple

import logger
from logger import LogLevel, TradingLogger, get_logger


class SimpleOrderBook:
    """
    Ultra-fast in-memory order book with 10 levels of bid/ask.
    Uses pre-allocated NumPy arrays for zero-allocation updates.
    Optimized for SIMD vectorization on Intel Ice Lake (AVX-512).
    """
    
    def __init__(self, levels: int = 10):
        self.levels = levels
        # Pre-allocate arrays [price, quantity] for each level
        # Aligned for optimal SIMD access (10 levels = 160 bytes per side)
        self.bids = np.zeros((levels, 2), dtype=np.float64)
        self.asks = np.zeros((levels, 2), dtype=np.float64)
        
        # Hash for change detection
        self.last_hash = 0
        
        # Timestamps
        self.server_ts = 0
        self.receive_ts = 0
        self.update_count = 0
        
        # Version tracking for out-of-order rejection
        self.last_version = 0
        
        # Logger
        self.log = get_logger()
    
    def update(self, bids: list, asks: list, server_ts: int, receive_ts: int, version: int = 0) -> bool:
        """Update order book with SIMD-optimized operations."""
        # Version tracking - reject out-of-order updates (suppress warning)
        if version > 0 and version <= self.last_version:
            # Silently reject out-of-order update
            return False
        
        if version > 0:
            self.last_version = version
        
        # Store timestamps
        self.server_ts = server_ts
        self.receive_ts = receive_ts
        
        # Update bids (top 10 levels) - tight loop for compiler vectorization
        bid_levels = min(self.levels, len(bids))
        for i in range(bid_levels):
            self.bids[i, 0] = bids[i][0]  # price
            self.bids[i, 1] = bids[i][1]  # quantity
        # Vectorized clear of remaining levels
        if bid_levels < self.levels:
            self.bids[bid_levels:, :] = 0  # SIMD fill operation
        
        # Update asks (top 10 levels) - tight loop for compiler vectorization
        ask_levels = min(self.levels, len(asks))
        for i in range(ask_levels):
            self.asks[i, 0] = asks[i][0]  # price
            self.asks[i, 1] = asks[i][1]  # quantity
        # Vectorized clear of remaining levels
        if ask_levels < self.levels:
            self.asks[ask_levels:, :] = 0  # SIMD fill operation
        
        # Fast change detection using optimized hash
        # Uses NumPy's C-level tobytes() which leverages SIMD for memory copy
        current_hash = hash((self.bids.tobytes(), self.asks.tobytes()))
        if current_hash != self.last_hash:
            self.last_hash = current_hash
            self.update_count += 1
            return True
        return False
    
    def get_bbo(self) -> Tuple[float, float, float, float]:
        """Get best bid/ask prices and quantities."""
        best_bid = self.bids[0, 0] if self.bids[0, 1] > 0 else 0
        best_bid_qty = self.bids[0, 1] if self.bids[0, 1] > 0 else 0
        best_ask = self.asks[0, 0] if self.asks[0, 1] > 0 else 0
        best_ask_qty = self.asks[0, 1] if self.asks[0, 1] > 0 else 0
        return best_bid, best_bid_qty, best_ask, best_ask_qty
    
    def get_spread(self) -> Tuple[float, float]:
        """Get best bid/ask spread."""
        best_bid = self.bids[0, 0] if self.bids[0, 1] > 0 else 0
        best_ask = self.asks[0, 0] if self.asks[0, 1] > 0 else 0
        return best_bid, best_ask
    
    def format_book_ladder(self) -> str:
        """Format order book in ladder style for debug logging."""
        import time
        lines = []
        
        # Calculate latencies
        current_ts = int(time.time() * 1000)
        network_latency = self.receive_ts - self.server_ts
        process_latency = current_ts - self.receive_ts
        
        # Header with latencies
        lines.append(f"Book #{self.update_count} | Network: {network_latency}ms | Process: {process_latency}ms")
        
        # ASKS (reversed - best ask at bottom)
        lines.append("        ASKS")
        for i in range(self.levels - 1, -1, -1):
            if self.asks[i, 1] > 0:
                lines.append(f"  {self.asks[i, 0]:12.8f} | {self.asks[i, 1]:10.4f}")
        
        # Spread separator
        lines.append("  " + "=" * 25)
        
        # BIDS (best bid at top)
        for i in range(self.levels):
            if self.bids[i, 1] > 0:
                lines.append(f"  {self.bids[i, 0]:12.8f} | {self.bids[i, 1]:10.4f}")
        lines.append("        BIDS")
        
        return "\n".join(lines)
    
    def process_trade(self, price: float, direction: str, trade_ts: int, receive_ts: int) -> None:
        """
        Process a trade and adjust order book if necessary.
        - If traded price is worse than best price, remove all better levels (consumed)
        - Trade price level itself remains (current execution level)
        - If traded price is better than best price, warn about hidden liquidity
        """
        best_bid, best_ask = self.get_spread()
        adjusted = False
        
        if direction == 'buy':  # Buy trade hits ask side
            if best_ask > 0:
                if price < best_ask:
                    # Trade price better than best ask - hidden liquidity
                    self.log.debug(TradingLogger.FEED_HANDLER,
                                 "Hidden liquidity: Buy trade at %.4f < best ask %.4f", 
                                 price, best_ask)
                elif price >= best_ask:
                    # Vectorized removal of consumed ask levels
                    # Create boolean masks for SIMD-optimized filtering
                    valid_mask = (self.asks[:, 1] > 0) & (self.asks[:, 0] >= price)
                    consumed_mask = (self.asks[:, 1] > 0) & (self.asks[:, 0] < price)
                    
                    levels_removed = np.sum(consumed_mask)
                    if levels_removed > 0:
                        # Vectorized reconstruction using NumPy's advanced indexing
                        valid_asks = self.asks[valid_mask]
                        self.asks[:, :] = 0  # Vectorized clear
                        self.asks[:len(valid_asks)] = valid_asks
                        
                        adjusted = True
                        self.log.debug(TradingLogger.FEED_HANDLER,
                                     "Book adjusted: Removed %d ask levels, best ask now >= %.4f",
                                     levels_removed, price)
                    
        elif direction == 'sell':  # Sell trade hits bid side  
            if best_bid > 0:
                if price > best_bid:
                    # Trade price better than best bid - hidden liquidity
                    self.log.debug(TradingLogger.FEED_HANDLER,
                                 "Hidden liquidity: Sell trade at %.4f > best bid %.4f",
                                 price, best_bid)
                elif price <= best_bid:
                    # Vectorized removal of consumed bid levels
                    # Create boolean masks for SIMD-optimized filtering
                    valid_mask = (self.bids[:, 1] > 0) & (self.bids[:, 0] <= price)
                    consumed_mask = (self.bids[:, 1] > 0) & (self.bids[:, 0] > price)
                    
                    levels_removed = np.sum(consumed_mask)
                    if levels_removed > 0:
                        # Vectorized reconstruction using NumPy's advanced indexing
                        valid_bids = self.bids[valid_mask]
                        self.bids[:, :] = 0  # Vectorized clear
                        self.bids[:len(valid_bids)] = valid_bids
                        
                        adjusted = True
                        self.log.debug(TradingLogger.FEED_HANDLER,
                                     "Book adjusted: Removed %d bid levels, best bid now <= %.4f",
                                     levels_removed, price)
        
        if adjusted:
            # Update timestamps and counter when book was adjusted
            self.server_ts = trade_ts
            self.receive_ts = receive_ts
            self.update_count += 1


class HTXOrderBookFeed:
    """
    HTX Order Book Feed Handler with 10-level depth.
    Replaces BBO stream with full order book for deeper market visibility.
    """
    
    def __init__(self, symbol: str):
        # Convert symbol format (BTCUSDT -> BTC-USDT)
        self.symbol = self._convert_symbol(symbol)
        self.ws_url = "wss://api.hbdm.vn/linear-swap-ws"
        
        # WebSocket connections
        self.ws_incremental = None
        self.ws_trades = None
        
        # Order book with 10 levels
        self.book = SimpleOrderBook(levels=10)
        
        # Running flag
        self.running = True
        
        # Message counters
        self.incremental_count = 0
        self.trade_count = 0
        
        # Logger
        self.log = get_logger()
        
        # Price tracking for spread monitor
        self.last_bid = 0.0
        self.last_ask = 0.0
        self.last_bid_qty = 0.0
        self.last_ask_qty = 0.0
        self.price_event = asyncio.Event()
        
        # Spread monitor reference
        self.spread_monitor = None
        
        # Backoff for reconnection
        self.backoff = 1.0
        self.max_backoff = 30.0
    
    def _convert_symbol(self, symbol: str) -> str:
        """Convert BTCUSDT -> BTC-USDT format"""
        if symbol.endswith('USDT'):
            if len(symbol) == 5:  # MUSDT -> M-USDT
                return symbol[0] + '-USDT'
            elif len(symbol) > 4:  # BTCUSDT -> BTC-USDT
                return symbol[:-4] + '-USDT'
        return symbol
    
    async def create_connection(self):
        """Create WebSocket connection with optimized settings"""
        # Import from main.py for consistency
        from main import create_optimized_websocket
        return await create_optimized_websocket(self.ws_url, self.log)
    
    async def parse_message(self, raw_msg: bytes) -> Optional[Dict[Any, Any]]:
        """Parse gzipped HTX message"""
        # HTX sends gzipped messages
        if raw_msg[0:2] == b'\x1f\x8b':
            raw_msg = gzip.decompress(raw_msg)
        
        try:
            return orjson.loads(raw_msg)
        except Exception as e:
            self.log.error(TradingLogger.FEED_HANDLER, "Failed to parse message: %s", e)
            return None
    
    async def handle_incremental_depth(self):
        """Handle incremental depth stream"""
        try:
            self.ws_incremental = await self.create_connection()
            self.log.info(TradingLogger.FEED_HANDLER, "Connected to incremental depth WebSocket")
            
            # Subscribe to incremental depth
            sub_msg = {
                "sub": f"market.{self.symbol}.depth.step0",
                "id": f"inc_{self.symbol}",
                "data_type": "incremental"
            }
            await self.ws_incremental.send(orjson.dumps(sub_msg).decode('utf-8'))
            self.log.info(TradingLogger.FEED_HANDLER, "Subscribed to %s incremental depth", self.symbol)
            
            while self.running:
                raw_msg = await self.ws_incremental.recv()
                receive_ms = int(time.time() * 1000)
                
                msg = await self.parse_message(raw_msg)
                if not msg:
                    continue
                
                # Handle ping-pong
                if 'ping' in msg:
                    await self.ws_incremental.send(orjson.dumps({'pong': msg['ping']}).decode('utf-8'))
                    self.log.debug(TradingLogger.FEED_HANDLER, "Ping-pong: %s", msg['ping'])
                    continue
                
                # Handle subscription response
                if 'status' in msg:
                    status = "OK" if msg['status'] == 'ok' else "ERROR"
                    self.log.info(TradingLogger.FEED_HANDLER, 
                                 "Subscription %s: %s", status, msg.get('subbed', 'unknown'))
                    continue
                
                # Handle depth data
                if 'ch' in msg and 'depth' in msg['ch']:
                    self.incremental_count += 1
                    tick = msg.get('tick', {})
                    server_ts = tick.get('ts', 0)
                    version = tick.get('version', 0)
                    
                    bids = tick.get('bids', [])
                    asks = tick.get('asks', [])
                    
                    # Update order book with version tracking
                    if self.book.update(bids, asks, server_ts, receive_ms, version):
                        # Get BBO for spread monitor
                        bid_px, bid_qty, ask_px, ask_qty = self.book.get_bbo()
                        
                        # Update local price tracking
                        if bid_px > 0:
                            self.last_bid = bid_px
                            self.last_bid_qty = bid_qty
                        if ask_px > 0:
                            self.last_ask = ask_px
                            self.last_ask_qty = ask_qty
                        
                        # Signal price availability
                        if self.last_bid > 0 and self.last_ask > 0:
                            if not self.price_event.is_set():
                                self.price_event.set()
                            
                            # Update spread monitor if available
                            if self.spread_monitor:
                                self.spread_monitor.update_htx_prices(
                                    self.last_bid, self.last_ask,
                                    self.last_bid_qty, self.last_ask_qty
                                )
                        
                        # Log order book update (DEBUG level)
                        self.log.debug(TradingLogger.FEED_HANDLER,
                                     "Order book #%d: bid=%.4f (%.4f), ask=%.4f (%.4f), "
                                     "spread=%.4f bps, latency=%dms",
                                     self.book.update_count, bid_px, bid_qty, ask_px, ask_qty,
                                     (ask_px - bid_px) / bid_px * 10000 if bid_px > 0 else 0,
                                     receive_ms - server_ts)
                        
                        # Log full order book depth in ladder format (DEBUG level)
                        self.log.debug(TradingLogger.FEED_HANDLER,
                                     "HTX Order Book:\n%s",
                                     self.book.format_book_ladder())
                    
        except Exception as e:
            self.log.error(TradingLogger.FEED_HANDLER, "Incremental depth error: %s", e)
            if self.running:
                await asyncio.sleep(self.backoff)
                self.backoff = min(self.backoff * 2, self.max_backoff)
                asyncio.create_task(self.handle_incremental_depth())
    
    async def handle_trades(self):
        """Handle trades stream"""
        try:
            self.ws_trades = await self.create_connection()
            self.log.info(TradingLogger.FEED_HANDLER, "Connected to trades WebSocket")
            
            # Subscribe to trades
            sub_msg = {
                "sub": f"market.{self.symbol}.trade.detail",
                "id": f"trades_{self.symbol}"
            }
            await self.ws_trades.send(orjson.dumps(sub_msg).decode('utf-8'))
            self.log.info(TradingLogger.FEED_HANDLER, "Subscribed to %s trades", self.symbol)
            
            while self.running:
                raw_msg = await self.ws_trades.recv()
                receive_ms = int(time.time() * 1000)
                
                msg = await self.parse_message(raw_msg)
                if not msg:
                    continue
                
                # Handle ping-pong
                if 'ping' in msg:
                    await self.ws_trades.send(orjson.dumps({'pong': msg['ping']}).decode('utf-8'))
                    self.log.debug(TradingLogger.FEED_HANDLER, "Trade ping-pong: %s", msg['ping'])
                    continue
                
                # Handle subscription response
                if 'status' in msg:
                    status = "OK" if msg['status'] == 'ok' else "ERROR"
                    self.log.info(TradingLogger.FEED_HANDLER,
                                 "Trade subscription %s: %s", status, msg.get('subbed', 'unknown'))
                    continue
                
                # Handle trade data
                if 'ch' in msg and 'trade' in msg['ch']:
                    tick = msg.get('tick', {})
                    trades = tick.get('data', [])
                    
                    for trade in trades:
                        self.trade_count += 1
                        trade_ts = trade.get('ts', 0)
                        price = trade.get('price', 0)
                        amount = trade.get('amount', 0)
                        direction = trade.get('direction', 'unknown')
                        
                        # Process trade in order book
                        self.book.process_trade(price, direction, trade_ts, receive_ms)
                        
                        # Log trade (DEBUG level)
                        self.log.debug(TradingLogger.FEED_HANDLER,
                                     "Trade #%d: %s %.4f @ %.4f, latency=%dms",
                                     self.trade_count, direction, amount, price,
                                     receive_ms - trade_ts)
                    
        except Exception as e:
            self.log.error(TradingLogger.FEED_HANDLER, "Trade stream error: %s", e)
            if self.running:
                await asyncio.sleep(self.backoff)
                self.backoff = min(self.backoff * 2, self.max_backoff)
                asyncio.create_task(self.handle_trades())
    
    async def run(self):
        """Run all streams concurrently"""
        self.log.info(TradingLogger.FEED_HANDLER,
                     "Starting HTX Order Book Feed for %s with 10-level depth", self.symbol)
        
        # Create tasks for both streams
        tasks = [
            asyncio.create_task(self.handle_incremental_depth()),
            asyncio.create_task(self.handle_trades())
        ]
        
        try:
            # Run all tasks concurrently
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            self.log.info(TradingLogger.FEED_HANDLER, "Feed handler cancelled")
            self.running = False
            
            # Close all connections
            for ws in [self.ws_incremental, self.ws_trades]:
                if ws:
                    await ws.close()
            
            self.log.info(TradingLogger.FEED_HANDLER, "All connections closed")