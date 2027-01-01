// Eclipse Milo as the client of balaur's server with security. Usage: java -cp LIBS MiloSecure.java URL DIR, where DIR is the client's (see serve.sh)
import java.nio.file.*;
import java.security.*;
import java.security.cert.*;
import java.security.spec.PKCS8EncodedKeySpec;
import java.util.*;
import org.eclipse.milo.opcua.sdk.client.OpcUaClient;
import org.eclipse.milo.opcua.sdk.client.identity.*;
import org.eclipse.milo.opcua.stack.core.*;
import org.eclipse.milo.opcua.stack.core.security.*;
import org.eclipse.milo.opcua.stack.core.types.structured.*;
import org.eclipse.milo.opcua.stack.core.types.builtin.*;
import org.eclipse.milo.opcua.stack.core.types.enumerated.*;

public class MiloSecure {
    static Path dir;

    static X509Certificate certificate(String name) throws Exception {
        try (var in = Files.newInputStream(dir.resolve(name))) { return (X509Certificate) java.security.cert.CertificateFactory.getInstance("X.509").generateCertificate(in); }
    }

    static PrivateKey key(String name) throws Exception {
        String text = Files.readString(dir.resolve(name)).replaceAll("-----[^-]*-----|\\s", "");
        return KeyFactory.getInstance("RSA").generatePrivate(new PKCS8EncodedKeySpec(Base64.getDecoder().decode(text)));
    }

    static void attempt(String url, SecurityPolicy policy, MessageSecurityMode mode, IdentityProvider who, String own) throws Exception {
        X509Certificate mine = certificate(own + ".pem"), server = certificate("server.pem");
        // The server's certificate has to be exactly this one.
        CertificateValidator only = (chain, uri, hosts) -> {
            if (!chain.get(0).equals(server)) throw new UaException(StatusCodes.Bad_CertificateUntrusted);
        };
        OpcUaClient client = OpcUaClient.create(url,
            all -> all.stream().filter(e -> e.getSecurityPolicyUri().equals(policy.getUri()) && e.getSecurityMode() == mode).findFirst(),
            transport -> {},
            config -> {
                try { config.setKeyPair(new KeyPair(mine.getPublicKey(), key(own + ".key"))); } catch (Exception e) { throw new RuntimeException(e); }
                config.setCertificate(mine).setCertificateChain(new X509Certificate[] {mine}).setCertificateValidator(only)
                    .setApplicationUri("urn:localhost:balaur:interop").setIdentityProvider(who);
            });
        try {
            client.connect();
            NodeId level = new NodeId(1, "level");
            StatusCode written = client.writeValues(List.of(level), List.of(DataValue.valueOnly(new Variant(31)))).get(0);
            var got = client.readValues(0, TimestampsToReturn.Both, List.of(level)).get(0);
            if (!written.isGood() || !got.getValue().getValue().equals(31)) throw new AssertionError(written + " " + got);
            var divide = new CallMethodRequest(new NodeId(1, "numbers"), new NodeId(1, "divide"), new Variant[] {new Variant(1.0), new Variant(4.0)});
            CallMethodResult called = client.call(List.of(divide)).getResults()[0];
            if (!called.getStatusCode().isGood() || !called.getOutputArguments()[0].getValue().equals(0.25)) throw new AssertionError(called.toString());
        } finally {
            client.disconnect();
        }
    }

    static String refusal(String url, IdentityProvider who, String own) throws Exception {
        try { attempt(url, SecurityPolicy.Aes256_Sha256_RsaPss, MessageSecurityMode.SignAndEncrypt, who, own); } catch (Exception e) {
            return UaException.extractStatusCode(e).map(StatusCode::toString).orElse(e.toString());
        }
        throw new AssertionError("not refused");
    }

    public static void main(String[] args) throws Exception {
        dir = Path.of(args[1]);
        // For Aes256_Sha256_RsaPss.
        Security.addProvider(new org.bouncycastle.jce.provider.BouncyCastleProvider());
        for (var policy : List.of(SecurityPolicy.Basic256Sha256, SecurityPolicy.Aes128_Sha256_RsaOaep, SecurityPolicy.Aes256_Sha256_RsaPss)) {
            for (var mode : List.of(MessageSecurityMode.Sign, MessageSecurityMode.SignAndEncrypt)) {
                for (var who : List.of(AnonymousProvider.INSTANCE, new UsernameProvider("user", "password1"), new X509IdentityProvider(certificate("user.pem"), key("user.key")))) {
                    attempt(args[0], policy, mode, who, "own");
                }
            }
            System.out.println("  Milo, " + policy + ": ok, both modes, anonymous, with a password and with a user's certificate");
        }
        String wrong = refusal(args[0], new UsernameProvider("user", "wrong"), "own");
        String unknown = refusal(args[0], new X509IdentityProvider(certificate("stranger.pem"), key("stranger.key")), "own");
        if (!wrong.contains("Bad_UserAccessDenied") || !unknown.contains("Bad_UserAccessDenied")) throw new AssertionError(wrong + " " + unknown);
        refusal(args[0], AnonymousProvider.INSTANCE, "stranger");
        System.out.println("  Milo, wrong password, unknown user, unknown client: ok, refused");
        System.exit(0);
    }
}
