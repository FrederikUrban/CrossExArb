#!/usr/bin/env python3
"""
Value-based trading quantity calculator for HTX and Binance.

This module provides calculations to determine the appropriate quantity
to trade on each exchange given a target USDT value.
"""

from typing import Optional, Tuple
import logger
from logger import TradingLogger


class ValueBasedCalculator:
    """Calculate contract quantities based on target USDT value.
    
    Key differences between exchanges:
    - HTX: Uses contract_size (e.g., 10 contracts = 10 * contract_size * price USDT)
    - Binance: Direct quantity (e.g., 0.1 BTC = 0.1 * price USDT)
    """
    
    def __init__(self, target_value_usdt: float):
        """Initialize calculator with target value in USDT.
        
        Args:
            target_value_usdt: The desired value to trade in USDT
        """
        self.target_value_usdt = target_value_usdt
        self.log = logger.get_logger()
        
    def calculate_htx_quantity(self, price: float, contract_size: float) -> int:
        """Calculate HTX contract quantity for target USDT value.
        
        HTX Formula: 
        - USDT value = quantity * contract_size * price
        - Therefore: quantity = target_value / (price * contract_size)
        
        Args:
            price: Current market price in USDT
            contract_size: Contract size from symbol metadata
            
        Returns:
            Integer number of contracts (minimum 1)
        """
        if price <= 0 or contract_size <= 0:
            self.log.error(TradingLogger.ORDER_ENGINE, 
                          f"Invalid price ({price}) or contract_size ({contract_size})")
            return 1
            
        # Calculate exact quantity needed
        exact_quantity = self.target_value_usdt / (price * contract_size)
        
        # Round to nearest integer (HTX requires integer contracts)
        quantity = max(1, int(round(exact_quantity)))
        
        # Calculate actual value for logging
        actual_value = quantity * contract_size * price
        
        self.log.info(TradingLogger.ORDER_ENGINE,
                     f"HTX calculation: target={self.target_value_usdt} USDT, "
                     f"price={price}, contract_size={contract_size}, "
                     f"quantity={quantity} contracts, actual_value={actual_value:.2f} USDT")
        
        return quantity
        
    def calculate_binance_quantity(self, price: float, precision: int = 3) -> float:
        """Calculate Binance quantity for target USDT value.
        
        Binance Formula:
        - USDT value = quantity * price
        - Therefore: quantity = target_value / price
        
        Args:
            price: Current market price in USDT
            precision: Decimal precision for quantity (default 3)
            
        Returns:
            Float quantity rounded to precision
        """
        if price <= 0:
            self.log.error(TradingLogger.ORDER_ENGINE, f"Invalid price ({price})")
            return 0.001  # Minimum typical quantity
            
        # Calculate exact quantity needed
        exact_quantity = self.target_value_usdt / price
        
        # Round to specified precision
        quantity = round(exact_quantity, precision)
        
        # Ensure minimum quantity (exchange-specific, using typical minimum)
        min_quantity = 10 ** (-precision)
        quantity = max(min_quantity, quantity)
        
        # Calculate actual value for logging
        actual_value = quantity * price
        
        self.log.info(TradingLogger.ORDER_ENGINE,
                     f"Binance calculation: target={self.target_value_usdt} USDT, "
                     f"price={price}, quantity={quantity:.{precision}f}, "
                     f"actual_value={actual_value:.2f} USDT")
        
        return quantity
        
    def calculate_matching_quantities(self, price: float, htx_contract_size: float,
                                    binance_precision: int = 3) -> Tuple[int, float, float]:
        """Calculate quantities for both exchanges that result in same USDT value.
        
        This method ensures both exchanges trade the exact same USDT value
        by calculating HTX quantity first, then matching Binance to that value.
        
        Args:
            price: Current market price in USDT
            htx_contract_size: HTX contract size from metadata
            binance_precision: Decimal precision for Binance quantity
            
        Returns:
            Tuple of (htx_quantity, binance_quantity, actual_usdt_value)
        """
        # Calculate HTX quantity (integer contracts)
        htx_quantity = self.calculate_htx_quantity(price, htx_contract_size)
        
        # Calculate actual USDT value for HTX
        htx_value = htx_quantity * htx_contract_size * price
        
        # Calculate Binance quantity to match HTX value exactly
        binance_quantity = htx_value / price
        binance_quantity = round(binance_quantity, binance_precision)
        
        # Final actual value (using Binance for precision)
        actual_value = binance_quantity * price
        
        self.log.info(TradingLogger.ORDER_ENGINE,
                     f"Matched quantities: HTX={htx_quantity} contracts, "
                     f"Binance={binance_quantity:.{binance_precision}f}, "
                     f"value={actual_value:.2f} USDT")
        
        return htx_quantity, binance_quantity, actual_value
        
    def get_actual_value(self, quantity: float, price: float, 
                        contract_size: float = 1.0) -> float:
        """Calculate actual USDT value for given quantity.
        
        Args:
            quantity: Number of contracts (HTX) or direct quantity (Binance)
            price: Current market price
            contract_size: Contract size (1.0 for Binance)
            
        Returns:
            Actual USDT value
        """
        return quantity * price * contract_size