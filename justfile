set shell := ["bash", "-euo", "pipefail", "-c"]

# List recipes
default:
    @just --list

# The finish gate for every phase
all: check test lint gen-check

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

# Rewrite the test vectors with another OPC UA stack (needs Python and asyncua 3.0.1)
vectors:
    python3 interop/vectors.py

# Run against real servers: all of them, or those named (asyncua, open62541, milo)
interop *servers:
    interop/run.sh {{servers}}
