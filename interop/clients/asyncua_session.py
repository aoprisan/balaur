"""asyncua as the client of balaur's server (interop/server). Usage: asyncua_session.py URL"""
import asyncio
import sys

from asyncua import Client, ua
from asyncua.common.methods import call_method_with_variants


def nid(name):
    return ua.NodeId(name, 1)


async def refused(error, work):
    try:
        await work
    except error:
        return
    raise AssertionError(f"expected {error.__name__}")


async def walk(client, node, seen):
    """Every node below this one, by every hierarchical reference, and its value."""
    values = 0
    todo = [node]
    while todo:
        at = todo.pop()
        if at.nodeid in seen:
            continue
        seen.add(at.nodeid)
        if await at.read_node_class() == ua.NodeClass.Variable:
            try:
                await at.read_value()
                values += 1
            except (ua.uaerrors.BadNotReadable, ua.uaerrors.BadNodeIdUnknown):
                pass
        todo += await at.get_children()
    return values


async def main(url):
    errors = []
    asyncio.get_running_loop().set_exception_handler(lambda _, c: errors.append(c.get("exception") or c["message"]))
    client = Client(url, timeout=5)
    async with client:
        assert (await client.get_namespace_array())[1] == "urn:localhost:balaur:interop:server"
        status = await client.get_node(ua.NodeId(ua.ObjectIds.Server_ServerStatus)).read_value()
        assert status.State == ua.ServerState.Running and status.BuildInfo.ProductUri == "urn:balaur", status
        print("  asyncua, session and server status: ok")

        seen = set()
        many = client.get_node(nid("many"))
        children = await many.get_children()
        assert len(children) == 3000 and len(set(children)) == 3000
        seen.add(many.nodeid)
        values = await walk(client, client.nodes.root, seen)
        assert len(seen) > 450 and values > 50, (len(seen), values)
        print(f"  asyncua, browse: ok, 3000 in one folder, {len(seen)} nodes below Root, {values} values")

        level = await client.nodes.objects.get_child_from_string("/1:Numbers/1:Level")
        assert level.nodeid == nid("level") and await level.read_data_type() == ua.NodeId(ua.ObjectIds.Int32)
        assert (await level.read_type_definition()) == ua.NodeId(ua.ObjectIds.BaseDataVariableType)
        assert ua.AccessLevel.CurrentWrite in await level.get_user_access_level()
        assert str((await (await level.get_parent()).read_browse_name()).Name) == "Numbers"
        await refused(ua.uaerrors.BadNoMatch, client.nodes.objects.get_child_from_string("/1:Numbers/1:Nothing"))
        print("  asyncua, paths, attributes and the way back: ok")

        await level.write_value(7, ua.VariantType.Int32)
        assert await level.read_value() == 7
        await refused(ua.uaerrors.BadTypeMismatch, level.write_value("x", ua.VariantType.String))
        await refused(ua.uaerrors.BadNotWritable, client.get_node(nid("name")).write_value("x"))
        await refused(ua.uaerrors.BadNodeIdUnknown, client.get_node(nid("nothing")).read_value())
        assert await client.get_node(nid("name")).read_value() == "Zählwerk"
        matrix = client.get_node(nid("matrix"))
        assert await matrix.read_value() == [[1, 2, 3], [4, 5, 6]]
        # asyncua's own helpers don't know index ranges for Write.
        item = ua.WriteValue(matrix.nodeid, ua.AttributeIds.Value, "0:1,1", ua.DataValue(ua.Variant([[20], [50]], ua.VariantType.Int32)))
        [result] = await client.uaclient.write(ua.WriteParameters([item]))
        result.check()
        assert await matrix.read_value() == [[1, 20, 3], [4, 50, 6]]
        part = ua.ReadValueId(matrix.nodeid, ua.AttributeIds.Value, "1,1:9")
        [got] = await client.uaclient.read(ua.ReadParameters(NodesToRead=[part]))
        assert got.Value.Value == [[50, 6]], got
        print("  asyncua, read and write, with types, matrices and ranges: ok")

        numbers = client.get_node(nid("numbers"))
        async def call(method, *values, parent=numbers):
            return [x.Value for x in await call_method_with_variants(parent, nid(method), [ua.Variant(v, ua.VariantType.Int32) for v in values])]

        assert await call("add", 40, 2) == [42]
        add = client.get_node(nid("add"))
        assert await add.read_node_class() == ua.NodeClass.Method and {(await m.read_browse_name()).Name for m in await numbers.get_methods()} == {"add", "divide", "locked", "raise", "alarm"}
        inputs = await (await add.get_child_from_string("/0:InputArguments")).read_value()
        assert [(a.Name, a.DataType, a.ValueRank) for a in inputs] == [(n, ua.NodeId(ua.ObjectIds.Int32), -1) for n in "ab"], inputs
        await refused(ua.uaerrors.BadArgumentsMissing, call("add"))
        await refused(ua.uaerrors.BadTooManyArguments, call("add", 1, 1, 1))
        await refused(ua.uaerrors.BadNotExecutable, call("locked"))
        await refused(ua.uaerrors.BadMethodInvalid, call("add", 1, 1, parent=client.nodes.server))
        for values, status in [((1.0, "x"), ua.StatusCodes.BadTypeMismatch), ((1.0, 0.0), ua.StatusCodes.BadOutOfRange)]:
            what = ua.CallMethodRequest(nid("numbers"), nid("divide"), [ua.Variant.from_python(v) for v in values])
            [result] = await client.uaclient.call([what])
            assert result.StatusCode.value == ua.StatusCodes.BadInvalidArgument
            assert [x.value for x in result.InputArgumentResults] == [0, status], result
        print("  asyncua, methods: ok")

        nodes = [client.get_node(ua.NodeId(i, 1)) for i in range(1, 1001)]
        assert await client.read_values(nodes) == list(range(1, 1001))
        await refused(ua.uaerrors.BadTooManyOperations, client.read_values(nodes + nodes))
        assert await client.register_nodes([level])
        await client.unregister_nodes([level])
        await refused(ua.uaerrors.BadServiceUnsupported, client.delete_nodes([level]))
        print("  asyncua, 1000 nodes in one request: ok")
    assert not errors, errors
    print("  asyncua, disconnect: ok")


asyncio.run(asyncio.wait_for(main(sys.argv[1]), 50))
