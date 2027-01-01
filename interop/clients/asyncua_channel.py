"""asyncua as the client of balaur's server, as far as it gets without a session. Usage: asyncua_channel.py URL"""
import asyncio
import sys

from asyncua import Client, ua


async def main(url):
    client = Client(url, timeout=3)
    client.secure_channel_timeout = 1000
    await client.connect_socket()
    await client.send_hello()
    await client.open_secure_channel()
    found = await client.uaclient.get_endpoints(ua.GetEndpointsParameters(EndpointUrl=url))
    assert [(e.EndpointUrl, e.SecurityMode) for e in found] == [(url, ua.MessageSecurityMode.None_)], found
    print("  asyncua, endpoints: ok")
    # Chunks both ways: some servers repeat the URL, this one doesn't.
    for _ in range(3):
        await client.uaclient.get_endpoints(ua.GetEndpointsParameters(EndpointUrl=url + "x" * 30000))
    for _ in range(6):
        await asyncio.sleep(0.5)
        await client.open_secure_channel(renew=True)
        servers = await client.uaclient.find_servers(ua.FindServersParameters(EndpointUrl=url))
        assert [s.ApplicationUri for s in servers] == ["urn:localhost:balaur:interop:server"]
    print("  asyncua, six renewals within 3 s: ok")
    try:
        await client.uaclient.read(ua.ReadParameters(NodesToRead=[ua.ReadValueId(ua.NodeId(2258), ua.AttributeIds.Value)]))
        raise AssertionError("read without a session")
    except ua.UaStatusCodeError as e:
        print(f"  asyncua, read without a session: {type(e).__name__}")
    await client.close_secure_channel()
    client.disconnect_socket()


asyncio.run(main(sys.argv[1]))
