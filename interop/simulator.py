"""Checks balaur's own test server (balaur/toy_socket_tests.blood) with asyncua as the client, so that a
mistake in reading the specification can't hide on both sides. Usage: simulator.py URL"""
import asyncio
import sys

from asyncua import Client, ua


def node(namespace, number):
    return ua.NodeId(number, namespace)


class Values:
    def __init__(self):
        self.got = []

    def datachange_notification(self, n, value, data):
        self.got.append(value)

    def status_change_notification(self, status):
        raise AssertionError(status)


async def main():
    errors = []
    loop = asyncio.get_running_loop()
    loop.set_exception_handler(lambda _, c: errors.append(c.get("exception") or c["message"]))

    endpoints = await Client(sys.argv[1]).connect_and_get_server_endpoints()
    assert [e.SecurityMode for e in endpoints] == [ua.MessageSecurityMode.None_]
    print("  endpoints: ok")

    client = Client(sys.argv[1], timeout=3)
    await client.connect()

    values = await client.read_values([client.get_node(node(1, n)) for n in range(50)])
    assert values == list(range(50))
    try:
        await client.get_node(node(9, 1)).read_value()
        raise AssertionError("read a node that doesn't exist")
    except ua.uaerrors.BadNodeIdUnknown:
        pass
    print("  read: ok")

    await client.get_node(node(1, 4)).write_value(1, ua.VariantType.UInt32)
    try:
        await client.get_node(node(1, 5)).write_value(1, ua.VariantType.UInt32)
        raise AssertionError("wrote a node that is read-only")
    except ua.uaerrors.BadNotWritable:
        pass
    print("  write: ok")

    for start, count in ((0, 5), (1, 0), (2, 2)):
        found = await client.get_node(node(1, start)).get_references()
        assert [r.NodeId for r in found] == [node(2, start * 1000 + k) for k in range(count)], found
    print("  browse, two references at a time: ok")

    values = Values()
    subscription = await client.create_subscription(100, values)
    # Without a queue, the server rightly gives only the newest value of each interval.
    handle = await subscription.subscribe_data_change(client.get_node(node(1, 7)), queuesize=10)
    await asyncio.sleep(4)
    await subscription.unsubscribe(handle)
    await subscription.delete()
    got = values.got
    assert len(got) >= 60 and got == list(range(got[0], got[0] + len(got))), got
    print(f"  subscription: ok, {len(got)} values without a gap")

    await client.disconnect()
    assert not errors, errors
    print("  disconnect: ok")


asyncio.run(asyncio.wait_for(main(), 20))
