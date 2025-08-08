#!/usr/bin/env python3
"""
High-performance logging module for V7 trading infrastructure.

Features:
- In-memory ring buffer with async batched writes
- Component-based hierarchical logging
- Runtime log level filtering
- Thread-safe without blocking critical paths
- File rotation with size limits (100MB per file, max 10 files)
"""

import atexit
import enum
import os
import sys
import threading
import time
from collections import deque
from datetime import datetime
from typing import Optional, Any


class LogLevel(enum.IntEnum):
    """Log levels ordered by severity"""
    DEBUG = 10
    INFO = 20
    WARNING = 30
    ERROR = 40
    CRITICAL = 50


class LogEntry:
    """Lightweight log entry structure"""
    __slots__ = ('timestamp', 'level', 'component', 'message')
    
    def __init__(self, timestamp: float, level: LogLevel, component: str, message: str):
        self.timestamp = timestamp
        self.level = level
        self.component = component
        self.message = message
    
    def format(self) -> str:
        """Format log entry as string"""
        dt = datetime.fromtimestamp(self.timestamp)
        timestamp_str = dt.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]  # Millisecond precision
        level_name = self.level.name.ljust(8)
        component_str = f"[{self.component}]".ljust(20)
        return f"{timestamp_str} {level_name} {component_str} {self.message}"


class TradingLogger:
    """
    High-performance logger with in-memory buffering and async writes.
    
    Uses a ring buffer to minimize allocation overhead and provides
    non-blocking logging for latency-sensitive trading operations.
    """
    
    # Component names for different subsystems
    FEED_HANDLER = "FEED_HANDLER"
    SYMBOL_METADATA = "SYMBOL_METADATA"
    ORDER_ENGINE = "ORDER_ENGINE"
    # Future components (to be implemented):
    # SMART_ROUTER = "SMART_ROUTER"
    # RISK_CHECK = "RISK_CHECK"
    # EXEC_GATEWAY = "EXEC_GATEWAY"
    
    def __init__(self, 
                 filename: str = "trading.log",
                 buffer_size: int = 10000,
                 batch_size: int = 1000,
                 flush_interval: float = 0.1,
                 min_level: LogLevel = LogLevel.DEBUG,
                 max_file_size: int = 100 * 1024 * 1024,  # 100MB
                 max_files: int = 10):
        """
        Initialize the trading logger.
        
        Args:
            filename: Output log file path
            buffer_size: Size of in-memory ring buffer
            batch_size: Number of entries to write in each batch
            flush_interval: Maximum time between flushes (seconds)
            min_level: Minimum log level to process
            max_file_size: Maximum size of each log file in bytes (default 100MB)
            max_files: Maximum number of rotated log files to keep (default 10)
        """
        self.filename = filename
        self.buffer_size = buffer_size
        self.batch_size = batch_size
        self.flush_interval = flush_interval
        self.min_level = min_level
        self.max_file_size = max_file_size
        self.max_files = max_files
        
        # Ring buffer for log entries
        self.buffer = deque(maxlen=buffer_size)
        self.buffer_lock = threading.Lock()
        
        # Stats for monitoring
        self.dropped_count = 0
        self.write_count = 0
        
        # File rotation state
        self.current_file_size = 0
        self.file_lock = threading.Lock()
        
        # Initialize current file size if file exists
        if os.path.exists(self.filename):
            self.current_file_size = os.path.getsize(self.filename)
        
        # Writer thread
        self.running = True
        self.writer_thread = threading.Thread(target=self._writer_loop, daemon=True)
        self.writer_thread.start()
        
        # Register cleanup
        atexit.register(self.shutdown)
    
    def _rotate_logs(self):
        """Rotate log files when size limit is reached"""
        with self.file_lock:
            # Close current file will be handled by caller
            
            # Remove oldest file if we're at max
            oldest_file = f"{self.filename}.{self.max_files}"
            if os.path.exists(oldest_file):
                os.remove(oldest_file)
            
            # Rotate existing files
            for i in range(self.max_files - 1, 0, -1):
                old_name = f"{self.filename}.{i}"
                new_name = f"{self.filename}.{i + 1}"
                if os.path.exists(old_name):
                    os.rename(old_name, new_name)
            
            # Move current file to .1
            if os.path.exists(self.filename):
                os.rename(self.filename, f"{self.filename}.1")
            
            # Reset file size counter
            self.current_file_size = 0
        
    def _writer_loop(self):
        """Background thread that writes buffered logs to disk"""
        file_handle = None
        try:
            file_handle = open(self.filename, 'a', buffering=8192)  # 8KB buffer
            last_flush = time.time()
            
            while self.running:
                current_time = time.time()
                
                # Collect entries to write
                entries_to_write = []
                
                with self.buffer_lock:
                    # Take up to batch_size entries
                    while self.buffer and len(entries_to_write) < self.batch_size:
                        entries_to_write.append(self.buffer.popleft())
                
                # Write if we have entries or timeout reached
                if entries_to_write or (current_time - last_flush) > self.flush_interval:
                    if entries_to_write:
                        # Calculate size of data to write
                        data_to_write = []
                        for entry in entries_to_write:
                            line = entry.format() + '\n'
                            data_to_write.append(line)
                        
                        total_size = sum(len(line.encode('utf-8')) for line in data_to_write)
                        
                        # Check if rotation needed
                        if self.current_file_size + total_size > self.max_file_size:
                            file_handle.close()
                            self._rotate_logs()
                            file_handle = open(self.filename, 'a', buffering=8192)
                        
                        # Batch write
                        for line in data_to_write:
                            file_handle.write(line)
                        
                        self.current_file_size += total_size
                        self.write_count += len(entries_to_write)
                    
                    file_handle.flush()
                    last_flush = current_time
                
                # Small sleep to prevent CPU spinning
                time.sleep(0.01)
                
        except Exception as e:
            sys.stderr.write(f"Logger writer thread error: {e}\n")
        finally:
            if file_handle:
                # Final flush
                with self.buffer_lock:
                    remaining = list(self.buffer)
                
                for entry in remaining:
                    file_handle.write(entry.format() + '\n')
                
                file_handle.close()
    
    def log(self, level: LogLevel, component: str, message: str, *args: Any):
        """
        Log a message if it meets the minimum level requirement.
        
        This method is designed to be non-blocking and will drop messages
        if the buffer is full rather than block the caller.
        
        Args:
            level: Log level
            component: Component/subsystem name
            message: Log message (can be format string)
            *args: Format arguments
        """
        if level < self.min_level:
            return
        
        # Format message if args provided
        if args:
            try:
                message = message % args
            except Exception:
                message = f"{message} (format error: {args})"
        
        # Create entry
        entry = LogEntry(
            timestamp=time.time(),
            level=level,
            component=component,
            message=message
        )
        
        # Try to add to buffer (non-blocking)
        acquired = self.buffer_lock.acquire(blocking=False)
        if acquired:
            try:
                if len(self.buffer) >= self.buffer_size:
                    # Buffer full, drop oldest
                    self.dropped_count += 1
                self.buffer.append(entry)
            finally:
                self.buffer_lock.release()
        else:
            # Could not acquire lock immediately, drop message
            self.dropped_count += 1
    
    def debug(self, component: str, message: str, *args: Any):
        """Log debug message"""
        self.log(LogLevel.DEBUG, component, message, *args)
    
    def info(self, component: str, message: str, *args: Any):
        """Log info message"""
        self.log(LogLevel.INFO, component, message, *args)
    
    def warning(self, component: str, message: str, *args: Any):
        """Log warning message"""
        self.log(LogLevel.WARNING, component, message, *args)
    
    def error(self, component: str, message: str, *args: Any):
        """Log error message"""
        self.log(LogLevel.ERROR, component, message, *args)
    
    def critical(self, component: str, message: str, *args: Any):
        """Log critical message"""
        self.log(LogLevel.CRITICAL, component, message, *args)
    
    def set_min_level(self, level: LogLevel):
        """Update minimum log level at runtime"""
        self.min_level = level
    
    def get_stats(self) -> dict:
        """Get logger statistics"""
        with self.buffer_lock:
            buffer_size = len(self.buffer)
        
        return {
            'buffer_size': buffer_size,
            'dropped_count': self.dropped_count,
            'write_count': self.write_count,
            'min_level': self.min_level.name,
            'current_file_size': self.current_file_size,
            'max_file_size': self.max_file_size,
            'max_files': self.max_files
        }
    
    def shutdown(self):
        """Gracefully shutdown the logger"""
        self.running = False
        if self.writer_thread.is_alive():
            self.writer_thread.join(timeout=2.0)


# Global logger instance
_logger: Optional[TradingLogger] = None


def get_logger() -> TradingLogger:
    """Get or create the global logger instance"""
    global _logger
    if _logger is None:
        _logger = TradingLogger()
    return _logger


def init_logger(**kwargs) -> TradingLogger:
    """Initialize the global logger with custom settings"""
    global _logger
    _logger = TradingLogger(**kwargs)
    return _logger


# Convenience functions for direct logging
def debug(component: str, message: str, *args: Any):
    """Log debug message"""
    get_logger().debug(component, message, *args)


def info(component: str, message: str, *args: Any):
    """Log info message"""
    get_logger().info(component, message, *args)


def warning(component: str, message: str, *args: Any):
    """Log warning message"""
    get_logger().warning(component, message, *args)


def error(component: str, message: str, *args: Any):
    """Log error message"""
    get_logger().error(component, message, *args)


def critical(component: str, message: str, *args: Any):
    """Log critical message"""
    get_logger().critical(component, message, *args)