#!/bin/sh
set -eu

cd "$(dirname "$0")"
export DSH_TEST_HOST_ROOT="$PWD"
plugin=../../../nowledge-mem-deepseek-harness-plugin
node -e '
  const deps = require("./package.json").dependencies
  require("node:assert/strict").equal(
    deps["@deepseek-ai/dsh"], deps["@deepseek-ai/dsh-llm-mock-server"],
    "Upgrade the DSH CLI and mock server together",
  )
'

# DSH loads the unpacked local bundle in place. Keep it under the host
# dependency tree so it cannot pick up the plugin's older development SDK.
stage=$(mktemp -d "$PWD/node_modules/.dsh-compat-XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
cp -R "$plugin"/src "$plugin"/tests "$plugin"/package.json "$plugin"/cordis.patch.yml \
  "$plugin"/README.md "$plugin"/CHANGELOG.md "$stage/"
cd "$stage"
mkdir node_modules
export DSH_INSTALLED_HOST_TEST=true
export DSH_INSTALLED_MCP_TEST=true
node --import ./tests/setup.mjs --test --test-concurrency=1 \
  tests/installed-host.test.mjs tests/installed-mcp.test.mjs
