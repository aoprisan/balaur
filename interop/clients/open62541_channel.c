// open62541 as the client of balaur's server, as far as it gets without a session. Usage: open62541_channel URL
#include <open62541/client_config_default.h>
#include <open62541/client_highlevel.h>
#include <stdio.h>
#include <unistd.h>

static int failed(const char *what, UA_StatusCode code) {
    fprintf(stderr, "  open62541, %s: %s\n", what, UA_StatusCode_name(code));
    return 1;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    UA_Client *client = UA_Client_new();
    UA_ClientConfig *config = UA_Client_getConfig(client);
    UA_ClientConfig_setDefault(config);
    config->secureChannelLifeTime = 1000;
    UA_EndpointDescription *endpoints = NULL;
    size_t n = 0;
    UA_StatusCode code = UA_Client_getEndpoints(client, argv[1], &n, &endpoints);
    if (code != UA_STATUSCODE_GOOD) return failed("endpoints", code);
    if (n != 1 || endpoints[0].securityMode != UA_MESSAGESECURITYMODE_NONE) return failed("endpoints", UA_STATUSCODE_BADUNEXPECTEDERROR);
    UA_Array_delete(endpoints, n, &UA_TYPES[UA_TYPES_ENDPOINTDESCRIPTION]);
    UA_ApplicationDescription *servers = NULL;
    code = UA_Client_findServers(client, argv[1], 0, NULL, 0, NULL, &n, &servers);
    if (code != UA_STATUSCODE_GOOD || n != 1) return failed("servers", code);
    UA_Array_delete(servers, n, &UA_TYPES[UA_TYPES_APPLICATIONDESCRIPTION]);
    printf("  open62541, endpoints and servers: ok\n");

    code = UA_Client_connectSecureChannel(client, argv[1]);
    if (code != UA_STATUSCODE_GOOD) return failed("channel", code);
    for (int i = 0; i < 30; i++) {
        code = UA_Client_run_iterate(client, 100);
        if (code != UA_STATUSCODE_GOOD) return failed("keeping the channel", code);
        usleep(50000);
    }
    UA_SecureChannelState channel;
    UA_Client_getState(client, &channel, NULL, &code);
    if (channel != UA_SECURECHANNELSTATE_OPEN) return failed("channel after 3 s", code);
    printf("  open62541, channel with 1 s tokens open for 3 s: ok\n");
    UA_Client_disconnect(client);
    UA_Client_delete(client);
    return 0;
}
