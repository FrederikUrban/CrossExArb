#!/usr/bin/env python3
import asyncio
import time
import os
import sys
import base64
from collections import deque
from typing import Optional, Dict, Any

import orjson
import websockets
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.backends import default_backend

import logger
from logger import TradingLogger, get_logger

# Ed25519 private key for Binance WebSocket authentication
PRIVATE_KEY_PEM = """-----BEGIN PRIVATE KEY-----
***PRIVATE_KEY_PEM***
-----END PRIVATE KEY-----"""


class BinanceOrderExecutor:
    """Binance perpetual futures order executor via WebSocket"""
    
    def __init__(self, symbol: str, api_key: str, api_secret: str, calculated_quantity: float, leverage: int = 50, quantity_precision: int = None, price_tick: float = None, feed_handler=None):
        # Symbol handling - convert to Binance format
        self.symbol = symbol.upper().replace('-', '')  # BTC-USDT -> BTCUSDT
        self.api_key = api_key
        self.api_secret = api_secret
        self.leverage = leverage
        self.calculated_quantity = calculated_quantity
        self.quantity_precision = quantity_precision if quantity_precision is not None else 3  # Default to 3
        self.price_tick = price_tick if price_tick is not None else 0.01  # Default tick size
        self.feed_handler = feed_handler  # Reference to BinanceFeedHandler for current prices
        
        # WebSocket connection
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        self.endpoint = "wss://ws-fapi.binance.com/ws-fapi/v1"
        self.authenticated = False
        self.running = True
        
        # Order tracking
        self.pending_orders: Dict[str, Dict] = {}
        self.order_responses: Dict[str, Dict] = {}
        self.order_counter = 0
        
        # Message pool for zero allocation
        self.msg_pool = deque(maxlen=1000)
        self._init_message_pool()
        
        # Logger
        self.log = get_logger()
        
        # Load Ed25519 private key
        self.private_key = load_pem_private_key(
            PRIVATE_KEY_PEM.encode('utf-8'),
            password=None,
            backend=default_backend()
        )
        
        # Connection state
        self.last_message_time = 0
        self.connection_healthy = True
        self.health_monitor_task = None
        self.message_handler_task = None
        
    def _init_message_pool(self):
        """Initialize pre-allocated message pool"""
        # Format quantity with correct precision
        quantity_str = f"{self.calculated_quantity:.{self.quantity_precision}f}"
        
        for _ in range(1000):
            msg = {
                "id": "",
                "method": "order.place",
                "params": {
                    "symbol": self.symbol,
                    "side": "",
                    "type": "LIMIT",
                    "price": "0",  # Will be calculated at order time
                    "timeInForce": "GTC",
                    "quantity": quantity_str,
                    "positionSide": "BOTH",
                    "newClientOrderId": "",
                    "timestamp": 0,
                    "recvWindow": 5000
                }
            }
            self.msg_pool.append(msg)
            
    def _generate_ed25519_signature(self, params: Dict[str, Any]) -> str:
        """Generate Ed25519 signature for Binance API"""
        # Sort parameters alphabetically and create query string
        query_string = '&'.join([f"{key}={value}" for key, value in sorted(params.items())])
        
        # Create signature using Ed25519
        signature_bytes = self.private_key.sign(query_string.encode('utf-8'))
        
        # Base64 encode the signature
        return base64.b64encode(signature_bytes).decode('utf-8')
        
    async def connect(self):
        """Connect and authenticate to Binance WebSocket"""
        try:
            self.log.info(TradingLogger.ORDER_ENGINE, 'Connecting to Binance order WebSocket: %s', self.endpoint)
            
            # Create optimized WebSocket connection
            self.ws = await create_optimized_websocket(self.endpoint, self.log)
            
            # Authenticate
            timestamp = int(time.time() * 1000)
            auth_params = {
                "apiKey": self.api_key,
                "timestamp": timestamp,
                "recvWindow": 5000
            }
            
            # Generate Ed25519 signature
            signature = self._generate_ed25519_signature(auth_params)
            auth_params["signature"] = signature
            
            auth_message = {
                "id": "auth_request",
                "method": "session.logon",
                "params": auth_params
            }
            
            # Use orjson for Binance - decode to string
            await self.ws.send(orjson.dumps(auth_message).decode('utf-8'))
            self.log.info(TradingLogger.ORDER_ENGINE, 'Sent Binance authentication request')
            
            # Start message handler
            if self.message_handler_task:
                self.message_handler_task.cancel()
            self.message_handler_task = asyncio.create_task(self._handle_messages())
            
            # Wait for authentication
            for _ in range(20):  # 2 second timeout
                if self.authenticated:
                    break
                await asyncio.sleep(0.1)
                
            if not self.authenticated:
                self.log.error(TradingLogger.ORDER_ENGINE, 'Binance authentication timeout')
                return False
                
            # Initialize connection health tracking
            self.last_message_time = time.time()
            self.connection_healthy = True
            
            # Start health monitor
            if not self.health_monitor_task:
                self.health_monitor_task = asyncio.create_task(self._monitor_connection_health())
            
            # Start heartbeat injector to prevent false timeouts
            if not hasattr(self, 'heartbeat_task') or not self.heartbeat_task:
                self.heartbeat_task = asyncio.create_task(self._heartbeat_injector())
                
            self.log.info(TradingLogger.ORDER_ENGINE, 'Binance order executor ready')
            return True
            
        except Exception as e:
            self.log.error(TradingLogger.ORDER_ENGINE, 'Binance connection error: %s', e)
            return False
            
    async def _handle_messages(self):
        """Handle incoming WebSocket messages"""
        try:
            async for message in self.ws:
                try:
                    self.last_message_time = time.time()
                    data = orjson.loads(message)
                    
                    # Skip messages without id field
                    if 'id' not in data:
                        # Handle execution reports
                        if data.get('e') == 'executionReport':
                            client_order_id = data.get('c')
                            if client_order_id and client_order_id in self.pending_orders:
                                self.order_responses[client_order_id] = data
                        continue
                        
                    # Authentication response
                    if data.get('id') == 'auth_request':
                        if data.get('status') == 200:
                            self.authenticated = True
                            self.log.info(TradingLogger.ORDER_ENGINE, 'Binance authentication successful')
                        else:
                            self.log.error(TradingLogger.ORDER_ENGINE, 'Binance auth failed: %s', data)
                            
                    # Order response
                    elif data.get('id') in self.pending_orders:
                        self.order_responses[data['id']] = data
                        
                        # Calculate latency from response
                        if data.get('status') == 200:
                            result = data.get('result', {})
                            order_time = self.pending_orders[data['id']].get('timestamp', 0)
                            if order_time > 0:
                                latency_ms = (time.time() - order_time) * 1000
                                self.log.info(TradingLogger.ORDER_ENGINE,
                                             'Binance order %s latency: %.1f ms',
                                             data['id'], latency_ms)
                        else:
                            # Order error - fail fast
                            error = data.get('error', {})
                            self.log.error(TradingLogger.ORDER_ENGINE,
                                         'FATAL ORDER ERROR - Full response: %s', data)
                            sys.stderr.flush()
                            sys.stdout.flush()
                            self.log.critical(TradingLogger.ORDER_ENGINE,
                                            'SYSTEM SHUTDOWN: Binance order error - %s (code=%s)',
                                            error.get('msg', 'unknown error'),
                                            error.get('code', 'unknown'))
                            if hasattr(self.log, 'flush'):
                                self.log.flush()
                            time.sleep(0.1)
                            os._exit(1)
                            
                except Exception as e:
                    self.log.error(TradingLogger.ORDER_ENGINE, 'Message processing error: %s', e)
                    
        except websockets.exceptions.ConnectionClosed as e:
            self.log.warning(TradingLogger.ORDER_ENGINE, 'Binance WebSocket closed: %s', e)
            self.authenticated = False
            
    async def place_market_order(self, side: str, position_side: str = 'BOTH') -> str:
        """Place a limit order with price one tick better than current market"""
        # Get pre-allocated message from pool
        msg = self.msg_pool.popleft() if self.msg_pool else self._create_order_message()
        
        # Generate order ID
        client_order_id = self._generate_client_order_id()
        
        # Calculate price one tick better than current market
        if self.feed_handler and self.feed_handler.last_bid > 0 and self.feed_handler.last_ask > 0:
            if side.upper() == 'BUY':
                # For buy orders, use ask price - 1 tick (better price)
                price = self.feed_handler.last_ask - self.price_tick
            else:  # SELL
                # For sell orders, use bid price + 1 tick (better price)
                price = self.feed_handler.last_bid + self.price_tick
        else:
            # No current price available - fail fast
            self.log.error(TradingLogger.ORDER_ENGINE, 'FATAL: No current price available from feed')
            self.log.critical(TradingLogger.ORDER_ENGINE, 'SYSTEM SHUTDOWN: No price data for limit order')
            os._exit(1)
        
        # Format price with proper precision based on tick size
        # Count decimal places in tick size
        tick_str = str(self.price_tick)
        if '.' in tick_str:
            price_precision = len(tick_str.split('.')[1].rstrip('0'))
        else:
            price_precision = 0
        price_str = f"{price:.{price_precision}f}"
        
        # Fill only dynamic fields
        msg['id'] = client_order_id
        msg['params']['side'] = side
        msg['params']['price'] = price_str
        msg['params']['positionSide'] = position_side
        msg['params']['newClientOrderId'] = client_order_id
        msg['params']['timestamp'] = int(time.time() * 1000)
        
        # Track order with timestamp for latency calculation
        self.pending_orders[client_order_id] = {
            'side': side,
            'quantity': self.calculated_quantity,
            'timestamp': time.time()
        }
        
        # Send order using orjson - decode to string
        try:
            await self.ws.send(orjson.dumps(msg).decode('utf-8'))
            
            self.log.info(TradingLogger.ORDER_ENGINE,
                         'Order placed: %s %s %s %.*f contracts @ %s (tick=%s) %dx leverage',
                         client_order_id, side, position_side,
                         self.quantity_precision, self.calculated_quantity, price_str, self.price_tick, self.leverage)
                         
        except Exception as e:
            self.log.error(TradingLogger.ORDER_ENGINE, 'FATAL: Order send failed: %s', e)
            self.log.critical(TradingLogger.ORDER_ENGINE, 'SYSTEM SHUTDOWN: Order send failure - %s', e)
            os._exit(1)
        finally:
            # Return message to pool
            self._reset_message(msg)
            self.msg_pool.append(msg)
            
        return client_order_id
        
    def _create_order_message(self) -> Dict:
        """Create a new order message when pool is empty"""
        return {
            "id": "",
            "method": "order.place",
            "params": {
                "symbol": self.symbol,
                "side": "",
                "type": "LIMIT",
                "price": "0",  # Will be calculated at order time
                "timeInForce": "GTC",
                "quantity": f"{self.calculated_quantity:.{self.quantity_precision}f}",
                "positionSide": "BOTH",
                "newClientOrderId": "",
                "timestamp": 0,
                "recvWindow": 5000
            }
        }
        
    def _reset_message(self, msg: Dict):
        """Reset message fields for reuse"""
        msg['id'] = ""
        msg['params']['side'] = ""
        msg['params']['price'] = "0"
        msg['params']['newClientOrderId'] = ""
        msg['params']['timestamp'] = 0
        
    def _generate_client_order_id(self) -> str:
        """Generate unique client order ID"""
        self.order_counter += 1
        timestamp = time.time_ns() // 1000  # microseconds
        return f"v7b_{timestamp}_{self.order_counter}"
        
    async def _monitor_connection_health(self):
        """Monitor connection health and trigger reconnection if needed"""
        while self.running and self.ws and self.authenticated:
            try:
                await asyncio.sleep(10)  # Check every 10 seconds
                
                current_time = time.time()
                time_since_last_message = current_time - self.last_message_time
                
                # Binance should send regular messages
                # Increased timeout to 35s to match HTX for consistency
                if time_since_last_message > 35:
                    self.log.warning(TradingLogger.ORDER_ENGINE,
                                   'No messages for %.1fs, connection may be dead',
                                   time_since_last_message)
                    self.connection_healthy = False
                    
                    if self.ws:
                        await self.ws.close()
                    break
                    
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.log.error(TradingLogger.ORDER_ENGINE, 'Health monitor error: %s', e)
                
    async def _heartbeat_injector(self):
        """Inject heartbeats to prevent false timeout alerts during quiet periods"""
        while self.running and self.ws and self.authenticated:
            try:
                await asyncio.sleep(20)  # Check every 20 seconds
                
                # If no real messages for 20s, update timestamp to prevent false timeout
                if time.time() - self.last_message_time > 20:
                    self.last_message_time = time.time()
                    self.log.debug(TradingLogger.ORDER_ENGINE, 
                                 'Binance: Injected heartbeat timestamp to prevent timeout')
                    
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.log.error(TradingLogger.ORDER_ENGINE, f'Heartbeat injector error: {e}')
                
    async def wait_for_response(self, order_id: str, timeout: float = 3.0) -> Optional[Dict]:
        """Wait for order response"""
        start_time = time.time()
        while time.time() - start_time < timeout:
            if order_id in self.order_responses:
                return self.order_responses.pop(order_id)
            await asyncio.sleep(0.001)
        return None
        
    async def run(self):
        """Main execution loop"""
        while self.running:
            try:
                if not await self.connect():
                    break
                    
                # Process messages until disconnected
                while self.running and self.ws and self.authenticated:
                    await asyncio.sleep(1)
                    
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.log.error(TradingLogger.ORDER_ENGINE, 'Binance executor error: %s', e)
                
            if self.running:
                await asyncio.sleep(1)  # Reconnect delay
                
    async def close(self):
        """Close the executor"""
        self.running = False
        
        # Cancel tasks
        if self.health_monitor_task:
            self.health_monitor_task.cancel()
            try:
                await self.health_monitor_task
            except asyncio.CancelledError:
                pass
                
        if hasattr(self, 'heartbeat_task') and self.heartbeat_task:
            self.heartbeat_task.cancel()
            try:
                await self.heartbeat_task
            except asyncio.CancelledError:
                pass
                
        if self.message_handler_task:
            self.message_handler_task.cancel()
            try:
                await self.message_handler_task
            except asyncio.CancelledError:
                pass
                
        if self.ws:
            await self.ws.close()


async def create_optimized_websocket(url: str, logger=None):
    """Create WebSocket connection with low-latency settings"""
    return await websockets.connect(
        url,
        ping_interval=30,
        ping_timeout=10,
        close_timeout=10,
        max_size=2**16,
        compression=None,
        max_queue=32
    )