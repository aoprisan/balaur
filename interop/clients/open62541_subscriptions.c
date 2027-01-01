// open62541's subscriptions with balaur's server (interop/server). Usage: open62541_subscriptions URL
#include <open62541/client_config_default.h>
#include <open62541/client_highlevel.h>
#include <open62541/client_subscriptions.h>
#include <stdio.h>

static UA_Int32 heard[100];
static UA_Boolean marked[100];
static size_t count;
static int gone;

static int failed(const char *what, UA_StatusCode code) {
    fprintf(stderr, "  open62541, %s: %s\n", what, UA_StatusCode_name(code));
    for (size_t i = 0; i < count; i++) fprintf(stderr, "%d ", heard[i]);
    return 1;
}

static void changed(UA_Client *c, UA_UInt32 s, void *sc, UA_UInt32 m, void *mc, UA_DataValue *v) {
    (void)c, (void)s, (void)sc, (void)m, (void)mc;
    if (count == 100 || !UA_Variant_hasScalarType(&v->value, &UA_TYPES[UA_TYPES_INT32])) return;
    marked[count] = v->hasStatus && (v->status & 0x80);
    heard[count++] = *(UA_Int32 *)v->value.data;
}

static void deleted(UA_Client *c, UA_UInt32 s, void *sc) { (void)c, (void)s, (void)sc; gone++; }

static UA_StatusCode put(UA_Client *client, UA_Int32 x) {
    UA_Variant v;
    UA_Variant_init(&v);
    UA_Variant_setScalar(&v, &x, &UA_TYPES[UA_TYPES_INT32]);
    return UA_Client_writeValueAttribute(client, UA_NODEID_STRING(1, "level"), &v);
}

static int until(UA_Client *client, UA_Int32 last) {
    for (int i = 0; i < 100; i++) {
        if (count && heard[count - 1] == last) return 1;
        if (UA_Client_run_iterate(client, 50) != UA_STATUSCODE_GOOD) return 0;
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    UA_Client *client = UA_Client_new();
    UA_ClientConfig_setDefault(UA_Client_getConfig(client));
    UA_StatusCode code = UA_Client_connect(client, argv[1]);
    if (code != UA_STATUSCODE_GOOD || (code = put(client, 0)) != UA_STATUSCODE_GOOD) return failed("connect", code);

    UA_CreateSubscriptionRequest request = UA_CreateSubscriptionRequest_default();
    request.requestedPublishingInterval = 100;
    UA_CreateSubscriptionResponse made = UA_Client_Subscriptions_create(client, request, NULL, NULL, deleted);
    if (made.responseHeader.serviceResult != UA_STATUSCODE_GOOD) return failed("create", made.responseHeader.serviceResult);
    UA_MonitoredItemCreateRequest item = UA_MonitoredItemCreateRequest_default(UA_NODEID_STRING(1, "level"));
    item.requestedParameters.samplingInterval = 50;
    item.requestedParameters.queueSize = 10;
    UA_MonitoredItemCreateResult watched =
        UA_Client_MonitoredItems_createDataChange(client, made.subscriptionId, UA_TIMESTAMPSTORETURN_BOTH, item, NULL, changed, NULL);
    if (watched.statusCode != UA_STATUSCODE_GOOD || watched.revisedQueueSize != 10) return failed("item", watched.statusCode);
    for (UA_Int32 n = 1; n <= 20; n++) {
        if (!until(client, n - 1)) return failed("waiting", UA_STATUSCODE_BADTIMEOUT);
        if ((code = put(client, n)) != UA_STATUSCODE_GOOD) return failed("write", code);
    }
    if (!until(client, 20) || count != 21) return failed("waiting", UA_STATUSCODE_BADTIMEOUT);
    printf("  open62541, every change in its turn: ok\n");

    // A short queue and a slow subscription.
    UA_ModifyMonitoredItemsRequest change;
    UA_ModifyMonitoredItemsRequest_init(&change);
    UA_MonitoredItemModifyRequest one;
    UA_MonitoredItemModifyRequest_init(&one);
    one.monitoredItemId = watched.monitoredItemId;
    one.requestedParameters = item.requestedParameters;
    one.requestedParameters.queueSize = 2;
    change.subscriptionId = made.subscriptionId;
    change.itemsToModify = &one;
    change.itemsToModifySize = 1;
    UA_ModifyMonitoredItemsResponse result = UA_Client_MonitoredItems_modify(client, change);
    if (result.resultsSize != 1 || result.results[0].statusCode != UA_STATUSCODE_GOOD) return failed("modify item", result.responseHeader.serviceResult);
    UA_ModifyMonitoredItemsResponse_clear(&result);
    UA_ModifySubscriptionRequest slower;
    UA_ModifySubscriptionRequest_init(&slower);
    slower.subscriptionId = made.subscriptionId;
    slower.requestedPublishingInterval = 1500;
    slower.requestedLifetimeCount = 100;
    slower.requestedMaxKeepAliveCount = 5;
    UA_ModifySubscriptionResponse modified = UA_Client_Subscriptions_modify(client, slower);
    if (modified.revisedPublishingInterval != 1500) return failed("modify", modified.responseHeader.serviceResult);
    count = 0;
    for (UA_Int32 n = 30; n < 38; n++) {
        if ((code = put(client, n)) != UA_STATUSCODE_GOOD) return failed("write", code);
        UA_Client_run_iterate(client, 100);
    }
    if (!until(client, 37) || count != 2 || !marked[0] || marked[1]) return failed("overflow", UA_STATUSCODE_BADUNEXPECTEDERROR);
    printf("  open62541, overflow and modify: ok\n");

    code = UA_Client_Subscriptions_deleteSingle(client, made.subscriptionId);
    if (code != UA_STATUSCODE_GOOD || gone != 1) return failed("delete", code);
    code = UA_Client_disconnect(client);
    UA_Client_delete(client);
    if (code != UA_STATUSCODE_GOOD) return failed("disconnect", code);
    printf("  open62541, delete and disconnect: ok\n");
    return 0;
}
