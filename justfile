set shell := ["bash", "-euo", "pipefail", "-c"]

# List recipes
default:
    @just --list

# The finish gate for every phase
all: check test lint gen-check check-bindings

check:
    blood check --all-errors

# The test with this tag is a server that waits for a client: see `interop/run.sh simulator`
test:
    blood test --skip-tag simulator

lint:
    blood lint

# Regenerate Blood types from the official schemas
gen:
    blood run codegen

# Fail if a generated file isn't what the schemas give
gen-check:
    blood run codegen -- --check

# Compare the C declarations in Blood with the headers of the AWS-LC that is linked (needs Python and Clang)
check-bindings:
    python3 balaur_awslc/check_bindings.py

# Rewrite the test vectors with another OPC UA stack (needs Python and asyncua 3.0.1)
vectors:
    python3 interop/vectors.py

# The same for cryptography (needs Python, asyncua 3.0.1, cryptography, and the network)
crypto-vectors:
    python3 interop/crypto_vectors.py

# Look for branches and addresses that depend on secrets in balaur_experimental_crypto (needs Valgrind, x86-64 Linux)
check-timing:
    interop/timing/run.sh

# Run against real servers, and a real client against the test server: all, or those named (asyncua, open62541, milo, simulator)
interop *servers:
    interop/run.sh {{servers}}

# The server of this workspace against clients of others (after `just interop asyncua open62541`)
interop-server:
    interop/serve.sh

# Build the examples outside of this workspace, with the README's package.blood and the last commit from GitHub
outside:
    interop/outside.sh
