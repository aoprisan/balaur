# Official OPC UA schemas

Unchanged copies from [OPCFoundation/UA-Nodeset](https://github.com/OPCFoundation/UA-Nodeset),
folder `Schema/`, tag `UA-1.05.07-2026-07-30`, commit `6338cced8e6cc2fa2c3816bc6b3bad5daee3f101`.

| File | SHA-256 |
|---|---|
| `Opc.Ua.Types.bsd` | `a75e05f4c3865e32c8414fe08b3078bae6718e090fbc2134d44170335d1537f1` |
| `NodeIds.csv` | `beb46640d1ba5281eee470282fd31bff8f654f20a465948f0d237ecab6880a92` |
| `StatusCode.csv` | `69912ec2b15955d9264ea5bc5c511c90c524ec59c7fe55d70e952d35777503cc` |
| `AttributeIds.csv` | `ef4ba0535924298c1ce9a6916c41d207ff38326812ab0795e5ad749132af155e` |
| `Opc.Ua.NodeSet2.xml` | `d29ad5eb20884935a6b7ef8f9b70a6ad72417411a3fd3e4e704dac5762d394c8` |

Copyright (c) 2005-2026 OPC Federation AISBL. The `.bsd` and the `.xml` file carry the OPC Foundation MIT
License 1.00 in their headers, and `just gen` copies that notice into `balaur/ua/types.blood` and `balaur_server/ns0.blood`. The CSV files
have no notice of their own.

To move to a newer release, replace the files, update this page and the tag in `codegen/emit.blood`,
and run `just gen` and `just all`.
