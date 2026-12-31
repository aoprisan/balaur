# Phase 3: sessions and basic services

Blood 0.0.28, Part 4 and Part 5 v1.05.

## How it's laid out

| Path | What |
|---|---|
| `balaur/session.blood` | `get_endpoints`; `Session.open`, `poll`, `close`; login; the server's limits |
| `balaur/browse.blood` | `Session.browse` and `Session.translate` |
| `balaur/attributes.blood` | `Session.read` and `Session.write` |
| `balaur/toy_server_tests.blood` | a small server behind `Link`, for tests |
| `examples/browse.blood` | prints a server's nodes as a tree |

```blood
let s = balaur.Session.open(url, .Anonymous, balaur.SessionConfig {})?
let found = try s.browse([balaur.children_of(node)])
let value = try s.read_value(node)
let _ = s.close()
```

## Things to know when using it

- **A bad StatusCode is a result, not an error.** `ClientError.Fault` means that the server refused
  the whole request. Results come in the order of the request, one for each item.
- **Call `poll` while idle.** It renews the channel, and reads the server's state when half of the
  session's timeout has gone by without a request.
- **A write can stop half-way**, because a long one takes several requests. `WriteError.done` has the
  results so far.
- `browse` follows each node to its end, up to `max_references` (100 000); `truncated` says if there
  was more.
- `application_uri` should be set to something unique for each installation.

## Decisions

- **Continuation points never reach the caller**, so nobody can forget one. They are released when a
  request fails, when `max_references` is reached, when a response has the wrong number of results,
  and when an answer comes only after its request timed out. Releasing doesn't wait for the answer.
- **One Browse request asks for no more nodes than the server has continuation points**, as Part 4,
  7.9 advises. A node that still gets `Bad_NoContinuationPoints` is browsed again by itself.
- **Splitting** follows the server's OperationLimits and `SessionConfig.max_items` (1000), whichever is
  lower. A missing limit, or 0, counts as none. The limits are read once, when the session opens.
- **Passwords are always refused for now**, before the login is sent. The error says why:
  `PasswordNotEncrypted` if the server wants it in clear text, `PasswordEncryptionUnsupported` if it
  wants it encrypted (phase 5), `LoginNotOffered` if it takes no passwords. There is no fallback to an
  anonymous login. Part 4, Table 189 allows a clear-text password with policy None, and calls that a
  serious security fault.
- **No nonce and no certificate** are sent with policy None. Table 15 asks for a nonce of 32 to 128
  bytes, but 5.7.2.1 makes it optional depending on the policy, and nothing is signed here. A server
  that insists would answer `Bad_NonceInvalid`; none of the three does.
- A usual response with a bad result in its header counts as a fault. codegen now marks which types
  are requests and responses, so no service can forget that check.
- A session timeout from the server that is 0, negative or not a number is refused.

## Open points

- The endpoint list of CreateSession isn't compared with the one of GetEndpoints yet. That matters
  only with security (phase 5).
- A session doesn't survive a lost connection (phase 4).
- If the server refuses a request with `Bad_TooManyOperations` although it gave no limit, the caller
  gets the fault and has to lower `max_items`.
- A read or browse that fails half-way gives no partial results.

## What was checked

- Everything above against the toy server, in virtual time: refusals, silence, late and wrong answers,
  a broken connection, at each step of opening a session and at several points of a browse.
- That no continuation point stays open, with random numbers of references, page sizes and limits.
  Taking out any one of the four releases makes a test fail.
- That neither the password nor the user name is in any request.
- Three real servers: [interop.md](interop.md).

Not checked: views, index ranges, locales, writing a status or a time, paths that lead to another
server, and speed.
