#!/bin/sh
# Builds the routing code that the website runs. Needs: rustup target add wasm32-unknown-unknown
set -e
cd "$(dirname "$0")/../.."
cargo build --release -p ag-web --target wasm32-unknown-unknown
cp target/wasm32-unknown-unknown/release/ag_web.wasm ../site/router.wasm
