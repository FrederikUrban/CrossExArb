#!/usr/bin/env python3
"""
HTX REST API Client for symbol metadata retrieval.
Supports both public and authenticated API endpoints.
"""

import asyncio
import aiohttp
import orjson
import hmac
import hashlib
import base64
import time
from datetime import datetime
from urllib.parse import urlencode, urlparse
from typing import Optional, Dict, Any
import logger


class HTXRestClient:
    """HTX REST API client supporting both public and authenticated endpoints."""
    
    def __init__(self, base_url: str = "https://api.hbdm.com", 
                 api_key: Optional[str] = None, 
                 api_secret: Optional[str] = None):
        """Initialize HTX REST client.
        
        Args:
            base_url: HTX API base URL (default: global endpoint)
            api_key: HTX API key for authenticated endpoints (optional)
            api_secret: HTX API secret for authenticated endpoints (optional)
        """
        self.base_url = base_url
        self.api_key = api_key
        self.api_secret = api_secret
        self.session: Optional[aiohttp.ClientSession] = None
        self.log = logger.get_logger()
        
    async def __aenter__(self):
        """Async context manager entry."""
        self.session = aiohttp.ClientSession(
            json_serialize=lambda obj: orjson.dumps(obj).decode('utf-8')
        )
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self.session:
            await self.session.close()
            
    def _generate_signature(self, method: str, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Generate HTX API signature for authenticated requests.
        
        Args:
            method: HTTP method (GET, POST, etc.)
            path: API endpoint path
            params: Request parameters
            
        Returns:
            Updated params dict with authentication fields
        """
        # Add timestamp and auth params
        timestamp = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")
        
        auth_params = {
            'AccessKeyId': self.api_key,
            'SignatureMethod': 'HmacSHA256',
            'SignatureVersion': '2',
            'Timestamp': timestamp
        }
        
        # Merge with request params
        all_params = {**params, **auth_params}
        
        # Create signature string
        sorted_params = sorted(all_params.items())
        encoded_params = urlencode(sorted_params)
        
        # Parse URL to get hostname
        parsed = urlparse(self.base_url)
        hostname = parsed.netloc
        
        # Create payload for signature
        payload = f"{method.upper()}\n{hostname}\n{path}\n{encoded_params}"
        
        # Generate signature
        signature = base64.b64encode(
            hmac.new(
                self.api_secret.encode('utf-8'),
                payload.encode('utf-8'),
                hashlib.sha256
            ).digest()
        ).decode('utf-8')
        
        # Add signature to params
        all_params['Signature'] = signature
        
        return all_params
            
    async def get_contract_info(self, symbol: Optional[str] = None) -> Dict[str, Any]:
        """Get contract information from HTX.
        
        Args:
            symbol: Contract symbol (e.g., "BTC-USDT"). If None, returns all contracts.
            
        Returns:
            Dict containing contract information or error details
        """
        url = f"{self.base_url}/linear-swap-api/v1/swap_contract_info"
        params = {}
        if symbol:
            params['contract_code'] = symbol
            
        try:
            request_info = f"GET {url}" + (f" with params: {params}" if params else "")
            self.log.debug(logger.TradingLogger.SYMBOL_METADATA, "Fetching contract info for %s", symbol or 'all symbols')
            self.log.debug(logger.TradingLogger.SYMBOL_METADATA, "Request: %s", request_info)
            
            async with self.session.get(url, params=params, timeout=10) as response:
                text = await response.text()
                data = orjson.loads(text)
                
                if response.status != 200:
                    self.log.error(
                        logger.TradingLogger.SYMBOL_METADATA,
                        f"HTTP {response.status}: {text}"
                    )
                    return {"error": f"HTTP {response.status}", "raw": text}
                    
                if data.get('status') == 'error':
                    self.log.error(
                        logger.TradingLogger.SYMBOL_METADATA,
                        f"API error: {data.get('err_msg', 'Unknown error')}"
                    )
                    return {"error": data.get('err_msg'), "raw": data}
                    
                return data
                
        except asyncio.TimeoutError:
            self.log.error(
                logger.TradingLogger.SYMBOL_METADATA,
                f"Timeout fetching contract info for {symbol}"
            )
            return {"error": "Request timeout"}
            
        except Exception as e:
            self.log.error(
                logger.TradingLogger.SYMBOL_METADATA,
                f"Error fetching contract info: {e}"
            )
            return {"error": str(e)}
            
    async def get_cross_available_level_rate(self, symbol: Optional[str] = None) -> Dict[str, Any]:
        """Get available leverage levels for cross margin trading.
        
        This is a private endpoint that requires authentication.
        
        Args:
            symbol: Contract symbol (e.g., "BTC-USDT"). If None, returns all contracts.
            
        Returns:
            Dict containing available leverage rates or error details
        """
        if not self.api_key or not self.api_secret:
            return {"error": "API credentials required for leverage information"}
            
        path = "/linear-swap-api/v1/swap_cross_available_level_rate"
        
        # Build request body for POST
        body = {}
        if symbol:
            body['contract_code'] = symbol
            
        try:
            self.log.debug(logger.TradingLogger.SYMBOL_METADATA, "Fetching leverage rates for %s", symbol or 'all symbols')
            
            # For POST requests, authentication params go in URL
            auth_params = self._generate_signature('POST', path, {})
            
            # Make authenticated request using POST
            url = f"{self.base_url}{path}"
            # Add auth params to URL for POST request
            url_with_auth = f"{url}?" + urlencode(auth_params)
            
            # POST with JSON body
            self.log.debug(logger.TradingLogger.SYMBOL_METADATA, "Request: POST %s with body: %s", url, body)
            async with self.session.post(url_with_auth, json=body, timeout=10) as response:
                text = await response.text()
                data = orjson.loads(text)
                self.log.debug(logger.TradingLogger.SYMBOL_METADATA, "Response: %s", data if response.status == 200 else text)
                
                if response.status != 200:
                    self.log.error(
                        logger.TradingLogger.SYMBOL_METADATA,
                        f"HTTP {response.status}: {text}"
                    )
                    return {"error": f"HTTP {response.status}", "raw": text}
                    
                if data.get('status') == 'error':
                    self.log.error(
                        logger.TradingLogger.SYMBOL_METADATA,
                        f"API error: {data.get('err_msg', 'Unknown error')}"
                    )
                    return {"error": data.get('err_msg'), "raw": data}
                    
                return data
                
        except asyncio.TimeoutError:
            self.log.error(
                logger.TradingLogger.SYMBOL_METADATA,
                f"Timeout fetching leverage rates for {symbol}"
            )
            return {"error": "Request timeout"}
            
        except Exception as e:
            self.log.error(
                logger.TradingLogger.SYMBOL_METADATA,
                f"Error fetching leverage rates: {e}"
            )
            return {"error": str(e)}