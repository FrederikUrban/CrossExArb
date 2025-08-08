#!/usr/bin/env python3
"""
Binance REST API Client for Symbol Metadata Retrieval
Mirrors HTX patterns for architectural consistency
"""

import asyncio
import time
import hmac
import hashlib
from typing import Dict, Any, Optional, List
from urllib.parse import urlencode

import aiohttp
import orjson

from logger import TradingLogger, get_logger


class BinanceRestClient:
    """Async REST client for Binance Futures API"""
    
    def __init__(self, base_url: str = "https://fapi.binance.com", 
                 api_key: Optional[str] = None, 
                 api_secret: Optional[str] = None):
        """Initialize Binance REST client
        
        Args:
            base_url: Binance Futures API base URL
            api_key: API key for authenticated endpoints
            api_secret: API secret for request signing
        """
        self.base_url = base_url
        self.api_key = api_key
        self.api_secret = api_secret
        self.session: Optional[aiohttp.ClientSession] = None
        self.log = get_logger()
        
    async def __aenter__(self):
        """Async context manager entry"""
        timeout = aiohttp.ClientTimeout(total=10)
        self.session = aiohttp.ClientSession(
            timeout=timeout,
            json_serialize=lambda x: orjson.dumps(x).decode('utf-8')
        )
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        if self.session:
            await self.session.close()
            
    def _generate_signature(self, params: Dict[str, Any]) -> str:
        """Generate HMAC-SHA256 signature for request
        
        Args:
            params: Request parameters
            
        Returns:
            Hex signature string
        """
        query_string = urlencode(sorted(params.items()))
        return hmac.new(
            self.api_secret.encode('utf-8'),
            query_string.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        
    async def _request(self, method: str, endpoint: str, 
                      params: Optional[Dict[str, Any]] = None,
                      signed: bool = False) -> Dict[str, Any]:
        """Make HTTP request to Binance API
        
        Args:
            method: HTTP method
            endpoint: API endpoint path
            params: Request parameters
            signed: Whether request requires signature
            
        Returns:
            Parsed JSON response
            
        Raises:
            Exception: On API errors
        """
        if not self.session:
            raise RuntimeError("Session not initialized")
            
        url = f"{self.base_url}{endpoint}"
        
        if params is None:
            params = {}
            
        # Add timestamp and signature for authenticated endpoints
        if signed:
            if not self.api_key or not self.api_secret:
                raise ValueError("API credentials required for signed requests")
                
            params['timestamp'] = int(time.time() * 1000)
            params['signature'] = self._generate_signature(params)
            
        headers = {}
        if self.api_key:
            headers['X-MBX-APIKEY'] = self.api_key
            
        try:
            async with self.session.request(
                method, url, params=params, headers=headers
            ) as response:
                text = await response.text()
                
                # Check HTTP status
                if response.status != 200:
                    self.log.error(
                        TradingLogger.SYMBOL_METADATA,
                        f"Binance API error: "
                        f"status={response.status}, response={text}"
                    )
                    raise Exception(f"API error {response.status}: {text}")
                    
                # Parse JSON with orjson
                data = orjson.loads(text)
                
                # Check for error response
                if isinstance(data, dict) and 'code' in data:
                    self.log.error(
                        TradingLogger.SYMBOL_METADATA,
                        f"Binance error: "
                        f"code={data['code']}, msg={data.get('msg', 'Unknown')}"
                    )
                    raise Exception(f"Binance error {data['code']}: {data.get('msg')}")
                    
                return data
                
        except asyncio.TimeoutError:
            self.log.error(
                TradingLogger.SYMBOL_METADATA,
                f"Request timeout: {endpoint}"
            )
            raise
        except Exception as e:
            self.log.error(
                TradingLogger.SYMBOL_METADATA,
                f"Request failed: {endpoint} - {str(e)}"
            )
            raise
            
    async def get_exchange_info(self) -> Dict[str, Any]:
        """Get exchange information including all contract specifications
        
        Returns:
            Exchange info with symbol metadata
        """
        return await self._request('GET', '/fapi/v1/exchangeInfo')
        
    async def get_leverage_brackets(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get leverage bracket information for symbols
        
        Args:
            symbol: Specific symbol to query (optional)
            
        Returns:
            List of leverage bracket info
        """
        params = {}
        if symbol:
            params['symbol'] = symbol
            
        return await self._request(
            'GET', 
            '/fapi/v1/leverageBracket',
            params=params,
            signed=True
        )
        
    async def get_symbol_info(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Get metadata for a specific symbol
        
        Args:
            symbol: Symbol to query (e.g., 'BTCUSDT')
            
        Returns:
            Combined contract and leverage info, or None if not found
        """
        try:
            # Get exchange info
            exchange_info = await self.get_exchange_info()
            
            # Find symbol in response
            symbol_info = None
            for s in exchange_info.get('symbols', []):
                if s['symbol'] == symbol.upper():
                    symbol_info = s
                    break
                    
            if not symbol_info:
                self.log.warning(
                    TradingLogger.SYMBOL_METADATA,
                    f"Symbol {symbol} not found in exchange info"
                )
                return None
                
            # Get leverage info if credentials available
            leverage_info = None
            if self.api_key and self.api_secret:
                try:
                    leverage_brackets = await self.get_leverage_brackets(symbol.upper())
                    if leverage_brackets and len(leverage_brackets) > 0:
                        leverage_info = leverage_brackets[0]
                except Exception as e:
                    self.log.warning(
                        TradingLogger.SYMBOL_METADATA,
                        f"Failed to get leverage info: {e}"
                    )
                    
            # Combine info
            # Note: Binance perp futures have implicit contract size of 1
            result = {
                'symbol': symbol_info['symbol'],
                'contractType': symbol_info.get('contractType', 'PERPETUAL'),
                'status': symbol_info.get('status', 'TRADING'),
                'contractSize': 1,  # Binance perp futures are 1:1 with base asset
                'pricePrecision': symbol_info.get('pricePrecision', 2),
                'quantityPrecision': symbol_info.get('quantityPrecision', 3),
                'baseAsset': symbol_info.get('baseAsset'),
                'quoteAsset': symbol_info.get('quoteAsset'),
                'filters': symbol_info.get('filters', [])
            }
            
            # Add leverage info if available
            if leverage_info:
                result['leverageBrackets'] = leverage_info.get('brackets', [])
                # Extract max leverage from brackets
                max_leverage = 1
                for bracket in leverage_info.get('brackets', []):
                    if bracket.get('initialLeverage', 1) > max_leverage:
                        max_leverage = bracket['initialLeverage']
                result['maxLeverage'] = max_leverage
                
            return result
            
        except Exception as e:
            self.log.error(
                TradingLogger.SYMBOL_METADATA,
                f"Failed to get symbol info for {symbol}: {e}"
            )
            return None


async def test_client():
    """Test the Binance REST client"""
    # Test without credentials (public endpoints only)
    async with BinanceRestClient() as client:
        try:
            # Test exchange info
            print("Testing exchange info...")
            info = await client.get_exchange_info()
            print(f"Got {len(info.get('symbols', []))} symbols")
            
            # Test specific symbol
            print("\nTesting BTCUSDT info...")
            symbol_info = await client.get_symbol_info('BTCUSDT')
            if symbol_info:
                print(f"Symbol: {symbol_info['symbol']}")
                print(f"Contract Size: {symbol_info['contractSize']}")
                print(f"Price Precision: {symbol_info['pricePrecision']}")
                print(f"Status: {symbol_info['status']}")
                
        except Exception as e:
            print(f"Error: {e}")


if __name__ == "__main__":
    asyncio.run(test_client())