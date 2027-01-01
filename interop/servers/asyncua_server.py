"""An asyncua server on the port given as the first argument, without security and with all of it.

The second argument is a folder with its certificate and key, server.pem and server.key, and with
trusted/, the clients that it lets in. It knows one user: user, with password1, or with the
certificate trusted/user.der.
Under Objects it has 1:Numbers with the Int32 variable 1:Level, the array 1:Series and the structure 1:Pump, of a type
that only this server has. All can be written.
Its methods are 1:add, 1:raise, which makes an event of a severity, and 1:alarm, which starts or ends a condition.
It also has Moving, with the value 1, in the namespace urn:balaur:moving, which is the second of its own. With a third
argument another namespace comes before that, with a Moving of its own, with the value 2.
"""

import asyncio
import pathlib
import sys

from asyncua import Server, ua, uamethod
from asyncua.common.event_objects import BaseEvent, Condition
from asyncua.common.structures104 import new_enum, new_struct, new_struct_field
from asyncua.crypto.permission_rules import User, UserRole
from asyncua.crypto.truststore import TrustStore
from asyncua.crypto.validator import CertificateValidator, CertificateValidatorOptions


class Users:
    def __init__(self, trusted):
        self.known = [f.read_bytes() for f in trusted.glob("*.der")]

    def get_user(self, iserver, username=None, password=None, certificate=None):
        if username is not None and (username, password) != ("user", "password1"):
            return None
        # For other logins it's the client's own.
        if certificate is not None and certificate not in self.known:
            return None
        return User(role=UserRole.User)


async def add_pump(server, folder):
    mode = await new_enum(server, 1, "PumpMode", ["Off", "On", "Service"])
    limits = await new_struct(server, 1, "PumpLimits", [
        new_struct_field("Low", ua.NodeId(ua.ObjectIds.Double)),
        new_struct_field("High", ua.NodeId(ua.ObjectIds.Double)),
    ])
    pump = await new_struct(server, 1, "PumpType", [
        new_struct_field("Name", ua.NodeId(ua.ObjectIds.String)),
        new_struct_field("Speed", ua.NodeId(ua.ObjectIds.Double)),
        new_struct_field("Mode", mode.nodeid),
        new_struct_field("Limits", limits[0].nodeid),
        new_struct_field("Readings", ua.NodeId(ua.ObjectIds.Float), array=True),
        new_struct_field("Note", ua.NodeId(ua.ObjectIds.String), optional=True),
        new_struct_field("Serial", ua.NodeId(ua.ObjectIds.UInt32), optional=True),
    ])
    await server.load_data_type_definitions()
    value = ua.PumpType(Name="P1", Speed=1.5, Mode=ua.PumpMode.On, Limits=ua.PumpLimits(Low=0.0, High=9.0), Readings=[1.0, 2.0], Serial=7)
    node = await folder.add_variable(1, "Pump", value, ua.VariantType.ExtensionObject, datatype=pump[0].nodeid)
    await node.set_writable()


async def add_methods(server, folder):
    raised = await server.get_event_generator_from_event(BaseEvent())
    event = Condition()
    event.add_property("NodeId", ua.NodeId("Heat", 1), ua.VariantType.NodeId)
    event.ConditionName = "Heat"
    event.BranchId = ua.NodeId()
    event.Severity = 800
    setattr(event, "EnabledState/Id", True)
    condition = await server.get_event_generator_from_event(event)

    @uamethod
    def add(parent, a, b):
        return ua.Variant(a + b, ua.VariantType.Int32)

    @uamethod
    async def make_event(parent, severity):
        raised.event.Severity = severity
        await raised.trigger(message=f"severity {severity}")

    @uamethod
    async def alarm(parent, on):
        condition.event.Retain = on
        await condition.trigger(message="hot" if on else "cool")

    kind = ua.Argument.scalar
    await folder.add_method(1, "add", add, [kind(ua.NodeIds.Int32), kind(ua.NodeIds.Int32)], [kind(ua.NodeIds.Int32)])
    await folder.add_method(1, "raise", make_event, [kind(ua.NodeIds.UInt16)], [])
    await folder.add_method(1, "alarm", alarm, [kind(ua.NodeIds.Boolean)], [])


async def main():
    own = pathlib.Path(sys.argv[2])
    server = Server(user_manager=Users(own / "trusted"))
    server.iserver.bind_condition_methods = True
    await server.init()
    server.set_endpoint(f"opc.tcp://127.0.0.1:{sys.argv[1]}/asyncua")
    kinds = ["NoSecurity"]
    for policy in ("Basic256Sha256", "Aes128Sha256RsaOaep", "Aes256Sha256RsaPss"):
        kinds += [f"{policy}_Sign", f"{policy}_SignAndEncrypt"]
    server.set_security_policy([getattr(ua.SecurityPolicyType, k) for k in kinds])
    await server.load_certificate(own / "server.pem")
    await server.load_private_key(own / "server.key", format="pem")
    trust = TrustStore([own / "trusted"], [])
    await trust.load()
    options = CertificateValidatorOptions.TRUSTED_VALIDATION | CertificateValidatorOptions.PEER_CLIENT
    server.set_certificate_validator(CertificateValidator(options, trust))
    numbers = await server.nodes.objects.add_folder(1, "Numbers")
    level = await numbers.add_variable(1, "Level", 0, ua.VariantType.Int32)
    await level.set_writable()
    series = await numbers.add_variable(1, "Series", list(range(10)), ua.VariantType.Int32)
    await series.set_writable()
    await add_pump(server, numbers)
    await add_methods(server, numbers)
    for uri, value in [("urn:balaur:other", 2)] * (len(sys.argv) > 3) + [("urn:balaur:moving", 1)]:
        index = await server.register_namespace(uri)
        await numbers.add_variable_with_id(ua.NodeId("Moving", index), ua.QualifiedName("Moving", index), ua.Variant(value, ua.VariantType.Int32))
    # A second server, which the first one learns about as a discovery server would.
    plant = Server()
    await plant.init()
    await plant.set_application_uri("urn:balaur:plant")
    plant.set_endpoint(f"opc.tcp://127.0.0.1:{int(sys.argv[1]) + 10}/plant")
    plant.set_security_policy([ua.SecurityPolicyType.NoSecurity])
    async with server, plant:
        await plant.register_to_discovery(f"opc.tcp://127.0.0.1:{sys.argv[1]}/asyncua", 0)
        await asyncio.Event().wait()


asyncio.run(main())
