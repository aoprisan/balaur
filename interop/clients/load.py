"""Many clients, and bad ones, against balaur's server, while a well-behaved one measures how long it waits.
Usage: load.py URL PID"""
import asyncio
import socket
import sys
import time

from asyncua import Client, ua


def nid(name):
    return ua.NodeId(name, 1)


def memory(pid):
    for line in open(f"/proc/{pid}/status"):
        if line.startswith("VmRSS"):
            return int(line.split()[1]) / 1024
    raise AssertionError("no memory")


class Heard:
    def __init__(self):
        self.count = 0

    def datachange_notification(self, node, val, data):
        self.count += 1


async def measure(client, seconds):
    """The longest and the average wait for one value, in ms."""
    level = client.get_node(nid("level"))
    worst = total = n = 0
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        start = time.monotonic()
        await level.read_value()
        ms = (time.monotonic() - start) * 1000
        worst, total, n = max(worst, ms), total + ms, n + 1
        await asyncio.sleep(0.01)
    return worst, total / n


async def report(what, client, pid, limit=1000):
    worst, mean = await measure(client, 3)
    assert worst < limit, f"{what}: {worst:.0f} ms"
    print(f"  {what}: ok, others wait {mean:.1f} ms, at most {worst:.0f} ms; server has {memory(pid):.0f} MB")


async def main(url, pid):
    host, port = url.split("/")[2].split(":")
    probe = Client(url, timeout=10)
    await probe.connect()
    await report("nobody else", probe, pid)

    # Sixty clients, each watching 200 variables that change all the time.
    clients, heard = [], []
    nodes = [ua.NodeId(i, 1) for i in range(1, 201)]
    for _ in range(60):
        c = Client(url, timeout=10)
        await c.connect()
        h = Heard()
        sub = await c.create_subscription(200, h)
        await sub.subscribe_data_change_many([c.get_node(n) for n in nodes], queuesize=5)
        clients.append(c)
        heard.append(h)
    stop = asyncio.Event()

    async def write():
        n = 1
        while not stop.is_set():
            n += 1
            value = ua.DataValue(ua.Variant(n, ua.VariantType.UInt32))
            await probe.uaclient.write(ua.WriteParameters([ua.WriteValue(x, ua.AttributeIds.Value, None, value) for x in nodes]))
            await asyncio.sleep(0.2)

    writer = asyncio.create_task(write())
    await report("60 clients with 12000 changing items", probe, pid)
    stop.set()
    await writer
    counts = [h.count for h in heard]
    assert min(counts) >= 1000, counts
    for c in clients:
        await c.disconnect()

    # Connections that say nothing: the oldest of them make room for others.
    idle = []
    for _ in range(300):
        idle.append(socket.create_connection((host, int(port))))
    await report("300 silent connections", probe, pid)
    other = Client(url, timeout=10)
    async with other:
        assert await other.get_node(nid("level")).read_value() is not None
    for s in idle:
        s.close()

    # Clients that ask and ask, and never read an answer.
    deaf = []
    for _ in range(10):
        c = Client(url, timeout=60)
        await c.connect()
        deaf.append(c)
    request = ua.ReadParameters(NodesToRead=[ua.ReadValueId(nid("series"), ua.AttributeIds.Value)] * 200)
    asked = []
    for c in deaf:
        c.uaclient.protocol.transport.pause_reading()
        for _ in range(100):
            asked.append(asyncio.ensure_future(c.uaclient.read(request)))
    await report("10 clients that don't read 800 MB of answers", probe, pid)
    await asyncio.sleep(10)
    for a in asked:
        a.cancel()
    await asyncio.gather(*asked, return_exceptions=True)
    for c in deaf:
        # The server gives them up after ten seconds.
        if c.uaclient.protocol.transport:
            c.uaclient.protocol.transport.abort()
    await report("after they're gone", probe, pid)

    await probe.disconnect()


asyncio.run(asyncio.wait_for(main(sys.argv[1], sys.argv[2]), 100))
