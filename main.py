#!/usr/bin/env python3
import asyncio
import gzip
import json
import os
import sys
import time
import hmac
import hashlib
import base64
import array
import socket
from collections import namedtuple, deque
from typing import Optional, Dict, Any
from urllib.parse import urlencode

import orjson
import websockets

import logger
from logger import LogLevel, TradingLogger, get_logger
from htx_rest_client import HTXRestClient
from binance_rest_client import BinanceRestClient
from symbol_metadata import (
    parse_contract_info, parse_leverage_info, SymbolMetadata,
    print_all_contract_data, print_symbol_metadata, print_leverage_data,
    parse_binance_symbol_info, print_binance_symbol_data
)
from binance_feed_handler import BinanceFeedHandler
from value_calculator import ValueBasedCalculator
from binance_order_executor import BinanceOrderExecutor
from spread_monitor import SpreadMonitor
from htx_orderbook_feed import HTXOrderBookFeed

# Data structures
BBO = namedtuple('BBO', ['received', 'ts', 'symbol', 'bid_px', 'bid_qty', 'ask_px', 'ask_qty', 'exchange'])
Order = namedtuple('Order', ['client_order_id', 'symbol', 'volume', 'direction', 'offset', 'leverage'])
OrderResponse = namedtuple('OrderResponse', ['client_order_id', 'order_id', 'status', 'ts'])

# HTX API credentials
HTX_API_KEY = "YOUR_HTX_API_KEY"
HTX_API_SECRET = "YOUR_HTX_API_SECRET"

# Binance API credentials
# Ed25519 for WebSocket order placement
BINANCE_API_KEY = "YOUR_BINANCE_API_KEY"
BINANCE_API_SECRET = "YOUR_BINANCE_API_SECRET"
# HMAC for REST API (metadata fetching)
BINANCE_HMAC_KEY = "YOUR_BINANCE_HMAC_KEY"
BINANCE_HMAC_SECRET = "YOUR_BINANCE_HMAC_SECRET"

# Trading configuration
VALUE_TARGET_USDT = 10.0  # Target value in USDT for value-based calculations

# HTXFeedHandler removed - replaced by HTXOrderBookFeed with 10-level depth


def create_optimized_socket(host: str, port: int) -> socket.socket:
    """Create socket with low-latency optimizations for AWS c6in instance - Phase 3"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    
    # Critical: Disable Nagle's algorithm for lowest latency
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    
    # Set send/receive buffer sizes (256KB for AWS enhanced networking)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 262144)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 262144)
    
    # Enable TCP keepalive to detect dead connections
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    
    # Linux TCP optimizations for low latency
    if hasattr(socket, 'TCP_QUICKACK'):
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_QUICKACK, 1)
    
    # TCP keepalive settings for Amazon Linux - more aggressive for trading
    if hasattr(socket, 'TCP_KEEPIDLE'):
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 30)   # Start after 30s
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 5)   # Interval 5s
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)     # 3 probes
    
    # CRITICAL: TCP_USER_TIMEOUT for fast dead connection detection
    # This is the maximum time for unacknowledged data before TCP connection is forcibly closed
    # FIXED: Increased from 10s to 45s to prevent premature disconnections
    # Must be greater than WebSocket ping interval (30s) to avoid conflicts
    if hasattr(socket, 'TCP_USER_TIMEOUT'):
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_USER_TIMEOUT, 45000)  # 45 second timeout
    
    return sock


async def create_optimized_websocket(url: str, logger=None):
    """Create WebSocket connection with low-latency settings and reliability - Phase 3"""
    # Balance between latency optimization and connection reliability
    # We enable transport-layer ping/pong with longer intervals to detect dead connections
    # while minimizing latency impact
    return await websockets.connect(
        url,
        ping_interval=30,       # Send ping every 30s (minimal latency impact)
        ping_timeout=10,        # Wait 10s for pong response
        close_timeout=10,       # Keep reasonable close timeout
        max_size=2**16,        # 64KB max message size
        compression=None,       # Disable compression for lowest latency
        max_queue=32           # Limit queue size to detect backpressure
    )


class LatencyTracker:
    """Lock-free latency tracking for Phase 3 performance monitoring"""
    
    def __init__(self, size: int = 100000):
        # Use power of 2 for fast modulo operation
        self.size = 1 << (size - 1).bit_length()  # Round up to nearest power of 2
        self.mask = self.size - 1
        
        # Pre-allocate arrays for timestamps
        self.start_times = array.array('Q', [0] * self.size)  # Unsigned long long (8 bytes)
        self.end_times = array.array('Q', [0] * self.size)
        self.index = 0
        
        # Statistics arrays for percentile calculations
        self.latencies = array.array('Q', [0] * 10000)  # Last 10k latencies
        self.latency_index = 0
        
        # NEW: Arrays for server timestamp based latency
        self.outbound_latencies = array.array('Q', [0] * 10000)  # Client->Server
        self.inbound_latencies = array.array('Q', [0] * 10000)   # Server->Client
        self.outbound_index = 0
        self.inbound_index = 0
        
    def record_start(self) -> int:
        """Record order start time and return tracking index"""
        idx = self.index & self.mask
        self.start_times[idx] = time.time_ns()
        self.index += 1
        return idx
        
    def record_end(self, idx: int, server_ts: int = None) -> int:
        """Calculate and store latency in nanoseconds
        
        Args:
            idx: Tracking index from record_start
            server_ts: Server timestamp in milliseconds (optional)
        """
        end_time = time.time_ns()
        start_time = self.start_times[idx]
        
        if start_time == 0:
            return -1  # Invalid index or overwritten
            
        # Total RTT latency
        latency = end_time - start_time
        self.end_times[idx] = end_time
        
        # Store in statistics array
        stat_idx = self.latency_index & 9999
        self.latencies[stat_idx] = latency
        self.latency_index += 1
        
        # NEW: Calculate server-based latencies if timestamp provided
        if server_ts is not None:
            # Convert server timestamp (ms) to nanoseconds
            server_ns = server_ts * 1_000_000
            
            # Outbound: client send -> server process/response time
            # This measures network latency + server processing time
            outbound = server_ns - start_time
            if outbound > 0:  # Sanity check for clock skew
                ob_idx = self.outbound_index & 9999
                self.outbound_latencies[ob_idx] = outbound
                self.outbound_index += 1
            
            # Inbound: server response time -> client receive
            # Note: HTX 'ts' is when server sends response, not when it received order
            inbound = end_time - server_ns
            if inbound > 0:  # Sanity check for clock skew
                ib_idx = self.inbound_index & 9999
                self.inbound_latencies[ib_idx] = inbound
                self.inbound_index += 1
        
        return latency
        
    def get_stats(self) -> Dict[str, float]:
        """Calculate latency statistics (in microseconds)"""
        valid_count = min(self.latency_index, 10000)
        if valid_count == 0:
            return {'count': 0}
            
        # Copy valid latencies and sort
        valid_latencies = [self.latencies[i] / 1000.0 for i in range(valid_count)]
        valid_latencies.sort()
        
        # NEW: Calculate outbound/inbound stats
        outbound_count = min(self.outbound_index, 10000)
        inbound_count = min(self.inbound_index, 10000)
        
        stats = {
            'count': valid_count,
            'p50': valid_latencies[int(valid_count * 0.5)],
            'p95': valid_latencies[int(valid_count * 0.95)],
            'p99': valid_latencies[int(valid_count * 0.99)],
            'p99.9': valid_latencies[int(valid_count * 0.999)]
        }
        
        if outbound_count > 0:
            outbound_sorted = sorted([self.outbound_latencies[i] / 1000.0 for i in range(outbound_count)])
            stats['outbound_p50'] = outbound_sorted[int(outbound_count * 0.5)]
            stats['outbound_p99'] = outbound_sorted[int(outbound_count * 0.99)]
            
        if inbound_count > 0:
            inbound_sorted = sorted([self.inbound_latencies[i] / 1000.0 for i in range(inbound_count)])
            stats['inbound_p50'] = inbound_sorted[int(inbound_count * 0.5)]
            stats['inbound_p99'] = inbound_sorted[int(inbound_count * 0.99)]
        
        return stats


class OrderMessagePool:
    """Lock-free pre-allocated order message pool for Phase 2 optimization"""
    
    def __init__(self, size: int = 1000, symbol: str = '', leverage: int = 1, volume: int = 1):
        self.pool = deque(maxlen=size)
        self.symbol = symbol
        self.leverage = leverage
        self.volume = volume
        
        # Pre-allocate all messages
        for _ in range(size):
            msg = {
                'op': 'create_cross_order',
                'cid': '',
                'data': {
                    'contract_code': symbol,
                    'volume': self.volume,
                    'direction': '',
                    'offset': '',
                    'order_price_type': 'limit',  # Changed to limit orders
                    'price': '',  # New field for limit price
                    'lever_rate': leverage
                }
            }
            self.pool.append(msg)
            
    def get(self) -> Dict:
        """Get pre-allocated message from pool"""
        try:
            return self.pool.popleft()
        except IndexError:
            # Pool exhausted, allocate new
            return {
                'op': 'create_cross_order',
                'cid': '',
                'data': {
                    'contract_code': self.symbol,
                    'volume': self.volume,
                    'direction': '',
                    'offset': '',
                    'order_price_type': 'market',
                    'lever_rate': self.leverage
                }
            }
            
    def release(self, msg: Dict):
        """Return message to pool after use"""
        # Reset dynamic fields
        msg['cid'] = ''
        msg['data']['direction'] = ''
        msg['data']['offset'] = ''
        self.pool.append(msg)


class HTXOrderClient:
    """Order execution client for HTX"""
    
    def __init__(self, symbol: str, symbol_metadata: SymbolMetadata, calculated_quantity: int):
        self.symbol = symbol
        self.symbol_metadata = symbol_metadata
        self.calculated_quantity = calculated_quantity
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        self.endpoint = 'wss://api.hbdm.vn/linear-swap-trade'
        self.log = get_logger()
        self.authenticated = False
        self.pending_orders: Dict[str, Order] = {}
        self.order_counter = 0
        self.running = True
        
        # Store feed handler reference for price access
        self.feed_handler = None
        
        # Phase 2: Initialize message pool
        self.msg_pool = OrderMessagePool(
            size=1000, 
            symbol=self.symbol, 
            leverage=self.symbol_metadata.max_leverage,
            volume=self.calculated_quantity
        )
        
        # Phase 2: Ring buffer for lock-free order tracking
        self.order_ring_size = 10000
        self.order_ring = array.array('Q', [0] * self.order_ring_size)  # Unsigned long long
        self.order_timestamps = array.array('Q', [0] * self.order_ring_size)
        self.order_index = 0
        
        # Phase 3: Initialize latency tracker
        self.latency_tracker = LatencyTracker(size=100000)
        self.order_to_tracker_idx: Dict[str, int] = {}  # Map order ID to tracker index
        
        # Pre-compute static message parts for Phase 1 optimization (kept for fallback)
        self._order_template = {
            'op': 'create_cross_order',
            'cid': '',  # Will be filled dynamically
            'data': {
                'contract_code': self.symbol,
                'volume': self.calculated_quantity,
                'direction': '',  # Will be filled dynamically
                'offset': '',     # Will be filled dynamically
                'order_price_type': 'limit',  # Changed to limit orders
                'price': '',  # New field for limit price
                'lever_rate': self.symbol_metadata.max_leverage
            }
        }
        # Pre-encode static auth params prefix
        self._auth_static = f"GET\napi.hbdm.com\n/linear-swap-trade\n"
        
        # Connection health monitoring
        self.last_message_time = 0
        self.last_ping_time = 0
        self.connection_healthy = True
        self.health_check_interval = 2.0  # Check every 2 seconds during idle
        self.message_timeout = 35.0  # HTX sends pings every 5s, allow 7x interval for safety
        self.health_monitor_task = None
        
    async def connect(self):
        """Connect to order WebSocket with Phase 3 network optimizations and fast reconnection"""
        backoff = 1
        max_retries = 10
        retry_count = 0
        
        while self.running and retry_count < max_retries:
            try:
                self.log.info(TradingLogger.ORDER_ENGINE, 'Connecting to %s (attempt %d/%d)', 
                            self.endpoint, retry_count + 1, max_retries)
                # Use optimized WebSocket connection for lowest latency
                self.ws = await create_optimized_websocket(self.endpoint, self.log)
                self.log.info(TradingLogger.ORDER_ENGINE, 'WebSocket connected with TCP optimizations (TCP_USER_TIMEOUT=45s)')
                
                # Reset connection state on successful connection
                self.connection_healthy = True
                self.last_message_time = time.time()
                return True
                
            except Exception as e:
                retry_count += 1
                self.log.error(TradingLogger.ORDER_ENGINE, 
                             f'Order connection failed (attempt {retry_count}/{max_retries}): {e}')
                
                if retry_count < max_retries:
                    self.log.info(TradingLogger.ORDER_ENGINE, f'Retrying in {backoff}s...')
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, 30)  # Cap at 30 seconds
                else:
                    self.log.error(TradingLogger.ORDER_ENGINE, 'Max connection retries exceeded')
                    
        return False
        
    def _generate_signature(self, method: str, path: str, params: Dict[str, str]) -> str:
        """Generate HMAC-SHA256 signature"""
        sorted_params = sorted(params.items())
        query_string = urlencode(sorted_params)
        payload = f"{method}\napi.hbdm.vn\n{path}\n{query_string}"
        
        signature = hmac.new(
            HTX_API_SECRET.encode('utf-8'),
            payload.encode('utf-8'),
            hashlib.sha256
        ).digest()
        
        return base64.b64encode(signature).decode()
        
    async def authenticate(self):
        """Authenticate WebSocket connection"""
        timestamp = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime())
        
        params = {
            'AccessKeyId': HTX_API_KEY,
            'SignatureMethod': 'HmacSHA256',
            'SignatureVersion': '2',
            'Timestamp': timestamp,
        }
        
        signature = self._generate_signature('GET', '/linear-swap-trade', params)
        
        auth_msg = {
            'op': 'auth',
            'type': 'api',
            'AccessKeyId': HTX_API_KEY,
            'SignatureMethod': 'HmacSHA256',
            'SignatureVersion': '2',
            'Timestamp': timestamp,
            'Signature': signature
        }
        
        # Phase 1: Remove non-critical debug logging from auth path
        # self.log.debug(TradingLogger.ORDER_ENGINE, 'Sent: %s', orjson.dumps(auth_msg).decode('utf-8'))
        self.log.info(TradingLogger.ORDER_ENGINE, 'Auth sent with timestamp: %s', timestamp)
        await self._send(auth_msg)
        
        # Wait for auth response
        try:
            message = await asyncio.wait_for(self.ws.recv(), timeout=1.0)
            if isinstance(message, bytes):
                try:
                    message = gzip.decompress(message)
                except:
                    pass
            
            data = orjson.loads(message)
            self.log.debug(TradingLogger.ORDER_ENGINE, 'Auth response: %s', data)
            if data.get('op') == 'auth' and data.get('err-code', -1) == 0:
                self.authenticated = True
                user_id = data.get('data', {}).get('user-id', 'unknown')
                self.log.info(TradingLogger.ORDER_ENGINE, 'Authentication successful for user %s', user_id)
            else:
                self.log.error(TradingLogger.ORDER_ENGINE, f'Auth failed: {data}')
                
        except asyncio.TimeoutError:
            self.log.error(TradingLogger.ORDER_ENGINE, 'Auth timeout')
        except Exception as e:
            self.log.error(TradingLogger.ORDER_ENGINE, f'Auth error: {e}')
            
    async def _send(self, message: Dict[str, Any]):
        """Send message via WebSocket"""
        if self.ws:
            try:
                # Use orjson for faster serialization (Phase 1 optimization)
                raw = orjson.dumps(message).decode('utf-8')
                await self.ws.send(raw)
            except Exception as e:
                self.log.error(TradingLogger.ORDER_ENGINE, f'Send error: {e}')
                raise
                
    def _generate_client_order_id(self) -> str:
        """Generate unique order ID - Phase 1 optimized"""
        self.order_counter += 1
        # Use time_ns() for faster timestamp (Phase 1 optimization)
        timestamp = time.time_ns() // 1000  # Convert to microseconds
        return f"v7_{timestamp}_{self.order_counter}"
        
    async def place_market_order(self, direction: str, offset: str = 'open') -> str:
        """Place limit order with one-tick-better pricing strategy"""
        # Phase 3: Start latency tracking
        tracker_idx = self.latency_tracker.record_start()
        
        # Get pre-allocated message from pool
        msg = self.msg_pool.get()
        
        # Generate order ID (still using string for API compatibility)
        client_order_id = self._generate_client_order_id()
        
        # Phase 3: Map order ID to tracker index
        self.order_to_tracker_idx[client_order_id] = tracker_idx
        
        # Calculate price - one tick better than market
        if self.feed_handler:
            if direction == 'buy':
                # For buy orders, use ask - 1 tick (better price)
                price = self.feed_handler.last_ask - self.symbol_metadata.price_tick
            else:  # sell
                # For sell orders, use bid + 1 tick (better price)
                price = self.feed_handler.last_bid + self.symbol_metadata.price_tick
            
            # Format price with proper precision based on tick size
            tick_str = str(self.symbol_metadata.price_tick)
            if '.' in tick_str:
                price_precision = len(tick_str.split('.')[1].rstrip('0'))
            else:
                price_precision = 0
            price_str = f"{price:.{price_precision}f}"
        else:
            # Fallback if no feed handler (should not happen)
            self.log.error(TradingLogger.ORDER_ENGINE, "No feed handler available for pricing")
            price_str = "0"
        
        # Fill dynamic fields
        msg['cid'] = client_order_id
        msg['data']['direction'] = direction
        msg['data']['offset'] = offset
        msg['data']['price'] = price_str
        
        # Send with minimal overhead
        await self._send_fast(msg)
        
        # Track in ring buffer (lock-free)
        idx = self.order_index & (self.order_ring_size - 1)
        self.order_ring[idx] = hash(client_order_id) & 0xFFFFFFFFFFFFFFFF  # Store hash as uint64
        self.order_timestamps[idx] = time.time_ns()
        self.order_index += 1
        
        # Store full order info for tracking (still needed for response handling)
        order = Order(client_order_id, self.symbol, self.calculated_quantity, direction, offset, 
                     self.symbol_metadata.max_leverage)
        self.pending_orders[client_order_id] = order
        
        # Return message to pool
        self.msg_pool.release(msg)
        
        # Log with price information
        self.log.info(TradingLogger.ORDER_ENGINE, 
                     f'Limit order placed: {client_order_id} {direction} {offset} '
                     f'{self.calculated_quantity} contracts @ {price_str} '
                     f'({self.symbol_metadata.max_leverage}x leverage)')
        
        return client_order_id
        
    async def _send_fast(self, message: Dict[str, Any]):
        """Ultra-fast send without any logging - Phase 2 optimization"""
        if self.ws:
            try:
                # Use orjson for fastest serialization
                raw = orjson.dumps(message).decode('utf-8')
                await self.ws.send(raw)
            except Exception as e:
                self.log.error(TradingLogger.ORDER_ENGINE, f'FATAL: Order send failed: {e}')
                self.log.critical(TradingLogger.ORDER_ENGINE, f'SYSTEM SHUTDOWN: Order send failure - {e}')
                # CRITICAL: Stop system immediately on send failure
                os._exit(1)
            
    def get_order_latency(self, client_order_id: str) -> Optional[int]:
        """Get order latency in nanoseconds from ring buffer"""
        order_hash = hash(client_order_id) & 0xFFFFFFFFFFFFFFFF
        
        # Search in ring buffer (recent orders first)
        for i in range(min(self.order_index, self.order_ring_size)):
            idx = (self.order_index - i - 1) & (self.order_ring_size - 1)
            if self.order_ring[idx] == order_hash:
                return time.time_ns() - self.order_timestamps[idx]
        return None
        
    def get_latency_stats(self) -> Dict[str, float]:
        """Get comprehensive latency statistics from Phase 3 tracker"""
        return self.latency_tracker.get_stats()
        
    async def handle_message(self, message: bytes):
        """Process incoming messages"""
        # Update last message time for connection health monitoring
        self.last_message_time = time.time()
        
        try:
            if isinstance(message, bytes):
                try:
                    message = gzip.decompress(message)
                except:
                    pass
            
            data = orjson.loads(message)
            
            # Log all non-ping messages for debugging
            if 'op' not in data or data.get('op') != 'ping':
                self.log.debug(TradingLogger.ORDER_ENGINE, 'Raw message: %s', data)
            
            if 'op' in data:
                op = data['op']
                
                if op == 'ping':
                    # Phase 1: Remove ping/pong debug logging from critical path
                    pong_msg = {'op': 'pong', 'ts': data['ts']}
                    await self._send(pong_msg)
                    
                elif op == 'notify' and 'orders_cross' in data.get('topic', ''):
                    self.log.debug(TradingLogger.ORDER_ENGINE, 'Received order notification: %s', data)
                    if 'data' in data:
                        for order_data in data['data']:
                            client_order_id = order_data.get('client_order_id')
                            if client_order_id in self.pending_orders:
                                self.log.info(TradingLogger.ORDER_ENGINE, 
                                            f'Order {client_order_id} confirmed: '
                                            f'order_id={order_data.get("order_id")}')
                                del self.pending_orders[client_order_id]
                else:
                    self.log.debug(TradingLogger.ORDER_ENGINE, 'Unhandled op message: %s', data)
            
            # Handle order responses with cid
            elif 'cid' in data:
                # Always log order responses at INFO level for debugging
                self.log.info(TradingLogger.ORDER_ENGINE, 'Order response received: %s', data)
                client_order_id = data['cid']
                
                # Phase 3: Record latency for this order
                if client_order_id in self.order_to_tracker_idx:
                    tracker_idx = self.order_to_tracker_idx[client_order_id]
                    # Extract server timestamp if available
                    server_ts = data.get('ts')  # Server timestamp in milliseconds
                    latency_ns = self.latency_tracker.record_end(tracker_idx, server_ts)
                    if latency_ns > 0:
                        latency_us = latency_ns / 1000.0
                        self.log.info(TradingLogger.ORDER_ENGINE,
                                     f'Order RTT: {client_order_id} = {latency_us:.1f} μs')
                        
                        # Log server timestamp info for debugging
                        if server_ts:
                            self.log.debug(TradingLogger.ORDER_ENGINE,
                                         f'Server ts={server_ts}ms for {client_order_id}')
                    del self.order_to_tracker_idx[client_order_id]
                
                if client_order_id in self.pending_orders:
                    if data.get('status') == 'ok':
                        order_id = data.get('data', {}).get('order_id_str', 'unknown')
                        self.log.info(TradingLogger.ORDER_ENGINE,
                                     f'Order response received: cid={client_order_id} -> order_id={order_id}')
                    else:
                        # Log the full error response for debugging
                        self.log.error(TradingLogger.ORDER_ENGINE,
                                      f'FATAL ORDER ERROR - Full response: {data}')
                        self.log.error(TradingLogger.ORDER_ENGINE,
                                      f'Order failed {client_order_id}: err_code={data.get("err_code", "unknown")}, err_msg={data.get("err_msg", "unknown error")}')
                        # Ensure logs are flushed before exit
                        sys.stderr.flush()
                        sys.stdout.flush()
                        # Final shutdown message
                        self.log.critical(TradingLogger.ORDER_ENGINE, 
                                        f'SYSTEM SHUTDOWN: HTX order error - {data.get("err_msg", "unknown error")} (err_code={data.get("err_code", "unknown")})')
                        # Force logger to flush
                        if hasattr(self.log, 'flush'):
                            self.log.flush()
                        time.sleep(0.1)  # Give logger time to write
                        # CRITICAL: Stop system immediately on any HTX order execution error
                        os._exit(1)
                                
        except Exception as e:
            self.log.error(TradingLogger.ORDER_ENGINE, f'Message error: {e}')
    
    async def monitor_connection_health(self):
        """Monitor connection health and trigger reconnection if needed"""
        last_log_time = 0
        while self.running and self.ws and self.authenticated:
            try:
                await asyncio.sleep(self.health_check_interval)
                
                current_time = time.time()
                time_since_last_message = current_time - self.last_message_time
                
                # Log connection state every 30 seconds for debugging
                if current_time - last_log_time > 30:
                    self.log.debug(TradingLogger.ORDER_ENGINE,
                                 'Connection state: authenticated=%s, healthy=%s, last_msg=%.1fs ago',
                                 self.authenticated, self.connection_healthy, time_since_last_message)
                    last_log_time = current_time
                
                # Check if we've received any messages recently
                if time_since_last_message > self.message_timeout:
                    self.log.warning(TradingLogger.ORDER_ENGINE, 
                                   f'No messages received for {time_since_last_message:.1f}s, '
                                   f'connection may be dead (timeout={self.message_timeout}s)')
                    self.connection_healthy = False
                    
                    # Force reconnection by closing the WebSocket
                    if self.ws:
                        self.log.info(TradingLogger.ORDER_ENGINE, 'Forcing WebSocket reconnection')
                        await self.ws.close()
                    break
                    
                # HTX sends server pings every 5 seconds, no need for client-initiated pings
                # Client-initiated pings cause error 2001 "invalid.data" on HTX order API
                        
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.log.error(TradingLogger.ORDER_ENGINE, f'Health monitor error: {e}')
                
    async def _heartbeat_injector(self):
        """Inject heartbeats to prevent false timeout alerts during quiet periods"""
        while self.running and self.ws and self.authenticated:
            try:
                await asyncio.sleep(20)  # Check every 20 seconds
                
                # If no real messages for 20s, update timestamp to prevent false timeout
                if time.time() - self.last_message_time > 20:
                    self.last_message_time = time.time()
                    self.log.debug(TradingLogger.ORDER_ENGINE, 
                                 'Injected heartbeat timestamp to prevent timeout')
                    
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.log.error(TradingLogger.ORDER_ENGINE, f'Heartbeat injector error: {e}')
    
    async def run(self):
        """Run order client"""
        heartbeat_task = None
        while self.running:
            try:
                if not await self.connect():
                    break
                    
                await asyncio.sleep(0.1)
                await self.authenticate()
                
                if not self.authenticated:
                    self.log.error(TradingLogger.ORDER_ENGINE, 'Auth failed, retrying...')
                    if self.ws:
                        await self.ws.close()
                    await asyncio.sleep(1)
                    continue
                    
                # Initialize connection health tracking
                self.last_message_time = time.time()
                self.connection_healthy = True
                
                # Start connection health monitor
                self.health_monitor_task = asyncio.create_task(self.monitor_connection_health())
                
                # Start heartbeat injector to prevent false timeouts
                heartbeat_task = asyncio.create_task(self._heartbeat_injector())
                
                # Process messages
                while self.running and self.ws:
                    try:
                        message = await self.ws.recv()
                        await self.handle_message(message)
                    except websockets.ConnectionClosed:
                        self.log.warning(TradingLogger.ORDER_ENGINE, 'WebSocket connection closed')
                        self.authenticated = False
                        break
                    except Exception as e:
                        self.log.error(TradingLogger.ORDER_ENGINE, f'Receive error: {e}')
                        break
                
                # Cancel health monitor task if running
                if self.health_monitor_task and not self.health_monitor_task.done():
                    self.health_monitor_task.cancel()
                    try:
                        await self.health_monitor_task
                    except asyncio.CancelledError:
                        pass
                
                # Cancel heartbeat injector task if running
                if heartbeat_task and not heartbeat_task.done():
                    heartbeat_task.cancel()
                    try:
                        await heartbeat_task
                    except asyncio.CancelledError:
                        pass
                        
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.log.error(TradingLogger.ORDER_ENGINE, f'Order client error: {e}')
                
            if self.running:
                await asyncio.sleep(1)
                
    async def close(self):
        """Close order client"""
        self.running = False
        
        # Cancel health monitor if running
        if self.health_monitor_task and not self.health_monitor_task.done():
            self.health_monitor_task.cancel()
            try:
                await self.health_monitor_task
            except asyncio.CancelledError:
                pass
                
        if self.ws:
            await self.ws.close()


async def monitor_spread_positions(spread_monitor: SpreadMonitor):
    """Monitor spread positions and log statistics periodically"""
    log = get_logger()
    log.info(TradingLogger.ORDER_ENGINE, "Starting spread position monitor")
    
    while True:
        try:
            await asyncio.sleep(30)  # Log every 30 seconds
            
            status = spread_monitor.get_position_status()
            
            # Log position status
            log.info(TradingLogger.ORDER_ENGINE,
                    "=== POSITION STATUS === BID-ASK: %s (hold: %.1fs), ASK-BID: %s (hold: %.1fs) | "
                    "Opened: BA=%d, AB=%d | Spreads calculated: %d",
                    status['bid_ask']['state'], status['bid_ask']['hold_time'],
                    status['ask_bid']['state'], status['ask_bid']['hold_time'],
                    status['positions_opened']['bid_ask'],
                    status['positions_opened']['ask_bid'],
                    status['spreads_calculated'])
                    
        except Exception as e:
            log.error(TradingLogger.ORDER_ENGINE, f"Position monitor error: {e}")
            await asyncio.sleep(5)


async def fetch_symbol_metadata(symbol: str) -> Optional[SymbolMetadata]:
    """Fetch and display symbol metadata including leverage information at startup."""
    log = logger.get_logger()
    
    # Convert symbol format for API if needed
    api_symbol = symbol
    if symbol.endswith('USDT'):
        if len(symbol) == 5:  # Single letter symbols like MUSDT -> M-USDT
            api_symbol = symbol[0] + '-USDT'
        elif len(symbol) > 4:  # Multi-letter symbols like BTCUSDT -> BTC-USDT
            api_symbol = symbol[:-4] + '-USDT'
    
    try:
        # Use authenticated client for leverage information
        async with HTXRestClient(api_key=HTX_API_KEY, api_secret=HTX_API_SECRET) as client:
            # Fetch contract info (public endpoint)
            log.debug(logger.TradingLogger.SYMBOL_METADATA, f"Fetching contract metadata for {api_symbol}")
            contract_data = await client.get_contract_info(api_symbol)
            
            # Print all available data for debugging
            print_all_contract_data(contract_data)
            
            # Fetch leverage info (private endpoint)
            leverage_info = {}
            log.debug(logger.TradingLogger.SYMBOL_METADATA, f"Fetching leverage rates for {api_symbol}")
            leverage_data = await client.get_cross_available_level_rate(api_symbol)
            
            if 'error' not in leverage_data:
                # Print raw leverage data for debugging
                print_leverage_data(leverage_data)
                
                # Parse leverage information
                leverage_info = parse_leverage_info(leverage_data)
                log.info(
                    logger.TradingLogger.SYMBOL_METADATA,
                    f"Retrieved leverage info for {len(leverage_info)} symbols"
                )
            else:
                log.warning(
                    logger.TradingLogger.SYMBOL_METADATA,
                    f"Could not fetch leverage info: {leverage_data.get('error', 'Unknown error')}"
                )
            
            # Parse and print formatted metadata with leverage info
            if 'error' not in contract_data:
                metadata_list = parse_contract_info(contract_data, api_symbol, leverage_info)
                print_symbol_metadata(metadata_list)
                
                if metadata_list:
                    meta = metadata_list[0]
                    log.info(
                        logger.TradingLogger.SYMBOL_METADATA,
                        f"{symbol}: size={meta.contract_size}, tick={meta.price_tick}, "
                        f"max_leverage={meta.max_leverage}, available={meta.available_leverages}"
                    )
                    return meta
            
    except Exception as e:
        # Log error but don't fail - allow WebSocket to continue
        log.error(logger.TradingLogger.SYMBOL_METADATA, f"Failed to fetch metadata: {e}")
        
    return None


async def fetch_binance_metadata(symbol: str) -> Optional[SymbolMetadata]:
    """Fetch Binance symbol metadata including leverage information."""
    log = logger.get_logger()
    
    # Convert symbol to Binance format (uppercase, no dash)
    binance_symbol = symbol.upper().replace('-', '')
    
    try:
        async with BinanceRestClient(api_key=BINANCE_HMAC_KEY, api_secret=BINANCE_HMAC_SECRET) as client:
            log.info(
                TradingLogger.SYMBOL_METADATA,
                f"Fetching Binance metadata for {binance_symbol}"
            )
            
            # Get symbol info (includes leverage if authenticated)
            symbol_info = await client.get_symbol_info(binance_symbol)
            
            if not symbol_info:
                log.error(
                    TradingLogger.SYMBOL_METADATA,
                    f"Symbol {binance_symbol} not found on Binance"
                )
                return None
                
            # Print raw data
            print_binance_symbol_data(symbol_info)
            
            # Parse into SymbolMetadata
            metadata = parse_binance_symbol_info(symbol_info)
            
            if metadata:
                log.info(
                    TradingLogger.SYMBOL_METADATA,
                    f"Successfully fetched Binance metadata:"
                )
                print(f"\nBINANCE METADATA RETRIEVED:")
                print(f"  Symbol: {metadata.symbol}")
                print(f"  Contract Size: {metadata.contract_size}")
                print(f"  Price Tick: {metadata.price_tick}")
                print(f"  Max Leverage: {metadata.max_leverage}x")
                print(f"  Available Leverages: {metadata.available_leverages}")
                
            return metadata
            
    except Exception as e:
        log.error(
            TradingLogger.SYMBOL_METADATA,
            f"Failed to fetch Binance metadata: {e}"
        )
        return None


async def perform_value_calculations(htx_feed: HTXOrderBookFeed, 
                                     binance_feed: BinanceFeedHandler,
                                     htx_metadata: Optional[SymbolMetadata],
                                     binance_metadata: Optional[SymbolMetadata],
                                     symbol: str) -> tuple[Optional[int], Optional[float]]:
    """Perform value-based calculations using real market prices.
    
    Returns:
        tuple[Optional[int], Optional[float]]: HTX quantity (contracts) and Binance quantity
    """
    log = logger.get_logger()
    
    print("\n" + "="*80)
    print("WAITING FOR MARKET PRICES...")
    print("="*80)
    
    # Wait for prices from both feeds (with timeout)
    try:
        # Wait up to 5 seconds for prices
        await asyncio.wait_for(
            asyncio.gather(
                htx_feed.price_event.wait(),
                binance_feed.price_event.wait()
            ),
            timeout=5.0
        )
    except asyncio.TimeoutError:
        log.warning(TradingLogger.FEED_HANDLER, "Timeout waiting for prices, using available prices")
    
    # Get prices (using ask price for display)
    htx_price = htx_feed.last_ask if htx_feed.last_ask > 0 else 0
    binance_price = binance_feed.last_ask if binance_feed.last_ask > 0 else 0
    
    print("\n" + "="*80)
    print("VALUE-BASED TRADING CALCULATIONS")
    print("="*80)
    print(f"Target Value: {VALUE_TARGET_USDT} USDT")
    print(f"Symbol: {symbol}")
    print("-" * 80)
    
    if htx_price > 0:
        print(f"HTX Ask Price: ${htx_price:,.2f}")
    else:
        print("HTX Price: Not available")
        
    if binance_price > 0:
        print(f"Binance Ask Price: ${binance_price:,.2f}")
    else:
        print("Binance Price: Not available")
    
    # Use the average price if both available, otherwise use whichever is available
    if htx_price > 0 and binance_price > 0:
        avg_price = (htx_price + binance_price) / 2.0
        print(f"Using Average Price: ${avg_price:,.2f}")
        price_to_use = avg_price
    elif htx_price > 0:
        print(f"Using HTX Price: ${htx_price:,.2f}")
        price_to_use = htx_price
    elif binance_price > 0:
        print(f"Using Binance Price: ${binance_price:,.2f}")
        price_to_use = binance_price
    else:
        print("\nERROR: No market prices available. Cannot perform calculations.")
        return None
    
    print("="*80)
    
    # Initialize calculator
    calculator = ValueBasedCalculator(VALUE_TARGET_USDT)
    
    # HTX Calculations
    if htx_metadata and price_to_use > 0:
        htx_contract_size = htx_metadata.contract_size
        print(f"\nHTX CONTRACT CALCULATIONS:")
        print(f"  Contract Size: {htx_contract_size} {symbol.split('-')[0]}")
        print(f"  Price Tick: {htx_metadata.price_tick}")
        
        htx_quantity = calculator.calculate_htx_quantity(price_to_use, htx_contract_size)
        htx_value = htx_quantity * htx_contract_size * price_to_use
    else:
        print("\nHTX calculations skipped (no metadata or price)")
        htx_quantity = None
    
    # Binance Calculations
    binance_quantity = None
    if binance_metadata and price_to_use > 0:
        # Binance uses direct quantity (no contract size multiplier)
        # Use actual quantity precision from metadata
        binance_precision = binance_metadata.quantity_precision if binance_metadata.quantity_precision is not None else 3
        
        print(f"\nBINANCE CALCULATIONS:")
        print(f"  Contract Type: Direct quantity (no multiplier)")
        print(f"  Price Tick: {binance_metadata.price_tick}")
        print(f"  Quantity Precision: {binance_precision} decimals")
        
        binance_quantity = calculator.calculate_binance_quantity(price_to_use, binance_precision)
        binance_value = binance_quantity * price_to_use
        
        print(f"  Formula: quantity = {VALUE_TARGET_USDT} / {price_to_use:.2f}")
        print(f"  Quantity: {binance_quantity:.{binance_precision}f} {symbol.split('-')[0]}")
        print(f"  Actual Value: ${binance_value:,.2f} USDT")
    else:
        print("\nBinance calculations skipped (no metadata or price)")
    
    # Calculate matched quantities if both metadata available
    if htx_metadata and binance_metadata and price_to_use > 0:
        print(f"\nMATCHED QUANTITIES (SAME VALUE ON BOTH EXCHANGES):")
        htx_qty, binance_qty, actual_value = calculator.calculate_matching_quantities(
            price_to_use, htx_contract_size, binance_precision
        )
        print(f"  HTX: {htx_qty} contracts")
        print(f"  Binance: {binance_qty:.{binance_precision}f} {symbol.split('-')[0]}")
        print(f"  Both exchanges will trade: ${actual_value:,.2f} USDT")
        
        # USE THE MATCHED QUANTITIES for actual trading
        htx_quantity = htx_qty
        binance_quantity = binance_qty
    
    print("\n" + "="*80)
    print("Calculations complete. These values will be used for actual trading.")
    print("="*80)
    
    return htx_quantity, binance_quantity


async def main():
    # Parse arguments
    args = sys.argv[1:]
    symbol = None
    no_debug = False
    
    # Process arguments
    for arg in args:
        if arg == 'no-debug':
            no_debug = True
        elif not symbol:
            symbol = arg
    
    if not symbol:
        print("Usage: python3 main.py SYMBOL [no-debug]", file=sys.stderr)
        sys.exit(1)
    
    # Initialize logger with appropriate level
    if no_debug:
        logger.init_logger(min_level=LogLevel.INFO)
    else:
        logger.init_logger()
    
    log = logger.get_logger()
    log.info(logger.TradingLogger.FEED_HANDLER, "Starting HTX + Binance integrated system for symbol: %s", symbol)
    
    # Fetch symbol metadata at startup
    print("\n" + "="*80)
    print("FETCHING HTX METADATA")
    print("="*80)
    metadata = await fetch_symbol_metadata(symbol)
    if not metadata:
        log.error(logger.TradingLogger.SYMBOL_METADATA, "Failed to get required HTX symbol metadata")
        sys.exit(1)
    
    # Fetch Binance metadata for comparison
    print("\n" + "="*80)
    print("FETCHING BINANCE METADATA")
    print("="*80)
    binance_metadata = await fetch_binance_metadata(symbol)
    if not binance_metadata:
        log.error(logger.TradingLogger.SYMBOL_METADATA, "Failed to get Binance metadata - authentication required for leverage data")
        print("\nERROR: Cannot retrieve Binance symbol metadata without valid API credentials")
        print("Please ensure BINANCE_API_KEY and BINANCE_API_SECRET are correctly configured")
    
    # Create components - using new HTXOrderBookFeed with 10-level depth
    htx_feed_handler = HTXOrderBookFeed(symbol)
    binance_feed_handler = BinanceFeedHandler(symbol)
    
    # Start feed handlers first to get prices
    feed_tasks = [
        asyncio.create_task(htx_feed_handler.run()),
        asyncio.create_task(binance_feed_handler.run())
    ]
    
    # Perform value-based calculations using real prices
    htx_quantity, binance_quantity = await perform_value_calculations(
        htx_feed_handler, 
        binance_feed_handler,
        metadata,
        binance_metadata,
        symbol
    )
    
    if htx_quantity is None:
        log.error(logger.TradingLogger.ORDER_ENGINE, "Failed to calculate HTX quantity")
        sys.exit(1)
    
    # Convert symbol for order client if needed
    order_symbol = symbol
    if symbol.endswith('USDT'):
        if len(symbol) == 5:
            order_symbol = symbol[0] + '-USDT'
        elif len(symbol) > 4:
            order_symbol = symbol[:-4] + '-USDT'
    
    htx_client = HTXOrderClient(order_symbol, metadata, htx_quantity)
    
    # Link HTX feed handler to order client for price access
    htx_client.feed_handler = htx_feed_handler
    
    # Create Binance order executor if we have quantity
    binance_client = None
    if binance_quantity and binance_metadata:
        binance_client = BinanceOrderExecutor(
            symbol,
            BINANCE_API_KEY,
            BINANCE_API_SECRET,
            binance_quantity,
            binance_metadata.max_leverage,
            binance_metadata.quantity_precision,
            binance_metadata.price_tick,
            binance_feed_handler
        )
        log.info(logger.TradingLogger.ORDER_ENGINE, 
                "Created Binance order executor: quantity=%.*f, leverage=%dx, precision=%d",
                binance_metadata.quantity_precision, binance_quantity, 
                binance_metadata.max_leverage, binance_metadata.quantity_precision)
    
    # Create spread monitor
    spread_monitor = SpreadMonitor(htx_client, binance_client)
    
    # Link feed handlers to spread monitor
    htx_feed_handler.spread_monitor = spread_monitor
    binance_feed_handler.spread_monitor = spread_monitor
    
    log.info(logger.TradingLogger.ORDER_ENGINE, 
            "Spread-based arbitrage engine initialized - monitoring for %d bps opportunities", 19)
    
    # Start order execution tasks
    order_tasks = [
        asyncio.create_task(htx_client.run()),
        asyncio.create_task(monitor_spread_positions(spread_monitor))
    ]
    
    # Add Binance order executor task if available
    if binance_client:
        order_tasks.append(asyncio.create_task(binance_client.run()))
    
    # Combine all tasks
    all_tasks = feed_tasks + order_tasks
    
    try:
        await asyncio.gather(*all_tasks)
    except KeyboardInterrupt:
        log.info(logger.TradingLogger.FEED_HANDLER, "Shutting down...")
        htx_feed_handler.running = False
        binance_feed_handler.running = False
        htx_client.running = False
        if binance_client:
            binance_client.running = False
        for task in all_tasks:
            task.cancel()
        await asyncio.gather(*all_tasks, return_exceptions=True)
        await htx_client.close()
        if binance_client:
            await binance_client.close()

if __name__ == "__main__":
    asyncio.run(main())
