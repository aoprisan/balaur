import static org.eclipse.milo.opcua.stack.core.types.builtin.unsigned.Unsigned.uint;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import org.eclipse.milo.opcua.sdk.client.OpcUaClient;
import org.eclipse.milo.opcua.sdk.client.subscriptions.OpcUaMonitoredItem;
import org.eclipse.milo.opcua.sdk.client.subscriptions.OpcUaSubscription;
import org.eclipse.milo.opcua.stack.core.types.builtin.DataValue;
import org.eclipse.milo.opcua.stack.core.types.builtin.NodeId;
import org.eclipse.milo.opcua.stack.core.types.builtin.Variant;
import org.eclipse.milo.opcua.stack.core.types.enumerated.MonitoringMode;

/** Milo's subscriptions with balaur's server (interop/server). Usage: MiloSubscriptions URL */
public class MiloSubscriptions {
    static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
    }

    static List<Integer> until(BlockingQueue<Integer> heard, int last) throws Exception {
        List<Integer> out = new ArrayList<>();
        while (true) {
            Integer v = heard.poll(5, TimeUnit.SECONDS);
            check(v != null, "no " + last + ", only " + out);
            out.add(v);
            if (v == last) return out;
        }
    }

    public static void main(String[] args) throws Exception {
        OpcUaClient client = OpcUaClient.create(args[0]);
        client.connect();
        NodeId level = new NodeId(1, "level");
        BlockingQueue<Integer> heard = new LinkedBlockingQueue<>();

        client.writeValues(List.of(level), List.of(DataValue.valueOnly(new Variant(0))));
        OpcUaSubscription subscription = new OpcUaSubscription(client, 100.0);
        subscription.create();
        OpcUaMonitoredItem item = OpcUaMonitoredItem.newDataItem(level);
        item.setSamplingInterval(50.0);
        item.setQueueSize(uint(10));
        item.setDataValueListener((i, v) -> heard.add((Integer) v.getValue().getValue()));
        subscription.addMonitoredItem(item);
        subscription.synchronizeMonitoredItems();
        until(heard, 0);
        for (int n = 1; n <= 20; n++) {
            check(client.writeValues(List.of(level), List.of(DataValue.valueOnly(new Variant(n)))).get(0).isGood(), "write");
            check(until(heard, n).equals(List.of(n)), "change " + n);
        }
        System.out.println("  Milo, every change in its turn: ok");

        subscription.setMonitoringMode(MonitoringMode.Sampling, List.of(item));
        client.writeValues(List.of(level), List.of(DataValue.valueOnly(new Variant(30))));
        check(heard.poll(700, TimeUnit.MILLISECONDS) == null, "sampling only");
        subscription.setMonitoringMode(MonitoringMode.Reporting, List.of(item));
        check(until(heard, 30).equals(List.of(30)), "reporting again");
        subscription.setPublishingInterval(500.0);
        subscription.modify();
        client.writeValues(List.of(level), List.of(DataValue.valueOnly(new Variant(31))));
        check(until(heard, 31).equals(List.of(31)), "after a change of the interval");
        System.out.println("  Milo, modes and a new interval: ok");

        subscription.delete();
        client.disconnect();
        System.out.println("  Milo, delete and disconnect: ok");
        System.exit(0);
    }
}
