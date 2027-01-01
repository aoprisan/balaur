# Methods

This is about calling them. For a server that has some, see [server](server.md), S6.

```blood
let r = s.call_method(object, method, [.Double(2.5), .Boolean(true)])?
if r.status_code.is_good() { /* r.output_arguments */ }
```

`object` is the node that the method belongs to, and `method` the method's own node. To find them by path, see `parse_path`.

- **A bad `status_code` isn't an error of the connection**: the server understood the request, and the method didn't work. `BadInvalidArgument`
  comes with `input_argument_results`, one for each argument (Part 4, 5.12.2).
- The types have to be exactly those that the method declares: an Int32 isn't an Int16. `Session.method_signature` reads the declarations,
  and `TypeBook.parse` makes values of those types from text, as `examples/call.blood` does.
- `Session.call` calls several at once. **Their order isn't defined**, so what depends on each other needs several calls. It
  splits the list if the server has a limit. If one of the requests fails, `CallError.done` has the results of those before it, because these
  methods have run.
- **A call that got no answer may have run anyway.** balaur never repeats one by itself, not after `reconnect` either.
- For a method that takes long, set `CallOptions.timeout_ms`. Running out of time doesn't stop the method.

Structures as arguments: learn their types with `Session.learn_types`, then `TypeBook.encode`. See [types](types.md).
