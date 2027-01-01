// open62541's events with balaur's server (interop/server). Usage: open62541_events URL
#include <open62541/client_config_default.h>
#include <open62541/client_highlevel.h>
#include <open62541/client_subscriptions.h>
#include <stdio.h>
#include <string.h>

static UA_UInt16 heard[100];
static size_t count;
static int wrong;
static UA_ByteString alarm_id;
static UA_NodeId condition;
static UA_Boolean acked;
static size_t alarms;

static int failed(const char *what, UA_StatusCode code) {
    fprintf(stderr, "  open62541, %s: %s\n", what, UA_StatusCode_name(code));
    for (size_t i = 0; i < count; i++) fprintf(stderr, "%u ", heard[i]);
    return 1;
}

static void event(UA_Client *c, UA_UInt32 s, void *sc, UA_UInt32 m, void *mc, const UA_KeyValueMap fields) {
    (void)c, (void)s, (void)sc, (void)m, (void)mc;
    if (fields.mapSize != 3) { wrong++; return; }
    UA_Variant *f[3] = {&fields.map[0].value, &fields.map[1].value, &fields.map[2].value};
    if (count == 100 || !UA_Variant_hasScalarType(f[0], &UA_TYPES[UA_TYPES_UINT16]) || !UA_Variant_hasScalarType(f[1], &UA_TYPES[UA_TYPES_LOCALIZEDTEXT])
        || !UA_Variant_hasScalarType(f[2], &UA_TYPES[UA_TYPES_BYTESTRING]) || ((UA_ByteString *)f[2]->data)->length != 16) { wrong++; return; }
    heard[count++] = *(UA_UInt16 *)f[0]->data;
}

static void alarm(UA_Client *c, UA_UInt32 s, void *sc, UA_UInt32 m, void *mc, const UA_KeyValueMap fields) {
    (void)c, (void)s, (void)sc, (void)m, (void)mc;
    if (fields.mapSize != 3) return;
    UA_Variant *f[3] = {&fields.map[0].value, &fields.map[1].value, &fields.map[2].value};
    if (!UA_Variant_hasScalarType(f[1], &UA_TYPES[UA_TYPES_NODEID])) return;
    UA_ByteString_clear(&alarm_id);
    UA_NodeId_clear(&condition);
    UA_ByteString_copy((UA_ByteString *)f[0]->data, &alarm_id);
    UA_NodeId_copy((UA_NodeId *)f[1]->data, &condition);
    acked = UA_Variant_hasScalarType(f[2], &UA_TYPES[UA_TYPES_BOOLEAN]) && *(UA_Boolean *)f[2]->data;
    alarms++;
}

static UA_SimpleAttributeOperand field(UA_UInt32 type, char *name, char *below, UA_UInt32 attribute) {
    UA_SimpleAttributeOperand f;
    UA_SimpleAttributeOperand_init(&f);
    f.typeDefinitionId = UA_NODEID_NUMERIC(0, type);
    f.attributeId = attribute;
    f.browsePathSize = name ? (below ? 2 : 1) : 0;
    if (!name) return f;
    f.browsePath = (UA_QualifiedName *)UA_Array_new(2, &UA_TYPES[UA_TYPES_QUALIFIEDNAME]);
    f.browsePath[0] = UA_QUALIFIEDNAME(0, name);
    if (below) f.browsePath[1] = UA_QUALIFIEDNAME(0, below);
    return f;
}

static UA_StatusCode call(UA_Client *client, UA_NodeId object, UA_NodeId method, size_t n, UA_Variant *in) {
    return UA_Client_call(client, object, method, n, in, NULL, NULL);
}

static UA_StatusCode raise_it(UA_Client *client, UA_UInt16 n) {
    UA_Variant v;
    UA_Variant_init(&v);
    UA_Variant_setScalar(&v, &n, &UA_TYPES[UA_TYPES_UINT16]);
    return call(client, UA_NODEID_STRING(1, "numbers"), UA_NODEID_STRING(1, "raise"), 1, &v);
}

static UA_StatusCode set_alarm(UA_Client *client, UA_Boolean b) {
    UA_Variant v;
    UA_Variant_init(&v);
    UA_Variant_setScalar(&v, &b, &UA_TYPES[UA_TYPES_BOOLEAN]);
    return call(client, UA_NODEID_STRING(1, "numbers"), UA_NODEID_STRING(1, "alarm"), 1, &v);
}

static UA_StatusCode remark(UA_Client *client, UA_UInt32 method) {
    UA_LocalizedText comment = UA_LOCALIZEDTEXT("en", "open62541");
    UA_Variant in[2];
    UA_Variant_init(&in[0]);
    UA_Variant_init(&in[1]);
    UA_Variant_setScalar(&in[0], &alarm_id, &UA_TYPES[UA_TYPES_BYTESTRING]);
    UA_Variant_setScalar(&in[1], &comment, &UA_TYPES[UA_TYPES_LOCALIZEDTEXT]);
    return call(client, condition, UA_NODEID_NUMERIC(0, method), 2, in);
}

static int until(UA_Client *client, size_t *what, size_t wanted) {
    for (int i = 0; i < 100 && *what < wanted; i++)
        if (UA_Client_run_iterate(client, 50) != UA_STATUSCODE_GOOD) return 0;
    return *what == wanted;
}

static UA_MonitoredItemCreateResult watch(UA_Client *client, UA_UInt32 subscription, UA_EventFilter *filter, UA_Client_EventNotificationCallback f) {
    UA_MonitoredItemCreateRequest item = UA_MonitoredItemCreateRequest_default(UA_NODEID_NUMERIC(0, UA_NS0ID_SERVER));
    item.itemToMonitor.attributeId = UA_ATTRIBUTEID_EVENTNOTIFIER;
    item.requestedParameters.queueSize = 100;
    item.requestedParameters.filter.encoding = UA_EXTENSIONOBJECT_DECODED;
    item.requestedParameters.filter.content.decoded.data = filter;
    item.requestedParameters.filter.content.decoded.type = &UA_TYPES[UA_TYPES_EVENTFILTER];
    return UA_Client_MonitoredItems_createEvent(client, subscription, UA_TIMESTAMPSTORETURN_BOTH, item, NULL, f, NULL);
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    UA_Client *client = UA_Client_new();
    UA_ClientConfig_setDefault(UA_Client_getConfig(client));
    UA_StatusCode code = UA_Client_connect(client, argv[1]);
    if (code != UA_STATUSCODE_GOOD) return failed("connect", code);
    UA_CreateSubscriptionRequest request = UA_CreateSubscriptionRequest_default();
    request.requestedPublishingInterval = 100;
    UA_CreateSubscriptionResponse made = UA_Client_Subscriptions_create(client, request, NULL, NULL, NULL);
    if (made.responseHeader.serviceResult != UA_STATUSCODE_GOOD) return failed("create", made.responseHeader.serviceResult);

    // The language for filters is open62541's own; on the way it's a select and a where clause.
    UA_EventFilter filter;
    UA_EventFilter_init(&filter);
    UA_String text = UA_STRING("SELECT /Severity, /Message, /EventId WHERE /Severity >= UInt16 500 && /Message Like \"Number [6-9]%\"");
    code = UA_EventFilter_parse(&filter, text, NULL);
    if (code != UA_STATUSCODE_GOOD) return failed("filter", code);
    UA_MonitoredItemCreateResult r = watch(client, made.subscriptionId, &filter, event);
    if (r.statusCode != UA_STATUSCODE_GOOD || r.revisedQueueSize != 100) return failed("item", r.statusCode);
    UA_UInt16 all[] = {600, 100, 500, 999, 899, 1000};
    for (size_t i = 0; i < 6; i++)
        if ((code = raise_it(client, all[i])) != UA_STATUSCODE_GOOD) return failed("raise", code);
    if (!until(client, &count, 3) || wrong || heard[0] != 600 || heard[1] != 999 || heard[2] != 899) return failed("events", UA_STATUSCODE_BADUNEXPECTEDERROR);
    printf("  open62541, events with a filter: ok\n");

    UA_SimpleAttributeOperand fields[3] = {
        field(UA_NS0ID_BASEEVENTTYPE, "EventId", NULL, UA_ATTRIBUTEID_VALUE), field(UA_NS0ID_CONDITIONTYPE, NULL, NULL, UA_ATTRIBUTEID_NODEID),
        field(UA_NS0ID_ACKNOWLEDGEABLECONDITIONTYPE, "AckedState", "Id", UA_ATTRIBUTEID_VALUE),
    };
    UA_EventFilter conditions;
    UA_EventFilter_init(&conditions);
    conditions.selectClauses = fields;
    conditions.selectClausesSize = 3;
    r = watch(client, made.subscriptionId, &conditions, alarm);
    if (r.statusCode != UA_STATUSCODE_GOOD) return failed("alarm item", r.statusCode);
    if ((code = set_alarm(client, true)) != UA_STATUSCODE_GOOD || !until(client, &alarms, 1) || acked) return failed("alarm", code);
    if ((code = remark(client, 9111)) != UA_STATUSCODE_GOOD || !until(client, &alarms, 2) || !acked) return failed("acknowledge", code);
    if (remark(client, 9111) != UA_STATUSCODE_BADCONDITIONBRANCHALREADYACKED) return failed("acknowledge twice", UA_STATUSCODE_BADUNEXPECTEDERROR);
    if ((code = remark(client, 9113)) != UA_STATUSCODE_GOOD || !until(client, &alarms, 3)) return failed("confirm", code);
    if ((code = set_alarm(client, false)) != UA_STATUSCODE_GOOD || !until(client, &alarms, 4)) return failed("end", code);
    printf("  open62541, an alarm, acknowledged and confirmed: ok\n");
    UA_Client_disconnect(client);
    UA_Client_delete(client);
    return 0;
}
