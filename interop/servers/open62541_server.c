/* An open62541 server on the port given as the first argument, without security and with all of it.
 * The second argument is a folder with its certificate and key, server.der and server.key, and with
 * trusted/client.der, the client that it lets in. It knows one user: user, with password1, or with the
 * certificate trusted/user.der.
 * Under Objects it has 1:Numbers with the Int32 variable 1:Level, the array 1:Series, 1:Load with a range and the structure 1:Pump, of a
 * type that only this server has, without a node for its encoding. All can be written. Its limits are low, so that a client has to split its requests.
 * Its methods are 1:add, 1:raise, which makes an event of a severity, and 1:alarm, which starts or ends a condition. */
#include <open62541/plugin/accesscontrol_default.h>
#include <open62541/server.h>
#include <open62541/server_config_default.h>
#include <stddef.h>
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

typedef struct {
    UA_String name;
    UA_Double speed;
    UA_ServerState mode;
    UA_Range limits;
    size_t readings_size;
    UA_Float *readings;
    UA_String *note;
    UA_UInt32 *serial;
} Pump;

#define AFTER(field, before, type) (UA_Byte)(offsetof(Pump, field) - offsetof(Pump, before) - sizeof(type))

static UA_DataTypeMember pump_members[7];
static UA_DataType pump_type;
static UA_DataTypeArray pump_types = {NULL, 1, &pump_type, false};

static void describe_pump(void) {
    const UA_DataTypeMember members[7] = {
        {UA_TYPENAME("Name") &UA_TYPES[UA_TYPES_STRING], 0, false, false},
        {UA_TYPENAME("Speed") &UA_TYPES[UA_TYPES_DOUBLE], AFTER(speed, name, UA_String), false, false},
        {UA_TYPENAME("Mode") &UA_TYPES[UA_TYPES_SERVERSTATE], AFTER(mode, speed, UA_Double), false, false},
        {UA_TYPENAME("Limits") &UA_TYPES[UA_TYPES_RANGE], AFTER(limits, mode, UA_ServerState), false, false},
        {UA_TYPENAME("Readings") &UA_TYPES[UA_TYPES_FLOAT], AFTER(readings_size, limits, UA_Range), true, false},
        {UA_TYPENAME("Note") &UA_TYPES[UA_TYPES_STRING], AFTER(note, readings, void *), false, true},
        {UA_TYPENAME("Serial") &UA_TYPES[UA_TYPES_UINT32], AFTER(serial, note, void *), false, true},
    };
    memcpy(pump_members, members, sizeof(members));
    pump_type = (UA_DataType){
        UA_TYPENAME("PumpType") {1, UA_NODEIDTYPE_NUMERIC, {3000}}, {1, UA_NODEIDTYPE_NUMERIC, {3001}},
        {1, UA_NODEIDTYPE_NUMERIC, {3002}}, sizeof(Pump), UA_DATATYPEKIND_OPTSTRUCT, false, false, 7, pump_members};
}

static UA_StatusCode add_pump(UA_Server *server, UA_NodeId folder) {
    UA_DataTypeAttributes type = UA_DataTypeAttributes_default;
    type.displayName = UA_LOCALIZEDTEXT("", "PumpType");
    UA_StatusCode status = UA_Server_addDataTypeNode(
        server, pump_type.typeId, UA_NS0ID(STRUCTURE), UA_NS0ID(HASSUBTYPE), UA_QUALIFIEDNAME(1, "PumpType"), type, NULL, NULL);
    if(status != UA_STATUSCODE_GOOD) return status;
    UA_Float readings[2] = {1.0f, 2.0f};
    UA_UInt32 serial = 7;
    Pump value = {UA_STRING("P1"), 1.5, UA_SERVERSTATE_FAILED, {0.0, 9.0}, 2, readings, NULL, &serial};
    UA_VariableAttributes pump = UA_VariableAttributes_default;
    pump.displayName = UA_LOCALIZEDTEXT("", "Pump");
    pump.dataType = pump_type.typeId;
    pump.valueRank = UA_VALUERANK_SCALAR;
    pump.accessLevel = UA_ACCESSLEVELMASK_READ | UA_ACCESSLEVELMASK_WRITE;
    UA_Variant_setScalar(&pump.value, &value, &pump_type);
    return UA_Server_addVariableNode(
        server, UA_NODEID_STRING(1, "Pump"), folder, UA_NS0ID(HASCOMPONENT), UA_QUALIFIEDNAME(1, "Pump"),
        UA_NS0ID(BASEDATAVARIABLETYPE), pump, NULL, NULL);
}

/* A Double from 0 to 200, for percent deadbands. */
static UA_StatusCode add_load(UA_Server *server, UA_NodeId folder) {
    UA_Double start = 0;
    UA_VariableAttributes load = UA_VariableAttributes_default;
    load.displayName = UA_LOCALIZEDTEXT("", "Load");
    load.accessLevel = UA_ACCESSLEVELMASK_READ | UA_ACCESSLEVELMASK_WRITE;
    load.dataType = UA_TYPES[UA_TYPES_DOUBLE].typeId;
    UA_Variant_setScalar(&load.value, &start, &UA_TYPES[UA_TYPES_DOUBLE]);
    UA_StatusCode status = UA_Server_addVariableNode(
        server, UA_NODEID_STRING(1, "Load"), folder, UA_NS0ID(HASCOMPONENT), UA_QUALIFIEDNAME(1, "Load"),
        UA_NS0ID(BASEDATAVARIABLETYPE), load, NULL, NULL);
    if(status != UA_STATUSCODE_GOOD) return status;
    UA_Range range = {0, 200};
    UA_VariableAttributes unit = UA_VariableAttributes_default;
    unit.displayName = UA_LOCALIZEDTEXT("", "EURange");
    unit.dataType = UA_TYPES[UA_TYPES_RANGE].typeId;
    UA_Variant_setScalar(&unit.value, &range, &UA_TYPES[UA_TYPES_RANGE]);
    return UA_Server_addVariableNode(
        server, UA_NODEID_STRING(1, "LoadRange"), UA_NODEID_STRING(1, "Load"), UA_NS0ID(HASPROPERTY), UA_QUALIFIEDNAME(0, "EURange"),
        UA_NS0ID(PROPERTYTYPE), unit, NULL, NULL);
}

static const UA_NodeId raised_type = {1, UA_NODEIDTYPE_NUMERIC, {3100}};
static UA_NodeId heat;

#define CALLBACK_ARGUMENTS                                                                                                                  \
    UA_Server *server, const UA_NodeId *session, void *session_context, const UA_NodeId *method, void *method_context,                      \
        const UA_NodeId *object, void *object_context, size_t inputs, const UA_Variant *in, size_t outputs, UA_Variant *out

static UA_StatusCode on_add(CALLBACK_ARGUMENTS) {
    UA_Int32 sum = (UA_Int32)(*(UA_UInt32 *)in[0].data + *(UA_UInt32 *)in[1].data);
    return UA_Variant_setScalarCopy(out, &sum, &UA_TYPES[UA_TYPES_INT32]);
}

static UA_StatusCode on_raise(CALLBACK_ARGUMENTS) {
    return UA_Server_createEvent(
        server, UA_NS0ID(SERVER), raised_type, *(UA_UInt16 *)in[0].data, UA_LOCALIZEDTEXT("", "raised"), NULL, NULL, NULL);
}

static UA_StatusCode set_state(UA_Server *server, char *field, UA_Boolean on) {
    UA_Variant value;
    UA_Variant_setScalar(&value, &on, &UA_TYPES[UA_TYPES_BOOLEAN]);
    return UA_Server_setConditionVariableFieldProperty(server, heat, &value, UA_QUALIFIEDNAME(0, field), UA_QUALIFIEDNAME(0, "Id"));
}

static UA_StatusCode on_alarm(CALLBACK_ARGUMENTS) {
    UA_Boolean on = *(UA_Boolean *)in[0].data;
    UA_DateTime now = UA_DateTime_now();
    UA_Server_writeObjectProperty_scalar(server, heat, UA_QUALIFIEDNAME(0, "Time"), &now, &UA_TYPES[UA_TYPES_DATETIME]);
    UA_Server_writeObjectProperty_scalar(server, heat, UA_QUALIFIEDNAME(0, "Retain"), &on, &UA_TYPES[UA_TYPES_BOOLEAN]);
    UA_StatusCode status = set_state(server, "ActiveState", on);
    return status == UA_STATUSCODE_GOOD && !on ? UA_Server_triggerConditionEvent(server, heat, UA_NS0ID(SERVER), NULL) : status;
}

static UA_Argument argument(char *name, size_t type) {
    UA_Argument a;
    UA_Argument_init(&a);
    a.name = UA_STRING(name);
    a.dataType = UA_TYPES[type].typeId;
    a.valueRank = UA_VALUERANK_SCALAR;
    return a;
}

static UA_StatusCode add_method(
    UA_Server *server, UA_NodeId folder, char *name, UA_MethodCallback run, size_t inputs, const UA_Argument *in, size_t outputs, const UA_Argument *out) {
    UA_MethodAttributes method = UA_MethodAttributes_default;
    method.displayName = UA_LOCALIZEDTEXT("", name);
    method.executable = method.userExecutable = true;
    return UA_Server_addMethodNode(
        server, UA_NODEID_STRING(1, name), folder, UA_NS0ID(HASCOMPONENT), UA_QUALIFIEDNAME(1, name), method, run, inputs, in, outputs, out,
        NULL, NULL);
}

static UA_StatusCode add_methods(UA_Server *server, UA_NodeId folder) {
    UA_ObjectTypeAttributes raised = UA_ObjectTypeAttributes_default;
    raised.displayName = UA_LOCALIZEDTEXT("", "RaisedType");
    UA_StatusCode status = UA_Server_addObjectTypeNode(
        server, raised_type, UA_NS0ID(BASEEVENTTYPE), UA_NS0ID(HASSUBTYPE), UA_QUALIFIEDNAME(1, "RaisedType"), raised, NULL, NULL);
    status |= UA_Server_createCondition(
        server, UA_NODEID_NULL, UA_NS0ID(OFFNORMALALARMTYPE), UA_QUALIFIEDNAME(0, "Heat"), UA_NS0ID(SERVER), UA_NODEID_NULL, &heat);
    UA_UInt16 severity_of_heat = 800;
    UA_Server_writeObjectProperty_scalar(server, heat, UA_QUALIFIEDNAME(0, "Severity"), &severity_of_heat, &UA_TYPES[UA_TYPES_UINT16]);
    status |= set_state(server, "EnabledState", true);
    UA_Argument sum_in[2] = {argument("a", UA_TYPES_INT32), argument("b", UA_TYPES_INT32)}, sum = argument("sum", UA_TYPES_INT32);
    UA_Argument severity = argument("severity", UA_TYPES_UINT16), on = argument("on", UA_TYPES_BOOLEAN);
    status |= add_method(server, folder, "add", on_add, 2, sum_in, 1, &sum);
    status |= add_method(server, folder, "raise", on_raise, 1, &severity, 0, NULL);
    status |= add_method(server, folder, "alarm", on_alarm, 1, &on, 0, NULL);
    return status;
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
    status = UA_Server_addVariableNode(
        server, UA_NODEID_STRING(1, "Level"), folder, UA_NS0ID(HASCOMPONENT), UA_QUALIFIEDNAME(1, "Level"),
        UA_NS0ID(BASEDATAVARIABLETYPE), level, NULL, NULL);
    if(status != UA_STATUSCODE_GOOD) return status;
    UA_Int32 numbers[10] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9};
    UA_UInt32 length = 10;
    UA_VariableAttributes series = level;
    series.displayName = UA_LOCALIZEDTEXT("", "Series");
    series.valueRank = UA_VALUERANK_ONE_DIMENSION;
    series.arrayDimensions = &length;
    series.arrayDimensionsSize = 1;
    UA_Variant_setArray(&series.value, numbers, 10, &UA_TYPES[UA_TYPES_INT32]);
    status = UA_Server_addVariableNode(
        server, UA_NODEID_STRING(1, "Series"), folder, UA_NS0ID(HASCOMPONENT), UA_QUALIFIEDNAME(1, "Series"),
        UA_NS0ID(BASEDATAVARIABLETYPE), series, NULL, NULL);
    if(status == UA_STATUSCODE_GOOD) status = add_load(server, folder);
    if(status == UA_STATUSCODE_GOOD) status = add_methods(server, folder);
    return status == UA_STATUSCODE_GOOD ? add_pump(server, folder) : status;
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
    describe_pump();
    config->customDataTypes = &pump_types;
    status = add_nodes(server);
    /* Only now, because making a condition needs more itself. */
    config->maxNodesPerRead = 10;
    config->maxNodesPerWrite = 2;
    config->maxNodesPerBrowse = 3;
    config->maxNodesPerTranslateBrowsePathsToNodeIds = 2;
    config->maxReferencesPerNode = 4;
    config->maxNodesPerRegisterNodes = 2;
    if(status == UA_STATUSCODE_GOOD) status = UA_Server_runUntilInterrupt(server);
    UA_Server_delete(server);
    return status == UA_STATUSCODE_GOOD ? 0 : 1;
}
