# Revocation lists

Part 4 v1.05, 6.1.3 (table 100), Part 6, 6.2.5, and RFC 5280, 5 and 6.3. Everything is in `balaur_certs`.

A CA can take a certificate back before it expires, for example because its key was stolen. It publishes a
signed list of the serial numbers of such certificates, and a new one from time to time.

## Using it

This only matters for servers whose certificate comes from a CA. In the folder of `balaur_certs.Folder`:

| Folder | What to put there |
|---|---|
| `trusted` | the CA, if all its servers are to be trusted, or only the server's own certificate |
| `issuers` | CAs that only complete the chain |
| `crl` | the list of each CA above the server, root included, one in each file, as DER or PEM |

| Answer | Why |
|---|---|
| `RevocationUnknown` | the list of one of the CAs is missing, or the newest one is outdated or from the future |
| `Revoked` | the newest list names the server or a CA between |
| `Unavailable` | a file in `crl` can't be used, or no known CA has signed a list with the name of one above the server |

- **Nothing is downloaded.** Somebody has to bring new lists before the old ones are outdated, or connecting stops
  working. Write a new list next to the folder and rename it, so that nobody reads half of it.
- `Strictness { revocation: false }` does without missing or outdated lists. **It doesn't switch off the lists that are
  there**: table 100 doesn't allow that once a list has been found.
- With `openssl ca`: `-gencrl` writes the list, `-revoke` marks a certificate. The CA needs `cRLSign` in its
  `keyUsage`.

## Decisions

- **Only the newest list of a CA counts**, by its date, because a CA may lift a suspension. Of several with the
  same date all count. If the newest one is outdated, it still revokes.
- **A file in the folder is never silently ignored** if it can't be read, or is empty. It could be the one that names the
  server. Only files named `*.txt`, `*.md` or with a dot first may be something else. The same goes for two lists in one PEM file, more than 100 files, and more than 1 MiB for a list or 16 MiB
  for all.
- **A list whose signature can't be verified is an error**, too, if it has the name of a CA above the server: a wrong signature, or
  one with SHA-1 or PSS. If another CA in `trusted` or `issuers` with the same name has signed it, it's ignored. So after a CA has
  changed its key, its new certificate has to be there before its new list is.
- **Lists that aren't complete are refused**: delta lists, lists for some certificates only
  (issuingDistributionPoint), and unknown critical extensions.
- The root isn't looked up in its own list. To stop trusting it, take it out of `trusted`.

## Where this differs from the specification

- Part 6, 6.2.5 wants authorityKeyIdentifier in each list. It isn't asked for here: the signature is checked with
  the key of the very CA in the chain.
- Version 1 lists are accepted, as they say the same. The next date has to be there, as in RFC 5280.
- A switch for each CA, which table 100 mentions, doesn't exist. `revocation` is for all of them.
- The layout of trust lists in Part 12 couldn't be read, so the folder's name is this library's own.

## What was checked

- 17 lists made with pyca/cryptography, good and bad, in all the combinations above, also with a damaged byte at
  every position and with random damage.
- 19 changes to the code that take a check out: the tests notice 18. The other one, the count of unused bits in a
  signature, makes no difference, because the signature is checked anyway.
- asyncua and open62541 with certificates and lists from `openssl`: [interop.md](interop.md).

Not checked: lists from a real CA product, signatures other than RSA with PKCS#1 v1.5 (those aren't supported),
and a CA that changed its key but kept its name.
