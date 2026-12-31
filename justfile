set shell := ["bash", "-euo", "pipefail", "-c"]

# List recipes
default:
    @just --list

# The finish gate for every phase
all: check test lint

check:
    blood check --all-errors

test:
    blood test

lint:
    blood lint

# Regenerate Blood types from the official schemas
gen:
    @echo "gen: not implemented yet (phase 1)" >&2; exit 1

# Run against real servers
interop:
    @echo "interop: not implemented yet (phase 2)" >&2; exit 1
