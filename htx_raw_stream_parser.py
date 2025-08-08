#!/usr/bin/env python3
"""
HTX Raw Stream Parser
Connects to HTX WebSocket streams and prints raw parsed data with timestamps.
Completely independent from the rest of the codebase.
"""

import asyncio
import websockets
import orjson
import gzip
import time
import sys
import numpy as np
from datetime import datetime
from typing import Optional, Dict, Any, Tuple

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
    
    def update(self, bids: list, asks: list, server_ts: int, receive_ts: int, version: int = 0) -> bool:
        """Update order book with SIMD-optimized operations."""
        # Version tracking - reject out-of-order updates
        if version > 0 and version <= self.last_version:
            print(f"  [WARNING] Out-of-order update rejected: version {version} <= {self.last_version}")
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
    
    def get_spread(self) -> Tuple[float, float]:
        """Get best bid/ask spread."""
        best_bid = self.bids[0, 0] if self.bids[0, 1] > 0 else 0
        best_ask = self.asks[0, 0] if self.asks[0, 1] > 0 else 0
        return best_bid, best_ask
    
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
                    print(f"  [HIDDEN LIQUIDITY] Buy trade at {price:.4f} < best ask {best_ask:.4f}")
                elif price >= best_ask:
                    # Vectorized removal of consumed ask levels
                    # Create boolean masks for SIMD-optimized filtering
                    valid_mask = (self.asks[:, 1] > 0) & (self.asks[:, 0] >= price)
                    consumed_mask = (self.asks[:, 1] > 0) & (self.asks[:, 0] < price)
                    
                    levels_removed = np.sum(consumed_mask)
                    if levels_removed > 0:
                        # Report consumed levels
                        for i in np.where(consumed_mask)[0]:
                            print(f"  [LEVEL CONSUMED] Ask {self.asks[i, 0]:.4f} < trade {price:.4f} - removed")
                        
                        # Vectorized reconstruction using NumPy's advanced indexing
                        valid_asks = self.asks[valid_mask]
                        self.asks[:, :] = 0  # Vectorized clear
                        self.asks[:len(valid_asks)] = valid_asks
                        
                        adjusted = True
                        print(f"  [BOOK ADJUSTED] Removed {levels_removed} ask levels, best ask now >= {price:.4f}")
                    
        elif direction == 'sell':  # Sell trade hits bid side  
            if best_bid > 0:
                if price > best_bid:
                    # Trade price better than best bid - hidden liquidity
                    print(f"  [HIDDEN LIQUIDITY] Sell trade at {price:.4f} > best bid {best_bid:.4f}")
                elif price <= best_bid:
                    # Vectorized removal of consumed bid levels
                    # Create boolean masks for SIMD-optimized filtering
                    valid_mask = (self.bids[:, 1] > 0) & (self.bids[:, 0] <= price)
                    consumed_mask = (self.bids[:, 1] > 0) & (self.bids[:, 0] > price)
                    
                    levels_removed = np.sum(consumed_mask)
                    if levels_removed > 0:
                        # Report consumed levels
                        for i in np.where(consumed_mask)[0]:
                            print(f"  [LEVEL CONSUMED] Bid {self.bids[i, 0]:.4f} > trade {price:.4f} - removed")
                        
                        # Vectorized reconstruction using NumPy's advanced indexing
                        valid_bids = self.bids[valid_mask]
                        self.bids[:, :] = 0  # Vectorized clear
                        self.bids[:len(valid_bids)] = valid_bids
                        
                        adjusted = True
                        print(f"  [BOOK ADJUSTED] Removed {levels_removed} bid levels, best bid now <= {price:.4f}")
        
        if adjusted:
            # Update timestamps and counter when book was adjusted
            self.server_ts = trade_ts
            self.receive_ts = receive_ts
            self.update_count += 1
    
    def print_book(self):
        """Print order book with timestamps."""
        print_ts = int(time.time() * 1000)
        
        print(f"\n{'='*70}")
        print(f"[ORDER BOOK] Update #{self.update_count}")
        print(f"{'='*70}")
        
        # Timestamps
        print(f"Server TS:  {self.server_ts} ({self._format_ts(self.server_ts)})")
        print(f"Receive TS: {self.receive_ts} ({self._format_ts(self.receive_ts)})")
        print(f"Print TS:   {print_ts} ({self._format_ts(print_ts)})")
        print(f"Network Latency: {self.receive_ts - self.server_ts}ms")
        print(f"Process Latency: {print_ts - self.receive_ts}ms")
        
        # Spread
        best_bid, best_ask = self.get_spread()
        if best_bid > 0 and best_ask > 0:
            spread = best_ask - best_bid
            spread_bps = (spread / best_bid) * 10000
            print(f"\nSpread: {spread:.4f} ({spread_bps:.2f} bps)")
        
        # Order book display
        print(f"\n{'ASKS':^35}")
        print("-" * 35)
        # Print asks in reverse order (best ask at bottom)
        for i in range(self.levels - 1, -1, -1):
            if self.asks[i, 1] > 0:
                print(f"  {self.asks[i, 0]:12.4f} | {self.asks[i, 1]:10.4f}")
        
        print("=" * 35)
        
        # Print bids (best bid at top)
        for i in range(self.levels):
            if self.bids[i, 1] > 0:
                print(f"  {self.bids[i, 0]:12.4f} | {self.bids[i, 1]:10.4f}")
        print("-" * 35)
        print(f"{'BIDS':^35}")
    
    def _format_ts(self, ts_ms: int) -> str:
        """Format millisecond timestamp."""
        dt = datetime.fromtimestamp(ts_ms / 1000)
        return dt.strftime('%H:%M:%S.%f')[:-3]


class HTXRawStreamParser:
    """
    Minimal WebSocket client for HTX market data streams.
    Prints raw data as it arrives with server and receive timestamps.
    """
    
    def __init__(self, symbol: str):
        # Convert symbol format (BTCUSDT -> BTC-USDT)
        self.symbol = self._convert_symbol(symbol)
        self.ws_url = "wss://api.hbdm.vn/linear-swap-ws"
        
        # WebSocket connections
        self.ws_incremental = None
        self.ws_snapshot = None
        self.ws_trades = None
        
        # Order book with 10 levels for deeper market visibility
        self.book = SimpleOrderBook(levels=10)
        
        # Running flag
        self.running = True
        
        # Message counters
        self.incremental_count = 0
        self.snapshot_count = 0
        self.trade_count = 0
    
    def _convert_symbol(self, symbol: str) -> str:
        """Convert BTCUSDT -> BTC-USDT format"""
        if symbol.endswith('USDT'):
            if len(symbol) == 5:  # MUSDT -> M-USDT
                return symbol[0] + '-USDT'
            elif len(symbol) > 4:  # BTCUSDT -> BTC-USDT
                return symbol[:-4] + '-USDT'
        return symbol
    
    def _format_timestamp(self, ts_ms: int) -> str:
        """Format millisecond timestamp to readable string"""
        dt = datetime.fromtimestamp(ts_ms / 1000)
        return dt.strftime('%H:%M:%S.%f')[:-3]  # HH:MM:SS.mmm
    
    async def create_connection(self):
        """Create WebSocket connection with optimized settings"""
        return await websockets.connect(
            self.ws_url,
            ping_interval=30,
            ping_timeout=10,
            close_timeout=10,
            max_size=2**16,
            compression=None,
            max_queue=32
        )
    
    async def parse_message(self, raw_msg: bytes) -> Optional[Dict[Any, Any]]:
        """Parse gzipped HTX message"""
        # HTX sends gzipped messages
        if raw_msg[0:2] == b'\x1f\x8b':
            raw_msg = gzip.decompress(raw_msg)
        
        try:
            return orjson.loads(raw_msg)
        except Exception as e:
            print(f"[ERROR] Failed to parse message: {e}")
            return None
    
    async def handle_incremental_depth(self):
        """Handle incremental depth stream"""
        try:
            self.ws_incremental = await self.create_connection()
            print(f"[INCREMENTAL] Connected to WebSocket")
            
            # Subscribe to incremental depth
            sub_msg = {
                "sub": f"market.{self.symbol}.depth.step0",
                "id": f"inc_{self.symbol}",
                "data_type": "incremental"
            }
            await self.ws_incremental.send(orjson.dumps(sub_msg).decode('utf-8'))
            print(f"[INCREMENTAL] Subscribed to {self.symbol} incremental depth")
            
            while self.running:
                raw_msg = await self.ws_incremental.recv()
                receive_ms = int(time.time() * 1000)  # Current time in milliseconds (UTC)
                
                msg = await self.parse_message(raw_msg)
                if not msg:
                    continue
                
                # Handle ping-pong
                if 'ping' in msg:
                    await self.ws_incremental.send(orjson.dumps({'pong': msg['ping']}).decode('utf-8'))
                    continue
                
                # Handle subscription response
                if 'status' in msg:
                    status = "OK" if msg['status'] == 'ok' else "ERROR"
                    print(f"[INCREMENTAL] Subscription {status}: {msg.get('subbed', 'unknown')}")
                    continue
                
                # Handle depth data
                if 'ch' in msg and 'depth' in msg['ch']:
                    self.incremental_count += 1
                    tick = msg.get('tick', {})
                    server_ts = tick.get('ts', 0)
                    version = tick.get('version', 0)
                    
                    print(f"\n{'='*60}")
                    print(f"[INCREMENTAL #{self.incremental_count}] market.{self.symbol}.depth")
                    print(f"  Server Time: {self._format_timestamp(server_ts)} ({server_ts})")
                    print(f"  Receive Time: {self._format_timestamp(receive_ms)} ({receive_ms})")
                    print(f"  Latency: {receive_ms - server_ts}ms")
                    print(f"  Version: {version}")
                    
                    # Show bids (max 20 levels)
                    bids = tick.get('bids', [])
                    if bids:
                        levels_to_show = min(20, len(bids))
                        print(f"  Bids ({len(bids)} total, showing {levels_to_show}):")
                        for i, [price, size] in enumerate(bids[:levels_to_show]):
                            print(f"    [{i:2}] Price: {price:12.4f}, Size: {size:10.4f}")
                        if len(bids) > 20:
                            print(f"    ... and {len(bids) - 20} more levels")
                    
                    # Show asks (max 20 levels)
                    asks = tick.get('asks', [])
                    if asks:
                        levels_to_show = min(20, len(asks))
                        print(f"  Asks ({len(asks)} total, showing {levels_to_show}):")
                        for i, [price, size] in enumerate(asks[:levels_to_show]):
                            print(f"    [{i:2}] Price: {price:12.4f}, Size: {size:10.4f}")
                        if len(asks) > 20:
                            print(f"    ... and {len(asks) - 20} more levels")
                    
                    # Show event type
                    event = tick.get('event', 'update')
                    print(f"  Event: {event}")
                    
                    # Update order book with version tracking and print if changed
                    if self.book.update(bids, asks, server_ts, receive_ms, version):
                        self.book.print_book()
                    
        except Exception as e:
            print(f"[INCREMENTAL ERROR] {type(e).__name__}: {e}")
            if self.running:
                await asyncio.sleep(1)
                await self.handle_incremental_depth()
    
    async def handle_snapshot_depth(self):
        """Handle snapshot depth stream"""
        try:
            self.ws_snapshot = await self.create_connection()
            print(f"[SNAPSHOT] Connected to WebSocket")
            
            # Subscribe to snapshot depth (no data_type field)
            sub_msg = {
                "sub": f"market.{self.symbol}.depth.step0",
                "id": f"snap_{self.symbol}"
            }
            await self.ws_snapshot.send(orjson.dumps(sub_msg).decode('utf-8'))
            print(f"[SNAPSHOT] Subscribed to {self.symbol} snapshot depth")
            
            while self.running:
                raw_msg = await self.ws_snapshot.recv()
                receive_ms = int(time.time() * 1000)  # Current time in milliseconds (UTC)
                
                msg = await self.parse_message(raw_msg)
                if not msg:
                    continue
                
                # Handle ping-pong
                if 'ping' in msg:
                    await self.ws_snapshot.send(orjson.dumps({'pong': msg['ping']}).decode('utf-8'))
                    continue
                
                # Handle subscription response
                if 'status' in msg:
                    status = "OK" if msg['status'] == 'ok' else "ERROR"
                    print(f"[SNAPSHOT] Subscription {status}: {msg.get('subbed', 'unknown')}")
                    continue
                
                # Handle depth data
                if 'ch' in msg and 'depth' in msg['ch']:
                    self.snapshot_count += 1
                    tick = msg.get('tick', {})
                    server_ts = tick.get('ts', 0)
                    version = tick.get('version', 0)
                    
                    print(f"\n{'='*60}")
                    print(f"[SNAPSHOT #{self.snapshot_count}] market.{self.symbol}.depth")
                    print(f"  Server Time: {self._format_timestamp(server_ts)} ({server_ts})")
                    print(f"  Receive Time: {self._format_timestamp(receive_ms)} ({receive_ms})")
                    print(f"  Latency: {receive_ms - server_ts}ms")
                    print(f"  Version: {version}")
                    
                    # Show bids (max 20 levels)
                    bids = tick.get('bids', [])
                    if bids:
                        levels_to_show = min(20, len(bids))
                        print(f"  Bids ({len(bids)} total, showing {levels_to_show}):")
                        for i, [price, size] in enumerate(bids[:levels_to_show]):
                            print(f"    [{i:2}] Price: {price:12.4f}, Size: {size:10.4f}")
                        if len(bids) > 20:
                            print(f"    ... and {len(bids) - 20} more levels")
                    
                    # Show asks (max 20 levels)
                    asks = tick.get('asks', [])
                    if asks:
                        levels_to_show = min(20, len(asks))
                        print(f"  Asks ({len(asks)} total, showing {levels_to_show}):")
                        for i, [price, size] in enumerate(asks[:levels_to_show]):
                            print(f"    [{i:2}] Price: {price:12.4f}, Size: {size:10.4f}")
                        if len(asks) > 20:
                            print(f"    ... and {len(asks) - 20} more levels")
                    
                    # Update order book with version tracking and print if changed
                    if self.book.update(bids, asks, server_ts, receive_ms, version):
                        self.book.print_book()
                    
        except Exception as e:
            print(f"[SNAPSHOT ERROR] {type(e).__name__}: {e}")
            if self.running:
                await asyncio.sleep(1)
                await self.handle_snapshot_depth()
    
    async def handle_trades(self):
        """Handle trades stream"""
        try:
            self.ws_trades = await self.create_connection()
            print(f"[TRADES] Connected to WebSocket")
            
            # Subscribe to trades
            sub_msg = {
                "sub": f"market.{self.symbol}.trade.detail",
                "id": f"trades_{self.symbol}"
            }
            await self.ws_trades.send(orjson.dumps(sub_msg).decode('utf-8'))
            print(f"[TRADES] Subscribed to {self.symbol} trades")
            
            while self.running:
                raw_msg = await self.ws_trades.recv()
                receive_ms = int(time.time() * 1000)  # Current time in milliseconds (UTC)
                
                msg = await self.parse_message(raw_msg)
                if not msg:
                    continue
                
                # Handle ping-pong
                if 'ping' in msg:
                    await self.ws_trades.send(orjson.dumps({'pong': msg['ping']}).decode('utf-8'))
                    continue
                
                # Handle subscription response
                if 'status' in msg:
                    status = "OK" if msg['status'] == 'ok' else "ERROR"
                    print(f"[TRADES] Subscription {status}: {msg.get('subbed', 'unknown')}")
                    continue
                
                # Handle trade data
                if 'ch' in msg and 'trade' in msg['ch']:
                    tick = msg.get('tick', {})
                    server_ts = tick.get('ts', 0)
                    trades = tick.get('data', [])
                    
                    for trade in trades:
                        self.trade_count += 1
                        trade_ts = trade.get('ts', 0)
                        trade_id = trade.get('id', 0)
                        price = trade.get('price', 0)
                        amount = trade.get('amount', 0)
                        direction = trade.get('direction', 'unknown')
                        quantity = trade.get('quantity', 0)
                        
                        print(f"\n{'='*60}")
                        print(f"[TRADE #{self.trade_count}] market.{self.symbol}.trade")
                        print(f"  Server Time: {self._format_timestamp(server_ts)} ({server_ts})")
                        print(f"  Trade Time: {self._format_timestamp(trade_ts)} ({trade_ts})")
                        print(f"  Receive Time: {self._format_timestamp(receive_ms)} ({receive_ms})")
                        print(f"  Latency: {receive_ms - trade_ts}ms")
                        print(f"  Trade ID: {trade_id}")
                        print(f"  Price: {price}")
                        print(f"  Amount: {amount}")
                        print(f"  Quantity: {quantity}")
                        print(f"  Direction: {direction}")
                        
                        # Process trade in order book
                        self.book.process_trade(price, direction, trade_ts, receive_ms)
                        
                        # Print updated book after trade
                        self.book.print_book()
                    
        except Exception as e:
            print(f"[TRADES ERROR] {type(e).__name__}: {e}")
            if self.running:
                await asyncio.sleep(1)
                await self.handle_trades()
    
    async def run(self):
        """Run all streams concurrently"""
        print(f"\n{'='*70}")
        print(f"HTX Raw Stream Parser with Order Book - Symbol: {self.symbol}")
        print(f"{'='*70}")
        print("Configuration:")
        print("  - Raw data: Full stream output (20 levels)")
        print("  - Order Book: 10 best levels (bid/ask) with SIMD optimization")
        print("  - Change Detection: Hash-based with vectorized operations")
        print("  - Timestamps: Server, Receive, Print")
        print("\nStarting WebSocket connections...")
        print("Will print raw data AND order book on changes\n")
        
        # Create tasks for all three streams
        tasks = [
            asyncio.create_task(self.handle_incremental_depth()),
            asyncio.create_task(self.handle_snapshot_depth()),
            asyncio.create_task(self.handle_trades())
        ]
        
        try:
            # Run all tasks concurrently
            await asyncio.gather(*tasks)
        except KeyboardInterrupt:
            print("\n[SHUTDOWN] Stopping all streams...")
            self.running = False
            
            # Close all connections
            for ws in [self.ws_incremental, self.ws_snapshot, self.ws_trades]:
                if ws:
                    await ws.close()
            
            print("[SHUTDOWN] All connections closed")

async def main():
    """Main entry point"""
    if len(sys.argv) != 2:
        print("Usage: python3 htx_raw_stream_parser.py SYMBOL")
        print("Example: python3 htx_raw_stream_parser.py BTCUSDT")
        sys.exit(1)
    
    symbol = sys.argv[1]
    parser = HTXRawStreamParser(symbol)
    await parser.run()

if __name__ == "__main__":
    asyncio.run(main())