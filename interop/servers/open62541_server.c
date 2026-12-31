/* An open62541 server on the port given as the first argument, without security. */
#include <open62541/server.h>
#include <open62541/server_config_default.h>
#include <stdlib.h>

int main(int argc, char **argv) {
    if(argc != 2) return 2;
    UA_Server *server = UA_Server_new();
    UA_ServerConfig_setMinimal(UA_Server_getConfig(server), (UA_UInt16)atoi(argv[1]), NULL);
    UA_StatusCode status = UA_Server_runUntilInterrupt(server);
    UA_Server_delete(server);
    return status == UA_STATUSCODE_GOOD ? 0 : 1;
}
