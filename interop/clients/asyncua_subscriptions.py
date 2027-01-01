"""asyncua's subscriptions with balaur's server (interop/server). Usage: asyncua_subscriptions.py URL"""
import asyncio
import math
import sys

from asyncua import Client, ua


class Heard:
    """What the server reports, in order."""

    def __init__(self):
        self.values = []
        self.ended = []

    def datachange_notification(self, node, val, data):
        self.values.append((val, data.monitored_item.Value.StatusCode.value))

    def status_change_notification(self, status):
        self.ended.append(status)

    async def until(self, last, seconds=5):
        for _ in range(int(seconds * 50)):
            if self.values and self.values[-1][0] == last:
                out, self.values = self.values, []
                return [v for v, _ in out]
            await asyncio.sleep(0.02)
        raise AssertionError(f"no {last}, only {self.values}")


async def main(url):
    client = Client(url, timeout=5)
    async with client:
        level = client.get_node(ua.NodeId("level", 1))
        speed = client.get_node(ua.NodeId("speed", 1))

        async def put(n):
            await level.write_value(n, ua.VariantType.Int32)

        await put(0)
        heard = Heard()
        sub = await client.create_subscription(100, heard)
        handle = await sub.subscribe_data_change(level, queuesize=10, sampling_interval=50)
        assert await heard.until(0) == [0]
        for n in range(1, 21):
            await put(n)
            assert await heard.until(n) == [n]
        print("  asyncua, every change in its turn: ok")

        await asyncio.sleep(3)
        assert heard.values == [] and heard.ended == []
        await sub.unsubscribe(handle)

        await speed.write_value(10.0)
        band = Heard()
        quiet = await client.create_subscription(100, band)
        await quiet.deadband_monitor(speed, 5.0, deadbandtype=1, queuesize=10)
        assert await band.until(10.0) == [10.0]
        for x in (12.0, 15.0, 15.5, 20.0, 21.0):
            await speed.write_value(x)
            await asyncio.sleep(0.2)
        assert await band.until(21.0) == [15.5, 21.0]
        await speed.write_value(math.nan)
        await asyncio.sleep(0.3)
        assert len(band.values) == 1 and math.isnan(band.values[0][0])
        print("  asyncua, absolute deadband: ok")

        # Many items at once: each of them has a first value.
        many = Heard()
        wide = await client.create_subscription(200, many)
        nodes = [client.get_node(ua.NodeId(i, 1)) for i in range(1, 1801)]
        handles = await wide.subscribe_data_change_many(nodes[:900]) + await wide.subscribe_data_change_many(nodes[900:])
        assert all(isinstance(h, int) for h in handles)
        for _ in range(100):
            if len(many.values) >= 1800:
                break
            await asyncio.sleep(0.05)
        assert sorted(v for v, _ in many.values) == list(range(1, 1801)), len(many.values)
        print("  asyncua, 1800 items: ok")

        # The service itself, for a message that was already here and isn't any more.
        try:
            await client.uaclient.republish(sub.subscription_id, 4_000_000)
            raise AssertionError("a message that never was")
        except (ua.uaerrors.BadMessageNotAvailable, AttributeError):
            pass
        for x in (wide, quiet, sub):
            await x.delete()
    print("  asyncua, delete and close: ok")


asyncio.run(asyncio.wait_for(main(sys.argv[1]), 50))
