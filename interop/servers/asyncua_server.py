"""An asyncua server on the port given as the first argument, without security and with all of it.

The second argument is a folder with its certificate and key, server.pem and server.key, and with
trusted/, the clients that it lets in. It knows one user: user, with password1, or with the
certificate trusted/user.der.
Under Objects it has 1:Numbers with the Int32 variable 1:Level, which can be written.
"""

import asyncio
import pathlib
import sys

from asyncua import Server, ua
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


async def main():
    own = pathlib.Path(sys.argv[2])
    server = Server(user_manager=Users(own / "trusted"))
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
    async with server:
        await asyncio.Event().wait()


asyncio.run(main())
