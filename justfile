set shell := ["bash", "-euo", "pipefail", "-c"]

# List recipes
default:
    @just --list

# The finish gate for every phase
all: check test lint gen-check check-bindings

check:
    blood check --all-errors

test:
    blood test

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

# Run against real servers: all of them, or those named (asyncua, open62541, milo)
interop *servers:
    interop/run.sh {{servers}}

# Build the examples outside of this workspace, with the README's package.blood and the last commit from GitHub
outside:
    interop/outside.sh
