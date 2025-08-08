#!/usr/bin/env python3
"""
Symbol metadata structures and parsing for HTX contract information.
"""

from collections import namedtuple
from typing import Dict, Any, Optional, List
import logger


# Lightweight structure for symbol metadata
SymbolMetadata = namedtuple('SymbolMetadata', [
    'symbol',           # Contract code (e.g., "BTC-USDT")
    'contract_size',    # Contract size per unit
    'price_tick',       # Minimum price increment
    'contract_type',    # swap, future, etc.
    'contract_status',  # 1=normal, 5-8=settling
    'available_leverages',  # List of available leverage levels
    'max_leverage',     # Maximum available leverage
    'quantity_precision',  # Decimal precision for quantity (Binance-specific, None for HTX)
])

# Structure for leverage information
LeverageInfo = namedtuple('LeverageInfo', [
    'symbol',               # Contract code
    'available_leverages',  # List of available leverage levels (e.g., [1, 2, 3, 5, 10, 20])
    'max_leverage',         # Maximum leverage available
])


def parse_contract_info(data: Dict[str, Any], symbol: Optional[str] = None, 
                       leverage_info: Optional[Dict[str, LeverageInfo]] = None) -> List[SymbolMetadata]:
    """Parse HTX contract info response into SymbolMetadata objects.
    
    Args:
        data: Raw response from HTX API
        symbol: If provided, filter for this symbol only
        leverage_info: Optional dict mapping symbols to LeverageInfo
        
    Returns:
        List of SymbolMetadata objects
    """
    log = logger.get_logger()
    
    if 'data' not in data:
        log.error(logger.TradingLogger.SYMBOL_METADATA, "No 'data' field in response")
        return []
        
    contracts = data['data']
    if not isinstance(contracts, list):
        contracts = [contracts]
        
    results = []
    for contract in contracts:
        try:
            # Extract fields with defaults
            contract_code = contract.get('contract_code', 'UNKNOWN')
            
            # Skip if filtering by symbol and doesn't match
            if symbol and contract_code != symbol:
                continue
                
            # Get leverage info if available
            lev_info = leverage_info.get(contract_code) if leverage_info else None
            available_leverages = lev_info.available_leverages if lev_info else [1]
            max_leverage = lev_info.max_leverage if lev_info else 1
                
            metadata = SymbolMetadata(
                symbol=contract_code,
                contract_size=float(contract.get('contract_size', 0)),
                price_tick=float(contract.get('price_tick', 0)),
                contract_type=contract.get('contract_type', 'unknown'),
                contract_status=int(contract.get('contract_status', 0)),
                available_leverages=available_leverages,
                max_leverage=max_leverage,
                quantity_precision=None  # HTX doesn't use decimal precision, uses integer contracts
            )
            results.append(metadata)
            
        except (KeyError, ValueError, TypeError) as e:
            log.error(
                logger.TradingLogger.SYMBOL_METADATA,
                f"Error parsing contract {contract.get('contract_code', 'UNKNOWN')}: {e}"
            )
            
    return results


def parse_leverage_info(data: Dict[str, Any]) -> Dict[str, LeverageInfo]:
    """Parse HTX leverage rate response into LeverageInfo objects.
    
    Args:
        data: Raw response from HTX leverage API
        
    Returns:
        Dict mapping symbol to LeverageInfo
    """
    log = logger.get_logger()
    
    if 'data' not in data:
        log.error(logger.TradingLogger.SYMBOL_METADATA, "No 'data' field in leverage response")
        return {}
        
    leverage_data = data['data']
    if not isinstance(leverage_data, list):
        leverage_data = [leverage_data]
        
    results = {}
    for item in leverage_data:
        try:
            symbol = item.get('contract_code', 'UNKNOWN')
            
            # Extract available leverages - field name matches endpoint name
            available_list = item.get('available_level_rate', '')
            if isinstance(available_list, str) and available_list:
                # Parse comma-separated string like "1,2,3,5,10,20"
                leverages = [int(x) for x in available_list.split(',') if x.strip()]
            elif isinstance(available_list, list):
                leverages = [int(x) for x in available_list]
            else:
                leverages = [1]
                
            max_leverage = max(leverages) if leverages else 1
            
            lev_info = LeverageInfo(
                symbol=symbol,
                available_leverages=leverages,
                max_leverage=max_leverage
            )
            results[symbol] = lev_info
            
        except (KeyError, ValueError, TypeError) as e:
            log.error(
                logger.TradingLogger.SYMBOL_METADATA,
                f"Error parsing leverage info for {item.get('contract_code', 'UNKNOWN')}: {e}"
            )
            
    return results


def print_all_contract_data(data: Dict[str, Any]) -> None:
    """Print all available fields from contract info response for debugging.
    
    Args:
        data: Raw response from HTX API
    """
    log = logger.get_logger()
    
    print("\n" + "="*80)
    print("HTX CONTRACT INFORMATION - ALL AVAILABLE DATA")
    print("="*80)
    
    if 'error' in data:
        print(f"ERROR: {data['error']}")
        if 'raw' in data:
            print(f"Raw response: {data['raw']}")
        return
        
    if 'data' not in data:
        print("No 'data' field in response")
        print(f"Full response: {data}")
        return
        
    contracts = data['data']
    if not isinstance(contracts, list):
        contracts = [contracts]
        
    for i, contract in enumerate(contracts):
        print(f"\n--- Contract {i+1} ---")
        
        # Sort keys for consistent output
        for key in sorted(contract.keys()):
            value = contract[key]
            print(f"  {key:.<30} {value}")
            
    print("\n" + "="*80)
    
    # Also log summary
    log.debug(
        logger.TradingLogger.SYMBOL_METADATA,
        f"Retrieved data for {len(contracts)} contracts"
    )


def print_symbol_metadata(metadata_list: List[SymbolMetadata]) -> None:
    """Print parsed symbol metadata in a formatted table.
    
    Args:
        metadata_list: List of SymbolMetadata objects
    """
    if not metadata_list:
        print("\nNo symbol metadata available")
        return
        
    print("\n" + "="*100)
    print("PARSED SYMBOL METADATA")
    print("="*100)
    print(f"{'Symbol':<15} {'Size':<12} {'Tick':<10} {'Type':<10} {'Status':<10} {'Max Lev':<10} {'Available Leverages':<30}")
    print("-"*100)
    
    for meta in metadata_list:
        status_str = "NORMAL" if meta.contract_status == 1 else f"SETTLING({meta.contract_status})"
        leverages_str = ','.join(map(str, meta.available_leverages)) if meta.available_leverages else 'N/A'
        print(f"{meta.symbol:<15} {meta.contract_size:<12.6f} {meta.price_tick:<10.6f} "
              f"{meta.contract_type:<10} {status_str:<10} {meta.max_leverage:<10} {leverages_str:<30}")
              
    print("="*100)


def print_leverage_data(data: Dict[str, Any]) -> None:
    """Print all available fields from leverage rate response for debugging.
    
    Args:
        data: Raw response from HTX leverage API
    """
    log = logger.get_logger()
    
    print("\n" + "="*80)
    print("HTX LEVERAGE INFORMATION - ALL AVAILABLE DATA")
    print("="*80)
    
    if 'error' in data:
        print(f"ERROR: {data['error']}")
        if 'raw' in data:
            print(f"Raw response: {data['raw']}")
        return
        
    if 'data' not in data:
        print("No 'data' field in response")
        print(f"Full response: {data}")
        return
        
    leverage_data = data['data']
    if not isinstance(leverage_data, list):
        leverage_data = [leverage_data]
        
    for i, item in enumerate(leverage_data):
        print(f"\n--- Contract {i+1} ---")
        
        # Sort keys for consistent output
        for key in sorted(item.keys()):
            value = item[key]
            print(f"  {key:.<35} {value}")
            
    print("\n" + "="*80)
    
    # Also log summary
    log.debug(
        logger.TradingLogger.SYMBOL_METADATA,
        f"Retrieved leverage data for {len(leverage_data)} contracts"
    )


# ==================== BINANCE PARSING FUNCTIONS ====================

def parse_binance_symbol_info(symbol_info: Dict[str, Any]) -> Optional[SymbolMetadata]:
    """Parse Binance symbol info into SymbolMetadata object.
    
    Args:
        symbol_info: Combined exchange info and leverage data for a symbol
        
    Returns:
        SymbolMetadata object or None if parsing fails
    """
    log = logger.get_logger()
    
    try:
        # Convert symbol format: BTCUSDT -> BTC-USDT
        symbol = symbol_info.get('symbol', '')
        base_asset = symbol_info.get('baseAsset', '')
        quote_asset = symbol_info.get('quoteAsset', '')
        if base_asset and quote_asset:
            formatted_symbol = f"{base_asset}-{quote_asset}"
        else:
            formatted_symbol = symbol
            
        # Extract price tick from filters
        price_tick = 0.0
        filters = symbol_info.get('filters', [])
        for f in filters:
            if f.get('filterType') == 'PRICE_FILTER':
                price_tick = float(f.get('tickSize', 0))
                break
                
        # If no tick size in filters, calculate from precision
        if price_tick == 0:
            price_precision = symbol_info.get('pricePrecision', 2)
            price_tick = 10 ** (-price_precision)
            
        # Extract available leverages
        available_leverages = [1]  # Default
        max_leverage = 1
        
        if 'leverageBrackets' in symbol_info:
            # Extract unique leverage values from brackets
            leverage_set = set()
            for bracket in symbol_info['leverageBrackets']:
                leverage = bracket.get('initialLeverage', 1)
                leverage_set.add(leverage)
                
            if leverage_set:
                available_leverages = sorted(list(leverage_set))
                max_leverage = max(available_leverages)
        elif 'maxLeverage' in symbol_info:
            # Use max leverage if provided directly
            max_leverage = symbol_info['maxLeverage']
            # Generate common leverage values up to max
            common_leverages = [1, 2, 3, 5, 10, 20, 25, 30, 50, 75, 100, 125]
            available_leverages = [l for l in common_leverages if l <= max_leverage]
        else:
            # No leverage information available without authentication
            log.error(
                logger.TradingLogger.SYMBOL_METADATA,
                f"No leverage information available for {symbol}. Authentication required for Binance leverage data."
            )
            return None  # Return None to indicate failure
            
        # Map status
        status_map = {
            'TRADING': 1,  # Normal
            'PRE_DELIVERING': 5,  # Settling
            'DELIVERING': 6,
            'DELIVERED': 7,
            'PRE_SETTLE': 5,
            'SETTLING': 6,
            'CLOSE': 8
        }
        status = status_map.get(symbol_info.get('status', 'TRADING'), 1)
        
        metadata = SymbolMetadata(
            symbol=formatted_symbol,
            contract_size=float(symbol_info.get('contractSize', 1)),
            price_tick=price_tick,
            contract_type=symbol_info.get('contractType', 'PERPETUAL').lower(),
            contract_status=status,
            available_leverages=available_leverages,
            max_leverage=max_leverage,
            quantity_precision=symbol_info.get('quantityPrecision', 3)  # Binance quantity decimal precision
        )
        
        return metadata
        
    except (KeyError, ValueError, TypeError) as e:
        log.error(
            logger.TradingLogger.SYMBOL_METADATA,
            f"Error parsing Binance symbol {symbol_info.get('symbol', 'UNKNOWN')}: {e}"
        )
        return None
        

def print_binance_symbol_data(symbol_info: Dict[str, Any]) -> None:
    """Print all available fields from Binance symbol info for debugging.
    
    Args:
        symbol_info: Combined exchange info and leverage data
    """
    print("\n" + "="*80)
    print("BINANCE SYMBOL INFORMATION - ALL AVAILABLE DATA")
    print("="*80)
    
    # Basic info
    print("\n--- Basic Information ---")
    basic_fields = ['symbol', 'status', 'contractType', 'contractSize', 
                    'pricePrecision', 'quantityPrecision', 'baseAsset', 'quoteAsset']
    for field in basic_fields:
        if field in symbol_info:
            print(f"  {field:.<30} {symbol_info[field]}")
            
    # Filters
    if 'filters' in symbol_info:
        print("\n--- Filters ---")
        for f in symbol_info['filters']:
            print(f"  Filter: {f.get('filterType', 'UNKNOWN')}")
            for k, v in f.items():
                if k != 'filterType':
                    print(f"    {k:.<25} {v}")
                    
    # Leverage brackets
    if 'leverageBrackets' in symbol_info:
        print("\n--- Leverage Brackets ---")
        for i, bracket in enumerate(symbol_info['leverageBrackets']):
            print(f"  Bracket {i+1}:")
            for k, v in bracket.items():
                print(f"    {k:.<25} {v}")
                
    # Max leverage
    if 'maxLeverage' in symbol_info:
        print(f"\n  maxLeverage:................. {symbol_info['maxLeverage']}")
        
    print("\n" + "="*80)