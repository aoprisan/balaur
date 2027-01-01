/* An open62541 server on the port given as the first argument, without security and with all of it.
 * The second argument is a folder with its certificate and key, server.der and server.key, and with
 * trusted/client.der, the client that it lets in. It knows one user: user, with password1, or with the
 * certificate trusted/user.der.
 * Under Objects it has 1:Numbers with the Int32 variable 1:Level, which can be written. Its limits
 * are low, so that a client has to split its requests. */
#include <open62541/plugin/accesscontrol_default.h>
#include <open62541/server.h>
#include <open62541/server_config_default.h>
#include <stdio.h>
#include <stdlib.h>

static UA_ByteString load(const char *folder, const char *name) {
    char path[1024];
    UA_ByteString out = UA_BYTESTRING_NULL;
    snprintf(path, sizeof(path), "%s/%s", folder, name);
    FILE *f = fopen(path, "rb");
    if(!f) return out;
    UA_StatusCode status = UA_ByteString_allocBuffer(&out, 16384);
    if(status == UA_STATUSCODE_GOOD) out.length = fread(out.data, 1, out.length, f);
    fclose(f);
    return out;
}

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
    if(argc != 3) return 2;
    UA_ByteString own = load(argv[2], "server.der");
    UA_ByteString key = load(argv[2], "server.key");
    UA_ByteString trusted[2] = {load(argv[2], "trusted/client.der"), load(argv[2], "trusted/user.der")};
    UA_Server *server = UA_Server_new();
    UA_ServerConfig *config = UA_Server_getConfig(server);
    UA_StatusCode status = UA_ServerConfig_setDefaultWithSecurityPolicies(
        config, (UA_UInt16)atoi(argv[1]), &own, &key, trusted, 2, NULL, 0, NULL, 0);
    if(status != UA_STATUSCODE_GOOD) return 1;
    UA_String uri = UA_STRING("urn:localhost:open62541");
    UA_String_clear(&config->applicationDescription.applicationUri);
    UA_String_copy(&uri, &config->applicationDescription.applicationUri);
    UA_UsernamePasswordLogin user = {UA_STRING_STATIC("user"), UA_STRING_STATIC("password1")};
    config->accessControl.clear(&config->accessControl);
    status = UA_AccessControl_default(config, true, NULL, 1, &user);
    if(status != UA_STATUSCODE_GOOD) return 1;
    config->maxNodesPerRead = 10;
    config->maxNodesPerWrite = 2;
    config->maxNodesPerBrowse = 3;
    config->maxNodesPerTranslateBrowsePathsToNodeIds = 2;
    config->maxReferencesPerNode = 4;
    status = add_nodes(server);
    if(status == UA_STATUSCODE_GOOD) status = UA_Server_runUntilInterrupt(server);
    UA_Server_delete(server);
    return status == UA_STATUSCODE_GOOD ? 0 : 1;
}
