"""Compares the declarations in balaur_awslc/sys.blood with the C headers of the pinned AWS-LC.

Clang reads the headers and says each function's type; this script says what type the Blood declaration
means. Any difference is an error, as is a symbol missing from package.blood or listed there for nothing.
Needs clang, and the archive that `blood` has fetched (any build does that).

Run from the repository's root: python3 balaur_awslc/check_bindings.py
"""

import json
import os
import pathlib
import re
import subprocess
import sys

PREFIX = "anomaly_awslc_"
HANDLES = {
    "Rsa": "RSA", "Bignum": "BIGNUM", "Pkey": "EVP_PKEY", "PkeyCtx": "EVP_PKEY_CTX", "Md": "EVP_MD",
    "CipherCtx": "EVP_CIPHER_CTX", "Cipher": "EVP_CIPHER", "Engine": "ENGINE", "Progress": "BN_GENCB",
}  # fmt: skip
NUMBERS = {"i32": "int", "u32": "unsigned int", "u64": "uint64_t", "std.ffi.CSize": "size_t"}
SAME = {"unsigned": "unsigned int", "uint32_t": "unsigned int", "BN_ULONG": "uint64_t"}


def of_blood(kind):
    """The C type of a Blood parameter or result; `const` is only kept for buffers."""
    kind = re.sub(r"^Option<(.*)>$", r"\1", kind)
    return HANDLES[kind] + " *" if kind in HANDLES else NUMBERS[kind]


def parameters(text):
    out = []
    for p in filter(None, re.split(r",\s*", text)):
        words, kind = p.split(": ")
        pointer, change = "@ptr" in words, "mut" in words.split()
        if kind == "[u8]":
            out.append("uint8_t *" if change else "const uint8_t *")
            if not pointer:
                out.append("size_t")
        elif change:
            out.append(of_blood(kind) + " *")
        else:
            out.append(of_blood(kind))
    return out


def of_c(kind):
    kind = kind.strip()
    if kind.replace(" ", "") != "constuint8_t*":
        kind = re.sub(r"\bconst\b", "", kind).strip()
    kind = re.sub(r"\s+", " ", kind)
    return SAME.get(kind, kind)


def main():
    package = pathlib.Path("balaur_awslc/package.blood").read_text()
    source = pathlib.Path("balaur_awslc/sys.blood").read_text()
    cache = pathlib.Path(os.environ.get("XDG_CACHE_HOME", pathlib.Path.home() / ".cache"))
    digest = re.search(r'sha256: "([0-9a-f]{64})"', package).group(1)
    include = cache / "blood/v1/pkgs/native" / digest / "include"
    if not include.is_dir():
        sys.exit(f"no headers in {include}: run `blood pkg fetch` first")

    found = re.findall(r'^ *priv fn \w+\((.*)\)(?: -> (\S+))? = "(\w+)"$', source, re.M)
    if len(found) != source.count('= "'):
        sys.exit("a declaration in sys.blood can't be read; keep each on one line")
    allowed = re.search(r"symbols: \[(.*?)\]", package, re.S).group(1)
    listed = re.findall(r'"(.+?)"', allowed)
    problems = [f"{s}: only in one of package.blood and sys.blood" for s in set(listed) ^ {f[2] for f in found}]

    headers = "".join(f"#include <openssl/{h}.h>\n" for h in ("bn", "cipher", "digest", "err", "evp", "nid", "rand", "rsa"))
    # Numbers that Blood code writes down itself.
    headers += '_Static_assert(NID_sha256 == 672 && RSA_PKCS1_OAEP_PADDING == 4, "constants");\n'
    headers += '_Static_assert(sizeof(int) == 4 && sizeof(size_t) == 8 && sizeof(BN_ULONG) == 8, "sizes");\n'
    command = ["clang", "-x", "c", "-std=c11", f"-I{include}", "-Xclang", "-ast-dump=json", "-fsyntax-only", "-"]
    tree = json.loads(subprocess.run(command, input=headers, capture_output=True, text=True, check=True).stdout)
    c = {n["name"]: n["type"]["qualType"] for n in tree["inner"] if n["kind"] == "FunctionDecl"}

    for text, result, symbol in found:
        # The headers rename their functions with macros, if the archive was built with a prefix.
        real = c.get(symbol) or c.get(symbol.removeprefix(PREFIX))
        if real is None:
            problems.append(f"{symbol}: not in the headers")
            continue
        returned, taken = re.fullmatch(r"(.*?)\((.*)\)", real).groups()
        wanted = (of_c(returned), [of_c(t) for t in taken.split(",")] if taken != "void" else [])
        declared = (of_blood(result) if result else "void", parameters(text))
        if wanted != declared:
            problems.append(f"{symbol}:\n  C     {wanted}\n  Blood {declared}")
    if problems:
        sys.exit("\n".join(problems))
    print(f"ok: {len(found)} functions match the headers of AWS-LC")


main()
