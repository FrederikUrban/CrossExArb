# API Credential Security

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-28  
**Last Updated:** 2025-07-28  
**Status:** Critical - Immediate Action Required

## Purpose
Document security concerns and best practices for API credential management in the V7 trading system.

### Step 2: Rotate Compromised Credentials
1. Log into HTX account
2. Generate new API credentials
3. Revoke old credentials immediately
4. Update environment with new credentials

### Step 3: Set Environment Variables
```bash
# Option 1: Export in shell (temporary)
export HTX_API_KEY="new-api-key-here"
export HTX_API_SECRET="new-api-secret-here"

# Option 2: Use .env file (DO NOT commit)
echo "HTX_API_KEY=new-api-key-here" >> .env
echo "HTX_API_SECRET=new-api-secret-here" >> .env

# Option 3: Systemd environment file
# /etc/v7-trading.env
HTX_API_KEY=new-api-key-here
HTX_API_SECRET=new-api-secret-here
```

## Best Practices Implementation

### 1. Environment-Based Configuration
```python
# config.py
import os
from typing import Optional

class Config:
    """Secure configuration management"""
    
    def __init__(self):
        self.api_key = self._get_required_env('HTX_API_KEY')
        self.api_secret = self._get_required_env('HTX_API_SECRET')
        
    def _get_required_env(self, key: str) -> str:
        """Get required environment variable"""
        value = os.environ.get(key)
        if not value:
            raise ValueError(f"Required environment variable {key} not set")
        return value
```

### 2. Secure Storage Options

#### AWS Secrets Manager (Recommended for AWS)
```python
import boto3
import json

def get_htx_credentials():
    client = boto3.client('secretsmanager')
    response = client.get_secret_value(SecretId='v7-trading/htx-api')
    secret = json.loads(response['SecretString'])
    return secret['api_key'], secret['api_secret']
```

#### HashiCorp Vault
```python
import hvac

def get_htx_credentials():
    client = hvac.Client(url='https://vault.example.com')
    response = client.secrets.kv.v2.read_secret_version(path='v7-trading/htx')
    return response['data']['data']['api_key'], response['data']['data']['api_secret']
```

### 3. Configuration File (Encrypted)
```python
# config_secure.py
import os
import json
from cryptography.fernet import Fernet

class SecureConfig:
    def __init__(self, key_file='config.key', config_file='config.enc'):
        self.key = self._load_or_generate_key(key_file)
        self.cipher = Fernet(self.key)
        self.config = self._load_config(config_file)
    
    def _load_config(self, config_file):
        if os.path.exists(config_file):
            with open(config_file, 'rb') as f:
                encrypted = f.read()
                decrypted = self.cipher.decrypt(encrypted)
                return json.loads(decrypted)
        return {}
```

## API Key Permissions

### Minimum Required Permissions
- **Trade**: Order placement and cancellation
- **Read**: Account balance and position queries

### Recommended Restrictions
- **IP Whitelist**: Restrict to production server IPs
- **No Withdrawal**: Disable withdrawal permissions
- **Limited Pairs**: Restrict to required trading pairs only

## Monitoring and Auditing

### 1. Access Logging
```python
# Log all API key usage
logger.info(f"API key accessed by process {os.getpid()} at {datetime.now()}")
```

### 2. Rotation Schedule
- Rotate API keys every 90 days minimum
- Immediate rotation on any suspected compromise
- Maintain rotation history

### 3. Alerts
- Set up alerts for unusual API activity
- Monitor for failed authentication attempts
- Track API rate limit approaches

## Development vs Production

### Development Environment
```bash
# .env.development (git-ignored)
HTX_API_KEY=testnet-key-only
HTX_API_SECRET=testnet-secret-only
HTX_API_URL=https://api-testnet.hbdm.com
```

### Production Environment
```bash
# Use secrets manager or vault
# Never store production credentials in files
```

## Emergency Procedures

### If Credentials Are Compromised
1. **Immediately revoke** API keys in HTX account
2. **Check account** for unauthorized trades
3. **Generate new** credentials
4. **Update** all systems with new credentials
5. **Review** access logs for breach timeline
6. **Audit** code for other security issues

### Prevention Checklist
- [ ] Remove hardcoded credentials from code
- [ ] Add .env to .gitignore
- [ ] Implement environment variable loading
- [ ] Set up secrets management system
- [ ] Create credential rotation schedule
- [ ] Enable API key restrictions
- [ ] Set up monitoring and alerts
- [ ] Document emergency procedures

## Code Migration Guide

### Immediate Fix (Environment Variables)
```python
import os

HTX_API_KEY = os.environ['HTX_API_KEY']
HTX_API_SECRET = os.environ['HTX_API_SECRET']
```

### Production Ready (Config Class)
```python
from config import SecureConfig

config = SecureConfig()
order_client = HTXOrderClient(
    api_key=config.api_key,
    api_secret=config.api_secret
)
```

## Related Documents
- [Architecture Overview](../architecture/overview.md) - Security considerations section
- [Setup Guide](../implementation/setup.md) - Environment configuration
- [HTX Order API](../api/htx-order-api.md) - Authentication details

---
*Part of the [V7 Project](../../ROOT_PROMPT.md)*

**⚠️ IMMEDIATE ACTION REQUIRED: Remove hardcoded credentials from source code**