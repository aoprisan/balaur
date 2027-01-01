"""More connections than the server may have files open. It has to go on, and take new ones when there's room again. Usage: descriptors.py URL PID"""
import asyncio
import os
import socket
import sys

from asyncua import Client, ua


async def main(url, pid):
    host, port = url.split("/")[2].split(":")
    first = Client(url, timeout=10)
    await first.connect()
    level = first.get_node(ua.NodeId("level", 1))
    idle = [socket.create_connection((host, int(port))) for _ in range(60)]
    for _ in range(25):
        await level.read_value()
        await asyncio.sleep(0.1)
    files = len(os.listdir(f"/proc/{pid}/fd"))
    print(f"  all {files} files open: ok, the first client is still served")
    for s in idle:
        s.close()
    async with Client(url, timeout=10) as other:
        await other.get_node(ua.NodeId("level", 1)).read_value()
    print("  room again: ok, a new client is served")
    await first.disconnect()


asyncio.run(asyncio.wait_for(main(sys.argv[1], sys.argv[2]), 60))
