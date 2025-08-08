#!/usr/bin/env python3
"""Test HTX WebSocket connection"""

import asyncio
import websockets
import orjson
import gzip

async def test_connection():
    url = "wss://api.hbdm.vn/linear-swap-ws"
    
    try:
        print(f"Connecting to {url}...")
        ws = await websockets.connect(url)
        print("✅ Connected successfully!")
        
        # Subscribe to BTC-USDT BBO
        sub_msg = {
            "sub": "market.BTC-USDT.bbo",
            "id": "test"
        }
        print(f"Sending: {sub_msg}")
        await ws.send(orjson.dumps(sub_msg).decode('utf-8'))
        
        # Listen for messages
        for i in range(5):
            raw_msg = await ws.recv()
            
            # Decompress if needed
            if raw_msg[0:2] == b'\x1f\x8b':
                raw_msg = gzip.decompress(raw_msg)
                
            msg = orjson.loads(raw_msg)
            print(f"Received: {msg}")
            
            # Handle ping
            if 'ping' in msg:
                pong = {"pong": msg['ping']}
                await ws.send(orjson.dumps(pong).decode('utf-8'))
                print(f"Sent pong: {pong}")
                
        await ws.close()
        
    except Exception as e:
        print(f"Error: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_connection())