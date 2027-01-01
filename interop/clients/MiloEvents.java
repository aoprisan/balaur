import static org.eclipse.milo.opcua.stack.core.types.builtin.unsigned.Unsigned.uint;
import static org.eclipse.milo.opcua.stack.core.types.builtin.unsigned.Unsigned.ushort;

import java.util.List;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import org.eclipse.milo.opcua.sdk.client.OpcUaClient;
import org.eclipse.milo.opcua.sdk.client.subscriptions.OpcUaMonitoredItem;
import org.eclipse.milo.opcua.sdk.client.subscriptions.OpcUaSubscription;
import org.eclipse.milo.opcua.stack.core.NodeIds;
import org.eclipse.milo.opcua.stack.core.AttributeId;
import org.eclipse.milo.opcua.stack.core.types.builtin.ByteString;
import org.eclipse.milo.opcua.stack.core.types.builtin.LocalizedText;
import org.eclipse.milo.opcua.stack.core.types.builtin.NodeId;
import org.eclipse.milo.opcua.stack.core.types.builtin.QualifiedName;
import org.eclipse.milo.opcua.stack.core.types.builtin.Variant;
import org.eclipse.milo.opcua.stack.core.types.structured.CallMethodRequest;
import org.eclipse.milo.opcua.stack.core.types.structured.ContentFilter;
import org.eclipse.milo.opcua.stack.core.types.structured.ContentFilterElement;
import org.eclipse.milo.opcua.stack.core.types.structured.EventFilter;
import org.eclipse.milo.opcua.stack.core.types.structured.SimpleAttributeOperand;

/** Milo's events and alarms with balaur's server (interop/server). Usage: MiloEvents URL */
public class MiloEvents {
    static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
    }

    static OpcUaClient client;

    static void call(NodeId object, NodeId method, Variant... arguments) throws Exception {
        var r = client.call(List.of(new CallMethodRequest(object, method, arguments))).getResults()[0];
        check(r.getStatusCode().isGood(), method + ": " + r.getStatusCode());
    }

    static SimpleAttributeOperand field(NodeId type, AttributeId attribute, String... path) {
        QualifiedName[] names = new QualifiedName[path.length];
        for (int i = 0; i < path.length; i++) names[i] = new QualifiedName(0, path[i]);
        return new SimpleAttributeOperand(type, names, attribute.uid(), null);
    }

    static Variant[] next(BlockingQueue<Variant[]> heard, String what) throws Exception {
        Variant[] e = heard.poll(5, TimeUnit.SECONDS);
        check(e != null, "no " + what);
        return e;
    }

    public static void main(String[] args) throws Exception {
        client = OpcUaClient.create(args[0]);
        client.connect();
        NodeId numbers = new NodeId(1, "numbers");
        OpcUaSubscription subscription = new OpcUaSubscription(client, 100.0);
        subscription.create();

        var base = NodeIds.BaseEventType;
        EventFilter filter = new EventFilter(new SimpleAttributeOperand[] {
            field(base, AttributeId.Value, "EventId"), field(base, AttributeId.Value, "EventType"), field(base, AttributeId.Value, "Severity"),
            field(NodeIds.ConditionType, AttributeId.NodeId), field(NodeIds.ConditionType, AttributeId.Value, "Retain"),
            field(NodeIds.AcknowledgeableConditionType, AttributeId.Value, "AckedState", "Id"),
        }, new ContentFilter(new ContentFilterElement[0]));
        BlockingQueue<Variant[]> heard = new LinkedBlockingQueue<>();
        OpcUaMonitoredItem item = OpcUaMonitoredItem.newEventItem(NodeIds.Server, filter);
        item.setQueueSize(uint(100));
        item.setEventValueListener((i, fields) -> heard.add(fields));
        subscription.addMonitoredItem(item);
        subscription.synchronizeMonitoredItems();

        for (int n : new int[] {1, 1000}) call(numbers, new NodeId(1, "raise"), new Variant(ushort(n)));
        for (int n : new int[] {1, 1000}) {
            Variant[] e = next(heard, "event");
            check(e.length == 6 && e[2].getValue().equals(ushort(n)) && e[1].getValue().equals(new NodeId(1, "NumberEventType")) && e[3].isNull(), "event " + n);
        }
        System.out.println("  Milo, events: ok");

        call(numbers, new NodeId(1, "alarm"), new Variant(true));
        Variant[] first = next(heard, "alarm");
        check(first[4].getValue().equals(true) && first[5].getValue().equals(false), "alarm");
        call(NodeIds.ConditionType, NodeIds.ConditionType_ConditionRefresh, new Variant(subscription.getSubscriptionId().orElseThrow()));
        check(next(heard, "start")[1].getValue().equals(NodeIds.RefreshStartEventType), "start");
        Variant[] again = next(heard, "the alarm again");
        check(again[0].getValue().equals(first[0].getValue()), "the same event");
        check(next(heard, "end")[1].getValue().equals(NodeIds.RefreshEndEventType), "end");
        NodeId stuck = (NodeId) first[3].getValue();
        Variant comment = new Variant(new LocalizedText("en", "Milo"));
        call(stuck, NodeIds.AcknowledgeableConditionType_Acknowledge, new Variant((ByteString) first[0].getValue()), comment);
        Variant[] acked = next(heard, "acknowledged");
        check(acked[5].getValue().equals(true), "acknowledged");
        call(stuck, NodeIds.AcknowledgeableConditionType_Confirm, new Variant((ByteString) acked[0].getValue()), comment);
        next(heard, "confirmed");
        call(numbers, new NodeId(1, "alarm"), new Variant(false));
        check(next(heard, "end")[4].getValue().equals(false), "over");
        System.out.println("  Milo, an alarm, refresh, acknowledge and confirm: ok");

        subscription.delete();
        client.disconnect();
        System.exit(0);
    }
}
