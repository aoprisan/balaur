// open62541 as the client of balaur's server (interop/server). Usage: open62541_session URL
#include <open62541/client_config_default.h>
#include <open62541/client_highlevel.h>
#include <stdio.h>

static int failed(const char *what, UA_StatusCode code) {
    fprintf(stderr, "  open62541, %s: %s\n", what, UA_StatusCode_name(code));
    return 1;
}

static UA_StatusCode count(UA_NodeId child, UA_Boolean inverse, UA_NodeId kind, void *n) {
    (void)child, (void)kind;
    if (!inverse) ++*(size_t *)n;
    return UA_STATUSCODE_GOOD;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    UA_Client *client = UA_Client_new();
    UA_ClientConfig_setDefault(UA_Client_getConfig(client));
    UA_StatusCode code = UA_Client_connect(client, argv[1]);
    if (code != UA_STATUSCODE_GOOD) return failed("connect", code);
    printf("  open62541, session: ok\n");

    // All references forward: the children and the type.
    size_t n = 0;
    code = UA_Client_forEachChildNodeCall(client, UA_NODEID_STRING(1, "many"), count, &n);
    if (code != UA_STATUSCODE_GOOD || n != 3001) { fprintf(stderr, "%zu references\n", n); return failed("browse", code); }
    UA_BrowseDescription what;
    UA_BrowseDescription_init(&what);
    what.nodeId = UA_NODEID_STRING(1, "many");
    what.resultMask = UA_BROWSERESULTMASK_ALL;
    what.includeSubtypes = true;
    what.referenceTypeId = UA_NODEID_NUMERIC(0, UA_NS0ID_HIERARCHICALREFERENCES);
    UA_BrowseResult r = UA_Client_browse(client, NULL, 700, &what);
    n = r.referencesSize;
    size_t pages = 1;
    while (r.statusCode == UA_STATUSCODE_GOOD && r.continuationPoint.length > 0) {
        UA_BrowseResult next = UA_Client_browseNext(client, false, r.continuationPoint);
        UA_BrowseResult_clear(&r);
        r = next;
        n += r.referencesSize;
        pages++;
    }
    if (r.statusCode != UA_STATUSCODE_GOOD || n != 3000 || pages != 5) { fprintf(stderr, "%zu in %zu pages\n", n, pages); return failed("browse", r.statusCode); }
    UA_BrowseResult_clear(&r);
    printf("  open62541, browse: ok, 3000 in %zu pages\n", pages);

    UA_NodeId level = UA_NODEID_STRING(1, "level");
    UA_Variant v;
    UA_Int32 x = 1234;
    UA_Variant_init(&v);
    UA_Variant_setScalar(&v, &x, &UA_TYPES[UA_TYPES_INT32]);
    code = UA_Client_writeValueAttribute(client, level, &v);
    if (code != UA_STATUSCODE_GOOD) return failed("write", code);
    UA_Variant_init(&v);
    code = UA_Client_readValueAttribute(client, level, &v);
    if (code != UA_STATUSCODE_GOOD || !UA_Variant_hasScalarType(&v, &UA_TYPES[UA_TYPES_INT32]) || *(UA_Int32 *)v.data != 1234) return failed("read", code);
    UA_Variant_clear(&v);
    code = UA_Client_readValueAttribute(client, UA_NODEID_NUMERIC(0, UA_NS0ID_SERVER_SERVERSTATUS), &v);
    if (code != UA_STATUSCODE_GOOD || !UA_Variant_hasScalarType(&v, &UA_TYPES[UA_TYPES_SERVERSTATUSDATATYPE])) return failed("read the status", code);
    UA_Variant_clear(&v);
    UA_Boolean yes = true;
    UA_Variant_setScalar(&v, &yes, &UA_TYPES[UA_TYPES_BOOLEAN]);
    code = UA_Client_writeValueAttribute(client, level, &v);
    if (code != UA_STATUSCODE_BADTYPEMISMATCH) return failed("write the wrong type", code);
    UA_NodeClass class;
    code = UA_Client_readNodeClassAttribute(client, UA_NODEID_NUMERIC(0, UA_NS0ID_HASCOMPONENT), &class);
    if (code != UA_STATUSCODE_GOOD || class != UA_NODECLASS_REFERENCETYPE) return failed("read the class", code);
    printf("  open62541, read and write: ok\n");

    UA_Double numbers[2] = {1.0, 4.0};
    UA_Variant inputs[2], *outputs;
    for (int i = 0; i < 2; i++) UA_Variant_setScalar(&inputs[i], &numbers[i], &UA_TYPES[UA_TYPES_DOUBLE]);
    UA_NodeId object = UA_NODEID_STRING(1, "numbers"), method = UA_NODEID_STRING(1, "divide");
    code = UA_Client_call(client, object, method, 2, inputs, &n, &outputs);
    if (code != UA_STATUSCODE_GOOD || n != 1 || !UA_Variant_hasScalarType(outputs, &UA_TYPES[UA_TYPES_DOUBLE]) || *(UA_Double *)outputs->data != 0.25) return failed("call", code);
    UA_Array_delete(outputs, n, &UA_TYPES[UA_TYPES_VARIANT]);
    code = UA_Client_call(client, object, method, 1, inputs, &n, &outputs);
    if (code != UA_STATUSCODE_BADARGUMENTSMISSING) return failed("call with one argument", code);
    numbers[1] = 0.0;
    code = UA_Client_call(client, object, method, 2, inputs, &n, &outputs);
    if (code != UA_STATUSCODE_BADINVALIDARGUMENT) return failed("divide by nothing", code);
    printf("  open62541, methods: ok\n");

    // The session goes on over a new channel.
    UA_Client_disconnectSecureChannel(client);
    UA_SecureChannelState channel;
    UA_SessionState session;
    UA_Client_getState(client, &channel, &session, &code);
    code = UA_Client_connect(client, argv[1]);
    if (code != UA_STATUSCODE_GOOD) return failed("connect again", code);
    code = UA_Client_readValueAttribute(client, level, &v);
    if (code != UA_STATUSCODE_GOOD || *(UA_Int32 *)v.data != 1234) return failed("read again", code);
    UA_Variant_clear(&v);
    printf("  open62541, the same session on a new channel: ok\n");
    code = UA_Client_disconnect(client);
    if (code != UA_STATUSCODE_GOOD) return failed("disconnect", code);
    UA_Client_delete(client);
    return 0;
}
