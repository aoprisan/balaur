"""An asyncua server on the port given as the first argument, without security."""

import asyncio
import sys

from asyncua import Server, ua


async def main():
    server = Server()
    await server.init()
    server.set_endpoint(f"opc.tcp://127.0.0.1:{sys.argv[1]}/asyncua")
    server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
    async with server:
        await asyncio.Event().wait()


asyncio.run(main())
