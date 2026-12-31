/* An open62541 server on the port given as the first argument, without security. Under Objects it
 * has 1:Numbers with the Int32 variable 1:Level, which can be written. Its limits are low, so that
 * a client has to split its requests. */
#include <open62541/server.h>
#include <open62541/server_config_default.h>
#include <stdlib.h>

static UA_StatusCode add_nodes(UA_Server *server) {
    UA_NodeId folder = UA_NODEID_STRING(1, "Numbers");
    UA_ObjectAttributes object = UA_ObjectAttributes_default;
    object.displayName = UA_LOCALIZEDTEXT("", "Numbers");
    UA_StatusCode status = UA_Server_addObjectNode(
        server, folder, UA_NS0ID(OBJECTSFOLDER), UA_NS0ID(ORGANIZES), UA_QUALIFIEDNAME(1, "Numbers"),
        UA_NS0ID(FOLDERTYPE), object, NULL, NULL);
    if(status != UA_STATUSCODE_GOOD) return status;
    UA_Int32 zero = 0;
    UA_VariableAttributes level = UA_VariableAttributes_default;
    level.displayName = UA_LOCALIZEDTEXT("", "Level");
    level.dataType = UA_TYPES[UA_TYPES_INT32].typeId;
    level.accessLevel = UA_ACCESSLEVELMASK_READ | UA_ACCESSLEVELMASK_WRITE;
    UA_Variant_setScalar(&level.value, &zero, &UA_TYPES[UA_TYPES_INT32]);
    return UA_Server_addVariableNode(
        server, UA_NODEID_STRING(1, "Level"), folder, UA_NS0ID(HASCOMPONENT), UA_QUALIFIEDNAME(1, "Level"),
        UA_NS0ID(BASEDATAVARIABLETYPE), level, NULL, NULL);
}

int main(int argc, char **argv) {
    if(argc != 2) return 2;
    UA_Server *server = UA_Server_new();
    UA_ServerConfig *config = UA_Server_getConfig(server);
    UA_ServerConfig_setMinimal(config, (UA_UInt16)atoi(argv[1]), NULL);
    config->maxNodesPerRead = 10;
    config->maxNodesPerWrite = 2;
    config->maxNodesPerBrowse = 3;
    config->maxNodesPerTranslateBrowsePathsToNodeIds = 2;
    config->maxReferencesPerNode = 4;
    UA_StatusCode status = add_nodes(server);
    if(status == UA_STATUSCODE_GOOD) status = UA_Server_runUntilInterrupt(server);
    UA_Server_delete(server);
    return status == UA_STATUSCODE_GOOD ? 0 : 1;
}
