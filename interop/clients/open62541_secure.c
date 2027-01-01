// open62541 as the client of balaur's server with security. Usage: open62541_secure URL DIR, where DIR is the client's (see serve.sh)
#include <open62541/client_config_default.h>
#include <open62541/client_highlevel.h>
#include <stdio.h>
#include <stdlib.h>

static const char *dir;

static UA_ByteString load(const char *name) {
    char path[4096];
    snprintf(path, sizeof path, "%s/%s", dir, name);
    UA_ByteString out = UA_BYTESTRING_NULL;
    FILE *f = fopen(path, "rb");
    if (!f) { perror(path); exit(1); }
    fseek(f, 0, SEEK_END);
    UA_ByteString_allocBuffer(&out, (size_t)ftell(f));
    rewind(f);
    if (fread(out.data, 1, out.length, f) != out.length) exit(1);
    fclose(f);
    return out;
}

// `who`: NULL for anonymous, "user" or "stranger" for a certificate, else a password.
static UA_StatusCode attempt(const char *url, const char *policy, UA_MessageSecurityMode mode, const char *who, const char *own) {
    UA_Client *client = UA_Client_new();
    UA_ClientConfig *config = UA_Client_getConfig(client);
    char name[64];
    snprintf(name, sizeof name, "%s.der", own);
    UA_ByteString certificate = load(name), server = load("server.der");
    snprintf(name, sizeof name, "%s.key", own);
    UA_ByteString key = load(name);
    UA_StatusCode code = UA_ClientConfig_setDefaultEncryption(config, certificate, key, &server, 1, NULL, 0);
    if (code != UA_STATUSCODE_GOOD) return code;
    config->logging->log = NULL;
    config->securityMode = mode;
    config->securityPolicyUri = UA_STRING_ALLOC(policy);
    UA_String_clear(&config->clientDescription.applicationUri);
    config->clientDescription.applicationUri = UA_STRING_ALLOC("urn:localhost:balaur:interop");
    if (who && (!strcmp(who, "user") || !strcmp(who, "stranger"))) {
        snprintf(name, sizeof name, "%s.der", who);
        UA_ByteString c = load(name);
        snprintf(name, sizeof name, "%s.key", who);
        UA_ByteString k = load(name);
        code = UA_ClientConfig_setAuthenticationCert(config, c, k);
        UA_ByteString_clear(&c);
        UA_ByteString_clear(&k);
    } else if (who) code = UA_ClientConfig_setAuthenticationUsername(config, "user", who);
    if (code == UA_STATUSCODE_GOOD) code = UA_Client_connect(client, url);
    if (code == UA_STATUSCODE_GOOD) {
        UA_Variant v;
        UA_Int32 x = 99;
        UA_Variant_init(&v);
        UA_Variant_setScalar(&v, &x, &UA_TYPES[UA_TYPES_INT32]);
        code = UA_Client_writeValueAttribute(client, UA_NODEID_STRING(1, "level"), &v);
        UA_Variant_init(&v);
        if (code == UA_STATUSCODE_GOOD) code = UA_Client_readValueAttribute(client, UA_NODEID_STRING(1, "level"), &v);
        if (code == UA_STATUSCODE_GOOD && *(UA_Int32 *)v.data != 99) code = UA_STATUSCODE_BADUNEXPECTEDERROR;
        UA_Variant_clear(&v);
        UA_Double numbers[2] = {1.0, 4.0};
        UA_Variant inputs[2], *outputs;
        size_t n = 0;
        for (int i = 0; i < 2; i++) UA_Variant_setScalar(&inputs[i], &numbers[i], &UA_TYPES[UA_TYPES_DOUBLE]);
        if (code == UA_STATUSCODE_GOOD) {
            code = UA_Client_call(client, UA_NODEID_STRING(1, "numbers"), UA_NODEID_STRING(1, "divide"), 2, inputs, &n, &outputs);
            if (code == UA_STATUSCODE_GOOD) {
                if (n != 1 || !UA_Variant_hasScalarType(outputs, &UA_TYPES[UA_TYPES_DOUBLE]) || *(UA_Double *)outputs->data != 0.25) code = UA_STATUSCODE_BADUNEXPECTEDERROR;
                UA_Array_delete(outputs, n, &UA_TYPES[UA_TYPES_VARIANT]);
            }
        }
    }
    UA_Client_disconnect(client);
    UA_Client_delete(client);
    UA_ByteString_clear(&certificate);
    UA_ByteString_clear(&server);
    UA_ByteString_clear(&key);
    return code;
}

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    dir = argv[2];
    const char *policies[] = {"Basic256Sha256", "Aes128_Sha256_RsaOaep", "Aes256_Sha256_RsaPss"};
    const char *who[] = {NULL, "password1", "user"};
    char uri[128];
    for (int p = 0; p < 3; p++) {
        snprintf(uri, sizeof uri, "http://opcfoundation.org/UA/SecurityPolicy#%s", policies[p]);
        for (int m = UA_MESSAGESECURITYMODE_SIGN; m <= UA_MESSAGESECURITYMODE_SIGNANDENCRYPT; m++)
            for (int w = 0; w < 3; w++) {
                UA_StatusCode code = attempt(argv[1], uri, (UA_MessageSecurityMode)m, who[w], "own");
                if (code != UA_STATUSCODE_GOOD) {
                    fprintf(stderr, "  open62541, %s, mode %d, %s: %s\n", policies[p], m, who[w] ? who[w] : "anonymous", UA_StatusCode_name(code));
                    return 1;
                }
            }
        printf("  open62541, %s: ok, both modes, anonymous, with a password and with a user's certificate\n", policies[p]);
    }
    const char *wrong[] = {"wrong", "stranger"};
    for (int w = 0; w < 2; w++) {
        UA_StatusCode code = attempt(argv[1], uri, UA_MESSAGESECURITYMODE_SIGNANDENCRYPT, wrong[w], "own");
        if (code != UA_STATUSCODE_BADUSERACCESSDENIED) { fprintf(stderr, "  open62541, %s: %s\n", wrong[w], UA_StatusCode_name(code)); return 1; }
    }
    if (attempt(argv[1], uri, UA_MESSAGESECURITYMODE_SIGNANDENCRYPT, NULL, "stranger") == UA_STATUSCODE_GOOD) return 1;
    printf("  open62541, wrong password, unknown user, unknown client: ok, refused\n");
    return 0;
}
