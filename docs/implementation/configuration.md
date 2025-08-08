# Configuration Management

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-28  
**Last Updated:** 2025-07-28  
**Status:** Planned - Current Implementation Uses Hardcoded Values

## Purpose
Document the configuration management approach for V7 trading system, including current state and planned improvements.

## Current State (Hardcoded)

All configuration is currently hardcoded in `main.py`:

```python

# Trading Parameters
POSITION_SIZE = 10            # Contracts per position
POSITION_HOLD_TIME = 10       # Seconds to hold positions
TRADING_CYCLE_INTERVAL = 3600 # Seconds between cycles (1 hour)

# Endpoints (Hardcoded in classes)
MARKET_DATA_URL = "wss://api.hbdm.vn/linear-swap-ws"
ORDER_API_URL = "wss://api.hbdm.vn/linear-swap-trade"
REST_API_URL = "https://api.hbdm.com"
```

## Planned Configuration System

### 1. Environment Variables (Immediate Priority)

```python
# config.py
import os
from dataclasses import dataclass
from typing import Optional

@dataclass
class TradingConfig:
    """Trading system configuration"""
    # API Credentials
    api_key: str
    api_secret: str
    
    # Trading Parameters
    position_size: int = 10
    position_hold_time: int = 10
    trading_cycle_interval: int = 3600
    
    # Endpoints
    market_data_url: str = "wss://api.hbdm.vn/linear-swap-ws"
    order_api_url: str = "wss://api.hbdm.vn/linear-swap-trade"
    rest_api_url: str = "https://api.hbdm.com"
    
    # Risk Parameters
    max_position_size: int = 100
    max_leverage: int = 125
    stop_loss_percent: float = 5.0
    
    @classmethod
    def from_env(cls) -> 'TradingConfig':
        """Load configuration from environment variables"""
        return cls(
            api_key=os.environ['HTX_API_KEY'],
            api_secret=os.environ['HTX_API_SECRET'],
            position_size=int(os.environ.get('POSITION_SIZE', '10')),
            position_hold_time=int(os.environ.get('POSITION_HOLD_TIME', '10')),
            trading_cycle_interval=int(os.environ.get('TRADING_CYCLE_INTERVAL', '3600'))
        )
```

### 2. Configuration File Support

```yaml
# config.yaml
trading:
  position_size: 10
  position_hold_time: 10
  trading_cycle_interval: 3600
  max_leverage: 125

endpoints:
  market_data: "wss://api.hbdm.vn/linear-swap-ws"
  order_api: "wss://api.hbdm.vn/linear-swap-trade"
  rest_api: "https://api.hbdm.com"

risk:
  max_position_size: 100
  stop_loss_percent: 5.0
  max_daily_trades: 24

logging:
  level: "INFO"
  file_size_mb: 100
  max_files: 10
  components:
    - FEED_HANDLER
    - ORDER_ENGINE
    - SYMBOL_METADATA
```

### 3. Configuration Loading

```python
# config_loader.py
import yaml
import os
from typing import Dict, Any

class ConfigLoader:
    """Load configuration from multiple sources"""
    
    def __init__(self, config_file: Optional[str] = None):
        self.config = {}
        
        # Load from file if provided
        if config_file and os.path.exists(config_file):
            self.config = self._load_yaml(config_file)
        
        # Override with environment variables
        self._load_env_overrides()
        
    def _load_yaml(self, file_path: str) -> Dict[str, Any]:
        """Load YAML configuration file"""
        with open(file_path, 'r') as f:
            return yaml.safe_load(f)
    
    def _load_env_overrides(self):
        """Override config with environment variables"""
        # Map of env var to config path
        env_mappings = {
            'HTX_API_KEY': 'api.key',
            'HTX_API_SECRET': 'api.secret',
            'POSITION_SIZE': 'trading.position_size',
            'MAX_LEVERAGE': 'trading.max_leverage',
        }
        
        for env_var, config_path in env_mappings.items():
            if env_var in os.environ:
                self._set_nested(config_path, os.environ[env_var])
```

## Configuration Hierarchy

1. **Default Values** (in code)
2. **Configuration File** (overrides defaults)
3. **Environment Variables** (overrides config file)
4. **Command Line Arguments** (overrides environment)

## Usage Examples

### Development Configuration

```bash
# .env.development
HTX_API_KEY=testnet-api-key
HTX_API_SECRET=testnet-api-secret
POSITION_SIZE=1
TRADING_CYCLE_INTERVAL=300  # 5 minutes for testing
LOG_LEVEL=DEBUG
```

### Production Configuration

```bash
# Use environment variables or secrets manager
export HTX_API_KEY=$(aws secretsmanager get-secret-value --secret-id v7/htx/api-key --query SecretString --output text)
export HTX_API_SECRET=$(aws secretsmanager get-secret-value --secret-id v7/htx/api-secret --query SecretString --output text)
export POSITION_SIZE=10
export MAX_LEVERAGE=20
export TRADING_CYCLE_INTERVAL=3600
```

### Per-Symbol Configuration

```yaml
# symbol_config.yaml
symbols:
  BTC-USDT:
    position_size: 10
    max_leverage: 125
    stop_loss_percent: 3.0
  
  ETH-USDT:
    position_size: 50
    max_leverage: 100
    stop_loss_percent: 5.0
  
  M-USDT:
    position_size: 1000
    max_leverage: 20
    stop_loss_percent: 10.0
```

## Configuration Validation

```python
# config_validator.py
from typing import Dict, Any

class ConfigValidator:
    """Validate configuration values"""
    
    def validate(self, config: Dict[str, Any]) -> None:
        """Validate all configuration values"""
        # Trading parameters
        assert 1 <= config['position_size'] <= 10000, "Invalid position size"
        assert 1 <= config['position_hold_time'] <= 86400, "Invalid hold time"
        assert 60 <= config['trading_cycle_interval'] <= 86400, "Invalid cycle interval"
        
        # Risk parameters
        assert 1 <= config['max_leverage'] <= 125, "Invalid leverage"
        assert 0.1 <= config['stop_loss_percent'] <= 50.0, "Invalid stop loss"
        
        # API credentials
        assert config['api_key'], "API key required"
        assert config['api_secret'], "API secret required"
```

## Runtime Configuration Updates

```python
# config_manager.py
class ConfigManager:
    """Manage runtime configuration changes"""
    
    def __init__(self, initial_config: TradingConfig):
        self.config = initial_config
        self.update_callbacks = []
    
    def update_parameter(self, param: str, value: Any):
        """Update configuration parameter at runtime"""
        old_value = getattr(self.config, param)
        setattr(self.config, param, value)
        
        # Notify listeners
        for callback in self.update_callbacks:
            callback(param, old_value, value)
    
    def register_update_callback(self, callback):
        """Register callback for configuration changes"""
        self.update_callbacks.append(callback)
```

## Migration Path

### Phase 1: Environment Variables (Immediate)
1. Replace hardcoded credentials with env vars
2. Add basic parameter overrides
3. Update documentation

### Phase 2: Configuration Files
1. Implement YAML configuration
2. Add configuration validation
3. Support multiple environments

### Phase 3: Dynamic Configuration
1. Runtime parameter updates
2. Per-symbol configuration
3. Strategy-specific settings

### Phase 4: Advanced Features
1. Configuration versioning
2. Audit trail for changes
3. Web UI for configuration

## Security Considerations

1. **Never commit credentials** to version control
2. **Use secrets managers** for production
3. **Encrypt configuration files** containing sensitive data
4. **Audit configuration access** and changes
5. **Validate all inputs** to prevent injection

## Testing Configuration

```python
# test_config.py
def test_config_loading():
    """Test configuration loading from various sources"""
    # Set test environment
    os.environ['HTX_API_KEY'] = 'test-key'
    os.environ['POSITION_SIZE'] = '5'
    
    # Load config
    config = TradingConfig.from_env()
    
    # Verify
    assert config.api_key == 'test-key'
    assert config.position_size == 5
    assert config.position_hold_time == 10  # Default
```

## Related Documents
- [API Security](../security/api-credentials.md) - Secure credential management
- [Architecture Overview](../architecture/overview.md) - System design
- [Trading Cycle](trading-cycle.md) - Parameter usage
- [Setup Guide](setup.md) - Environment configuration

---
*Part of the [V7 Project](../../ROOT_PROMPT.md)*