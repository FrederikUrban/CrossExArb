# V7 Project Root Prompt

## Project Overview
**Project Name:** V7  
**Created:** 2025-07-25  
**Purpose:** High-performance, low-latency trading infrastructure for cryptocurrency markets

## Core Principles
- Modular document structure with clear linking
- All sub-documents reference back to this root prompt
- Consistent naming and organization conventions
- Version control and change tracking

## Document Structure

### 1. Architecture Documents
- [x] `/docs/architecture/overview.md` - System architecture overview (Updated: Integrated trading system)
- [x] `/docs/architecture/logging.md` - Logging architecture and guidelines
- [ ] `/docs/architecture/components.md` - Component descriptions
- [ ] `/docs/architecture/data-flow.md` - Data flow diagrams

### 2. Implementation Documents
- [x] `/docs/implementation/setup.md` - Setup instructions (Updated: Full trading system)
- [x] `/docs/implementation/configuration.md` - Configuration guide (NEW)
- [x] `/docs/implementation/spread-execution.md` - Spread-based arbitrage execution (NEW)
- [x] `/docs/implementation/symbol-metadata.md` - Symbol metadata integration (NEW)
- [x] `/docs/implementation/error-handling.md` - HTX order error handling and system shutdown (NEW)
- [x] `/docs/implementation/websocket-stability-fixes.md` - WebSocket connection stability improvements (NEW)
- [x] `/docs/implementation/price-logging-precision.md` - Price logging with full decimal precision (NEW)
- [x] `/docs/implementation/htx-orderbook.md` - High-performance order book with dual-stream synchronization (NEW)
- [ ] `/docs/implementation/deployment.md` - Deployment procedures

### 3. API Documentation
- [x] `/docs/api/htx-websocket.md` - HTX WebSocket API integration
- [x] `/docs/api/htx-order-api.md` - HTX Order API documentation (Updated: Limit orders with one-tick-better pricing)
- [x] `/docs/api/binance-websocket.md` - Binance WebSocket API integration (NEW)
- [x] `/docs/api/binance-order-api.md` - Binance WebSocket order execution (Updated: Spread execution)
- [ ] `/docs/api/htx-rest-api.md` - HTX REST API documentation
- [ ] `/docs/api/schemas.md` - Data schemas
- [ ] `/docs/api/examples.md` - Usage examples

### 4. Development Guides
- [x] `/docs/dev/iteration-process.md` - Iterative development workflow
- [ ] `/docs/dev/contributing.md` - Contribution guidelines
- [ ] `/docs/dev/coding-standards.md` - Coding standards
- [ ] `/docs/dev/testing.md` - Testing procedures

### 5. Project Management
- [x] `/docs/project/iterations/iteration-01.md` - HTX Feed Handler Implementation
- [x] `/docs/project/iterations/iteration-02.md` - High-Performance Logger Implementation
- [x] `/docs/project/iterations/iteration-03.md` - HTX Endpoint Optimization for AWS
- [x] `/docs/project/iterations/iteration-04.md` - HTX Symbol Metadata Implementation
- [x] `/docs/project/iterations/iteration-05.md` - HTX WebSocket Order Execution
- [x] `/docs/project/iterations/iteration-07.md` - Binance BBO Stream Integration (NEW)
- [x] `/docs/project/iterations/iteration-08.md` - Value-Based Trading Calculations (NEW)
- [x] `/docs/project/iterations/iteration-09.md` - Dynamic Quantity Implementation (NEW)
- [x] `/docs/project/iterations/iteration-10.md` - Binance Order Execution Implementation
- [x] `/docs/project/iterations/iteration-11.md` - WebSocket Connection Stability Fixes
- [x] `/docs/project/iterations/iteration-12.md` - HTX Limit Order Implementation (NEW)
- [x] `/docs/project/iterations/iteration-13.md` - Quantity Validation Implementation (NEW)
- [x] `/docs/project/iterations/iteration-14.md` - Feed Handler Variable Reference Fixes (NEW)
- [x] `/docs/project/iterations/iteration-15.md` - High-Performance In-Memory Order Book Implementation (NEW)
- [x] `/docs/project/iterations/iteration-16.md` - HTX Raw Stream Parser Order Book Enhancement (NEW)
- [ ] `/docs/project/roadmap.md` - Project roadmap
- [ ] `/docs/project/changelog.md` - Change log
- [ ] `/docs/project/decisions.md` - Architectural decision records

### 6. Performance Optimization
- [x] `/docs/optimization/order-executor-latency-optimization.md` - Order execution latency analysis and optimization plan

### 7. Security Documentation (NEW)
- [x] `/docs/security/api-credentials.md` - API credential security (CRITICAL)

## Quick Links
- **Latest Update:** HTX raw stream parser enhanced with 5-level order book
- **Implementation:** 
  - [main.py](/main.py) - Integrated trading system with HTX + Binance feed handlers, order client, and trading cycle
  - [htx_orderbook.py](/htx_orderbook.py) - Lock-free order book with incremental updates and trade validation
  - [htx_stream_test.py](/htx_stream_test.py) - Order book testing client with performance metrics
  - [htx_raw_stream_parser.py](/htx_raw_stream_parser.py) - Raw stream parser with 5-level order book (UPDATED)
  - [binance_feed_handler.py](/binance_feed_handler.py) - Binance BBO WebSocket feed handler with price tracking
  - [value_calculator.py](/value_calculator.py) - Value-based quantity calculations
  - [logger.py](/logger.py) - High-performance logger
  - [htx_order_client.py](/htx_order_client.py) - Standalone order client (duplicate of main.py implementation)
  - [htx_rest_client.py](/htx_rest_client.py) - Symbol metadata REST client
  - [symbol_metadata.py](/symbol_metadata.py) - Symbol data structures
- **Setup Guide:** [Installation & Usage](/docs/implementation/setup.md) - Updated for dual exchange feeds
- **Architecture:** [System Overview](/docs/architecture/overview.md) - Updated with multi-exchange support
- **Performance:** [Order Executor Optimization](/docs/optimization/order-executor-latency-optimization.md) - 85% latency reduction plan
- **Error Handling:** [HTX Order Error Handling](/docs/implementation/error-handling.md) - Fail-fast system shutdown
- **CRITICAL:** [API Security](/docs/security/api-credentials.md) - Immediate action required

## Document Template
All sub-documents should include this header:
```markdown
# [Document Title]

**Parent:** [ROOT_PROMPT.md](../ROOT_PROMPT.md)  
**Created:** YYYY-MM-DD  
**Last Updated:** YYYY-MM-DD  
**Status:** Draft/Review/Final

## Purpose
[Brief description of this document's purpose]

## Contents
[Document content here]

## Related Documents
- [Link to related doc 1]
- [Link to related doc 2]
```

## Naming Conventions
- Use lowercase with hyphens for file names
- Group related documents in subdirectories
- Include dates in meeting notes: `YYYY-MM-DD-topic.md`
- Version documents when needed: `document-v1.2.md`

## Maintenance Guidelines
1. Update this root prompt when adding new document categories
2. Ensure all documents link back to this file
3. Keep the document structure flat where possible
4. Archive outdated documents to `/archive/`

## Project Status
**Current Phase:** Order Book Enhancement Complete  
**System State:** HTX raw stream parser with integrated 5-level order book  
**Critical Issues:**
- API credentials hardcoded in main.py (see [Security Documentation](/docs/security/api-credentials.md))
- No configuration management system (all parameters hardcoded)

**Resolved Issues:**
- WebSocket connection stability fixed (TCP timeout mismatch, false timeout alerts)
- Connection monitoring improved with heartbeat injection pattern
- Hourly trading cycle replaced with real-time spread monitoring
- Feed handler variable reference errors fixed

**Recent Updates (2025-01-03):**
- HTX raw stream parser enhanced with 5-level order book
- SimpleOrderBook class with NumPy backend for zero-allocation updates
- Hash-based change detection for efficient printing
- Triple timestamp tracking (server/receive/print) with latency calculations
- Preserves all original raw data printing functionality
- Memory usage: ~1KB per book, <1ms processing latency
- **CRITICAL FIX**: Version-based out-of-order rejection for incremental updates
- **CRITICAL FIX**: Trade-based order book adjustment (removes consumed levels)
- Handles hidden liquidity detection when trades occur at better prices
- Zero-latency overhead for timestamp ordering fixes

**Previous Updates (2025-08-05):**
- High-performance order book implementation completed
- Dual-stream synchronization achieves ~15ms effective update rate
- True incremental updates with delta processing
- Automatic trade validation and book adjustment
- Lock-free design with <10μs update latency
- Comprehensive performance metrics and monitoring


**Next Steps:**
1. **IMMEDIATE**: Remove hardcoded API credentials
2. Integrate order book into main trading system (replace BBO-only)
3. Implement configuration management system
4. Add market microstructure signals from order book
5. Implement liquidity-adjusted position sizing
6. Add order book imbalance calculations
7. Create backtesting framework with full depth replay

---
*This is the root prompt for the V7 project. All documentation should reference back to this file.*