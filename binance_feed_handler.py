#!/usr/bin/env python3
import asyncio
import time
from typing import Optional
import orjson
import websockets

import logger
from logger import TradingLogger, get_logger

class BinanceFeedHandler:
    """Binance BBO stream handler following HTX design patterns"""
    
    def __init__(self, symbol: str):
        # Convert symbol to Binance format (lowercase, no dash)
        # BTCUSDT -> btcusdt, BTC-USDT -> btcusdt
        self.binance_symbol = symbol.replace('-', '').lower()
        
        # Keep original format for output consistency with HTX
        if '-' in symbol:
            self.output_symbol = symbol
        elif symbol.endswith('USDT'):
            if len(symbol) == 5:  # Single letter symbols like MUSDT -> M-USDT
                self.output_symbol = symbol[0] + '-USDT'
            elif len(symbol) > 4:  # Multi-letter symbols like BTCUSDT -> BTC-USDT
                self.output_symbol = symbol[:-4] + '-USDT'
            else:
                self.output_symbol = symbol
        else:
            self.output_symbol = symbol
            
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        # Binance uses URL-based subscription for individual streams
        self.url = f"wss://fstream.binance.com/ws/{self.binance_symbol}@bookTicker"
        self.running = True
        self.backoff = 1.0
        self.max_backoff = 30.0
        self.log = get_logger()
        self.last_pong_time = 0
        # Price tracking
        self.last_bid = 0.0
        self.last_ask = 0.0
        self.price_event = asyncio.Event()
        # Spread monitor reference
        self.spread_monitor = None
        
    async def connect(self):
        """Establish WebSocket connection with exponential backoff"""
        while self.running:
            try:
                self.log.info(TradingLogger.FEED_HANDLER, "Binance: Connecting to %s", self.url)
                # Reuse optimized connection settings from main.py
                self.ws = await create_optimized_websocket(self.url, self.log)
                self.backoff = 1.0  # Reset on successful connect
                self.log.info(TradingLogger.FEED_HANDLER, "Binance WebSocket connected with TCP optimizations")
                return
            except Exception as e:
                self.log.error(TradingLogger.FEED_HANDLER, "Binance connection failed: %s. Retrying in %ss", e, self.backoff)
                await asyncio.sleep(self.backoff)
                self.backoff = min(self.backoff * 2, self.max_backoff)
                
    async def subscribe(self):
        """No subscription needed for Binance - URL-based subscription"""
        # Binance subscribes via the WebSocket URL path
        self.log.info(TradingLogger.FEED_HANDLER, "Binance: Subscribed to %s@bookTicker via URL", self.binance_symbol)
        
    async def handle_heartbeat(self):
        """Binance expects pong response to ping frames"""
        while self.running and self.ws:
            try:
                # Binance sends ping frames every 3 minutes
                # We'll send unsolicited pong every 2 minutes as safety
                await asyncio.sleep(120)  # 2 minutes
                
                if self.ws and not self.ws.closed:
                    # Send pong frame to keep connection alive
                    await self.ws.pong()
                    self.last_pong_time = time.time()
                    self.log.debug(TradingLogger.FEED_HANDLER, "Sent unsolicited pong to maintain connection")
                    
            except asyncio.CancelledError:
                break
                
    async def process_message(self, raw_msg: str):
        """Parse and normalize Binance BBO data"""
        try:
            # Binance sends plain JSON (no gzip)
            msg = orjson.loads(raw_msg)
            
            # Check for error messages first
            if 'code' in msg and 'msg' in msg:
                # Binance error format: {"code": -1121, "msg": "Invalid symbol."}
                self.log.error(TradingLogger.FEED_HANDLER, 
                              "Binance error: code=%s, msg=%s", msg['code'], msg['msg'])
                if msg['code'] == -1121:  # Invalid symbol
                    self.log.error(TradingLogger.FEED_HANDLER, 
                                  "Symbol %s does not exist on Binance", self.binance_symbol)
                    self.running = False  # Stop trying to reconnect
                return
            
            # Check event type
            event_type = msg.get('e')
            
            if event_type == 'bookTicker':
                # Binance bookTicker stream format
                # {
                #   "e":"bookTicker",      // event type
                #   "u":400900217,         // order book updateId
                #   "E": 1568014460893,    // event time
                #   "T": 1568014460891,    // transaction time
                #   "s":"BNBUSDT",         // symbol
                #   "b":"25.35190000",     // best bid price
                #   "B":"31.21000000",     // best bid qty
                #   "a":"25.36520000",     // best ask price
                #   "A":"40.66000000"      // best ask qty
                # }
                
                # Update price tracking
                bid_price = float(msg.get('b', 0))
                ask_price = float(msg.get('a', 0))
                
                if bid_price > 0:
                    self.last_bid = bid_price
                if ask_price > 0:
                    self.last_ask = ask_price
                if self.last_bid > 0 and self.last_ask > 0:
                    # Signal that we have a price
                    if not self.price_event.is_set():
                        self.price_event.set()
                    # Update spread monitor if available with prices and quantities
                    if self.spread_monitor:
                        bid_qty = float(msg.get('B', 0))  # Best bid quantity
                        ask_qty = float(msg.get('A', 0))  # Best ask quantity
                        self.spread_monitor.update_binance_prices(
                            self.last_bid, self.last_ask,
                            bid_qty, ask_qty
                        )
                
                # Single timestamp call
                received = int(time.time() * 1000)
                ts = msg.get('T', 0)  # Transaction time from Binance
                
                # Direct output without intermediate object - BBO data as DEBUG level
                # Keep original string format for prices to preserve all decimal places
                bid_price_str = msg.get('b', '0')
                ask_price_str = msg.get('a', '0')
                
                self.log.debug(TradingLogger.FEED_HANDLER,
                              "(received=%s, ts=%s, symbol='%s', bid_px=%s, bid_qty=%s, ask_px=%s, ask_qty=%s, exchange='BINANCE')",
                              received, ts, self.output_symbol,
                              bid_price_str,  # best bid price as string
                              float(msg.get('B', 0)),  # best bid qty
                              ask_price_str,  # best ask price as string
                              float(msg.get('A', 0)))  # best ask qty
            else:
                # Log unknown event types for debugging
                if event_type:
                    self.log.debug(TradingLogger.FEED_HANDLER, "Binance unknown event type: %s", event_type)
                      
        except orjson.JSONDecodeError as e:
            self.log.error(TradingLogger.FEED_HANDLER, "JSON decode error: %s", e)
        except Exception as e:
            self.log.error(TradingLogger.FEED_HANDLER, "Message processing error: %s", e)
            
    async def run(self):
        """Main event loop with reconnection logic"""
        heartbeat_task = None
        
        while self.running:
            try:
                await self.connect()
                await self.subscribe()
                
                # Start heartbeat task
                heartbeat_task = asyncio.create_task(self.handle_heartbeat())
                
                # Message processing loop
                async for message in self.ws:
                    await self.process_message(message)
                    
            except websockets.exceptions.ConnectionClosed:
                self.log.info(TradingLogger.FEED_HANDLER, "Connection closed, reconnecting...")
            except Exception as e:
                self.log.error(TradingLogger.FEED_HANDLER, "Unexpected error: %s", e)
            finally:
                if heartbeat_task and not heartbeat_task.done():
                    heartbeat_task.cancel()
                    try:
                        await heartbeat_task
                    except asyncio.CancelledError:
                        pass
                        
                if self.ws:
                    await self.ws.close()
                    self.log.warning(TradingLogger.FEED_HANDLER, "WebSocket connection closed")
                    
                if self.running:
                    await asyncio.sleep(self.backoff)
                    self.backoff = min(self.backoff * 2, self.max_backoff)


# Import optimized WebSocket creation from main.py
async def create_optimized_websocket(url: str, logger=None):
    """Create WebSocket connection with low-latency settings"""
    return await websockets.connect(
        url,
        ping_interval=180,      # Binance sends ping every 3 minutes
        ping_timeout=60,        # Generous timeout for Binance
        close_timeout=10,       # Keep reasonable close timeout
        max_size=2**16,        # 64KB max message size
        compression=None,       # Binance doesn't use compression
        max_queue=32           # Limit queue size to detect backpressure
    )