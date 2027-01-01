// Eclipse Milo as the client of balaur's server (interop/server). Usage: java -cp LIBS MiloSession.java URL
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import org.eclipse.milo.opcua.sdk.client.OpcUaClient;
import org.eclipse.milo.opcua.stack.core.NodeIds;
import org.eclipse.milo.opcua.stack.core.StatusCodes;
import org.eclipse.milo.opcua.stack.core.types.builtin.*;
import org.eclipse.milo.opcua.stack.core.types.enumerated.*;
import org.eclipse.milo.opcua.stack.core.types.structured.*;
import static org.eclipse.milo.opcua.stack.core.types.builtin.unsigned.Unsigned.uint;

public class MiloSession {
    static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

    public static void main(String[] args) throws Exception {
        OpcUaClient client = OpcUaClient.create(args[0]);
        client.connect();
        System.out.println("  Milo, session: ok");

        NodeId many = new NodeId(1, "many");
        var description = new BrowseDescription(many, BrowseDirection.Forward, NodeIds.HierarchicalReferences, true, uint(0), uint(63));
        var names = new HashSet<String>();
        BrowseResult r = client.browse(new ViewDescription(NodeId.NULL_VALUE, DateTime.MIN_VALUE, uint(0)), uint(900), List.of(description)).getResults()[0];
        int pages = 1;
        while (true) {
            check(r.getStatusCode().isGood(), "browse: " + r.getStatusCode());
            for (ReferenceDescription d : r.getReferences()) names.add(d.getBrowseName().name());
            if (r.getContinuationPoint() == null || r.getContinuationPoint().isNull()) break;
            r = client.browseNext(false, List.of(r.getContinuationPoint())).getResults()[0];
            pages++;
        }
        check(names.size() == 3000 && pages == 4, names.size() + " in " + pages + " pages");
        check(client.getAddressSpace().browseNodes(NodeIds.ObjectsFolder).size() >= 2, "objects");
        System.out.println("  Milo, browse: ok, 3000 in " + pages + " pages");

        NodeId level = new NodeId(1, "level");
        List<StatusCode> written = client.writeValues(List.of(level, level, new NodeId(1, "name")), List.of(
            DataValue.valueOnly(new Variant(77)), DataValue.valueOnly(new Variant("x")), DataValue.valueOnly(new Variant("x"))));
        check(written.get(0).isGood() && written.get(1).getValue() == StatusCodes.Bad_TypeMismatch
            && written.get(2).getValue() == StatusCodes.Bad_NotWritable, "write: " + written);
        List<DataValue> got = client.readValues(0, TimestampsToReturn.Both, List.of(level, new NodeId(1, "name"), NodeIds.Server_ServerStatus, new NodeId(1, "matrix")));
        check(got.get(0).getValue().getValue().equals(77) && got.get(1).getValue().getValue().equals("Zählwerk"), "read: " + got);
        check(got.get(0).getSourceTime() != null && got.get(0).getServerTime() != null, "times");
        var status = (ServerStatusDataType) ((ExtensionObject) got.get(2).getValue().getValue()).decode(client.getStaticEncodingContext());
        check(status.getState() == ServerState.Running, "status: " + status);
        System.out.println("  Milo, read and write: ok, matrix " + got.get(3).getValue().getValue());

        NodeId numbers = new NodeId(1, "numbers"), divide = new NodeId(1, "divide");
        CallMethodResult[] called = client.call(List.of(
            new CallMethodRequest(numbers, divide, new Variant[] {new Variant(1.0), new Variant(4.0)}),
            new CallMethodRequest(numbers, divide, new Variant[] {new Variant(1.0), new Variant(0.0)}),
            new CallMethodRequest(numbers, new NodeId(1, "locked"), new Variant[] {}))).getResults();
        check(called[0].getStatusCode().isGood() && called[0].getOutputArguments()[0].getValue().equals(0.25), "call: " + called[0]);
        check(called[1].getStatusCode().getValue() == StatusCodes.Bad_InvalidArgument && called[1].getInputArgumentResults()[0].isGood()
            && called[1].getInputArgumentResults()[1].getValue() == StatusCodes.Bad_OutOfRange, "call: " + called[1]);
        check(called[2].getStatusCode().getValue() == StatusCodes.Bad_NotExecutable, "call: " + called[2]);
        var arguments = client.getAddressSpace().getObjectNode(numbers).getMethod(new QualifiedName(1, "divide")).getInputArguments();
        check(arguments.length == 2 && arguments[1].getName().equals("b") && arguments[1].getDescription().text().equals("not 0"), "arguments");
        System.out.println("  Milo, methods: ok");

        client.disconnect();
        System.out.println("  Milo, disconnect: ok");
        System.exit(0);
    }
}
