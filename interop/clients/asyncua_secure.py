"""asyncua as the client of balaur's server with security. Usage: asyncua_secure.py URL DIR, where DIR is the client's (see serve.sh)"""
import asyncio
import sys
import time
from pathlib import Path

from asyncua import Client, ua
from asyncua.crypto import security_policies as policies
from asyncua.crypto.uacrypto import CertProperties

POLICIES = [policies.SecurityPolicyBasic256Sha256, policies.SecurityPolicyAes128Sha256RsaOaep, policies.SecurityPolicyAes256Sha256RsaPss]
URI = "urn:localhost:balaur:interop"


async def attempt(url, folder, policy, mode, who, uri=URI, own="own"):
    client = Client(url, timeout=5)
    client.application_uri = uri
    await client.set_security(policy, folder / f"{own}.pem", CertProperties(folder / f"{own}.key", "pem"), server_certificate=folder / "server.pem", mode=mode)
    if who in ("user", "stranger"):
        await client.load_client_certificate(folder / f"{who}.pem")
        await client.load_private_key(folder / f"{who}.key", extension="pem")
    elif who:
        client.set_user("user")
        client.set_password(who)
    async with client:
        level = client.get_node(ua.NodeId("level", 1))
        await level.write_value(5, ua.VariantType.Int32)
        assert await level.read_value() == 5
        divide = ua.CallMethodRequest(ua.NodeId("numbers", 1), ua.NodeId("divide", 1), [ua.Variant.from_python(1.0), ua.Variant.from_python(4.0)])
        [called] = await client.uaclient.call([divide])
        called.StatusCode.check()
        assert [x.Value for x in called.OutputArguments] == [0.25]
        many = [client.get_node(ua.NodeId(i, 1)) for i in range(1, 1001)]
        assert await client.read_values(many) == list(range(1, 1001))


async def refused(error, work, least=0.0):
    start = time.monotonic()
    try:
        await work
    except error:
        assert time.monotonic() - start >= least, "too quick"
        return
    raise AssertionError(f"expected {error}")


async def main(url, folder):
    for policy in POLICIES:
        for mode in (ua.MessageSecurityMode.Sign, ua.MessageSecurityMode.SignAndEncrypt):
            for who in (None, "password1", "user"):
                await attempt(url, folder, policy, mode, who)
        print(f"  asyncua, {policy.__name__[14:]}: ok, both modes, anonymous, with a password and with a user's certificate")
    best = (url, folder, POLICIES[2], ua.MessageSecurityMode.SignAndEncrypt)
    await refused(ua.uaerrors.BadUserAccessDenied, attempt(*best, "wrong"), 1.0)
    await refused(ua.uaerrors.BadUserAccessDenied, attempt(*best, "stranger"), 1.0)
    await refused(ua.uaerrors.BadCertificateUriInvalid, attempt(*best, None, uri="urn:somebody:else"))
    await refused(Exception, attempt(*best, None, own="stranger"))
    await attempt(*best, "password1")
    print("  asyncua, wrong password, unknown user, unknown client, another URI: ok, refused")


asyncio.run(asyncio.wait_for(main(sys.argv[1], Path(sys.argv[2])), 110))
