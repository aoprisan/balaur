"""asyncua's events and alarms with balaur's server (interop/server). Usage: asyncua_events.py URL"""
import asyncio
import sys

from asyncua import Client, ua
from asyncua.common.events import get_filter_from_event_type


class Heard:
    def __init__(self):
        self.events = asyncio.Queue()

    def event_notification(self, event):
        self.events.put_nowait(event)

    async def next(self):
        return await asyncio.wait_for(self.events.get(), 5)


async def main(url):
    async with Client(url, timeout=5) as client:
        numbers = client.get_node(ua.NodeId("numbers", 1))
        raise_it = ua.NodeId("raise", 1)
        alarm = ua.NodeId("alarm", 1)

        async def make(n):
            await do(client, numbers.nodeid, raise_it, ua.Variant(n, ua.VariantType.UInt16))

        # asyncua reads the fields of the type from the server's nodes, and makes the where clause from the type.
        heard = Heard()
        sub = await client.create_subscription(100, heard)
        kind = client.get_node(ua.NodeId("NumberEventType", 1))
        handle = await sub.subscribe_events_with_filter(ua.NodeIds.Server, await get_filter_from_event_type([kind]), queuesize=10)
        await do(client, numbers.nodeid, alarm, ua.Variant(True, ua.VariantType.Boolean))
        for n in (100, 1000, 7):
            await make(n)
        for n in (100, 1000, 7):
            e = await heard.next()
            assert (e.Value, e.Severity, e.Message.Text, e.SourceName) == (n, n, f"Number {n}", "Numbers"), e
            assert e.EventType == kind.nodeid and e.SourceNode == numbers.nodeid and len(e.EventId) == 16
        await sub.unsubscribe(handle)
        print("  asyncua, events of a type: ok")

        # More than the queue has room for, in one go.
        handle = await sub.subscribe_events(ua.NodeIds.Server, [ua.NodeIds.BaseEventType], queuesize=10)
        calls = [ua.CallMethodRequest(numbers.nodeid, raise_it, [ua.Variant(n, ua.VariantType.UInt16)]) for n in range(1, 31)]
        results = await client.uaclient.call(calls)
        assert all(r.StatusCode.is_good() for r in results)
        got = [await heard.next() for _ in range(11)]
        kinds = [e.EventType for e in got]
        assert kinds.count(ua.NodeIds.EventQueueOverflowEventType) == 1, kinds
        await sub.unsubscribe(handle)
        print("  asyncua, a queue that is full: ok")

        alarms = Heard()
        watch = await client.create_subscription(100, alarms)
        await watch.subscribe_alarms_and_conditions(ua.NodeIds.Server, [ua.NodeIds.AlarmConditionType], queuesize=100)
        await do(client, ua.NodeIds.ConditionType, ua.NodeIds.ConditionType_ConditionRefresh, ua.Variant(watch.subscription_id, ua.VariantType.UInt32))
        seen = [await alarms.next() for _ in range(3)]
        assert [e.EventType for e in seen] == [ua.NodeIds.RefreshStartEventType, ua.NodeIds.OffNormalAlarmType, ua.NodeIds.RefreshEndEventType], seen
        stuck = seen[1]
        assert stuck.ConditionName == "Stuck" and stuck.Retain and stuck.NodeId == ua.NodeId("stuck", 1), stuck
        await remark(client, stuck, ua.NodeIds.AcknowledgeableConditionType_Acknowledge, "seen by asyncua")
        stuck = await alarms.next()
        assert stuck.Comment.Text == "seen by asyncua" and stuck.Retain
        await remark(client, stuck, ua.NodeIds.AcknowledgeableConditionType_Confirm, "done")
        await alarms.next()
        await do(client, numbers.nodeid, alarm, ua.Variant(False, ua.VariantType.Boolean))
        stuck = await alarms.next()
        assert not stuck.Retain and stuck.Message.Text == "It moves"
        print("  asyncua, alarms, refresh, acknowledge and confirm: ok")
        await watch.delete()
        await sub.delete()


async def do(client, node, method, *arguments):
    result = await client.uaclient.call([ua.CallMethodRequest(node, method, list(arguments))])
    result[0].StatusCode.check()


async def remark(client, event, method, comment):
    await do(client, event.NodeId, method, ua.Variant(event.EventId, ua.VariantType.ByteString), ua.Variant(ua.LocalizedText(comment, "en"), ua.VariantType.LocalizedText))


asyncio.run(asyncio.wait_for(main(sys.argv[1]), 50))
