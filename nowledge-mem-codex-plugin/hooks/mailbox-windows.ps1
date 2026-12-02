# Source for hooks.json EncodedCommand; the contract test keeps them in sync.
$root = $env:PLUGIN_ROOT
if ($root) { $p = Join-Path $root 'hooks/nmem-mailbox-stop.py' }
else { $homeDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }; $p = Join-Path $homeDir 'hooks/nowledge-mem-mailbox-stop.py' }
$config = if ($env:NMEM_CLI_CONFIG_DIR) { $env:NMEM_CLI_CONFIG_DIR } else { Join-Path $HOME '.nowledge-mem' }
if (!(Test-Path -LiteralPath (Join-Path $config 'bridge-notices-v1/__STATE_FILE__') -PathType Leaf)) { exit 0 }
if (!(Test-Path -LiteralPath $p -PathType Leaf)) { Write-Error 'Nowledge Mem mailbox hook runtime is missing'; exit 1 }
if (Get-Command python -ErrorAction SilentlyContinue) { & python $p --event stop; exit $LASTEXITCODE }
if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 $p --event stop; exit $LASTEXITCODE }
if (Get-Command python3 -ErrorAction SilentlyContinue) { & python3 $p --event stop; exit $LASTEXITCODE }
Write-Error 'Nowledge Mem mailbox hook requires Python 3'
exit 127