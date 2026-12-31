"""An asyncua server on the port given as the first argument, without security.

Under Objects it has 1:Numbers with the Int32 variable 1:Level, which can be written.
"""

import asyncio
import sys

from asyncua import Server, ua


async def main():
    server = Server()
    await server.init()
    server.set_endpoint(f"opc.tcp://127.0.0.1:{sys.argv[1]}/asyncua")
    server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
    numbers = await server.nodes.objects.add_folder(1, "Numbers")
    level = await numbers.add_variable(1, "Level", 0, ua.VariantType.Int32)
    await level.set_writable()
    async with server:
        await asyncio.Event().wait()


asyncio.run(main())
