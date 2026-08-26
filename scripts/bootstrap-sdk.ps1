$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Sdk = Join-Path $Root ".deps\rexglue-sdk"
$Commit = "398e2ba7802d0c4ca1f68d7ad4fa2cd73e8123eb"
$Repo = "https://github.com/rexglue/rexglue-sdk.git"

foreach ($cmd in @("git", "python")) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
        throw "Missing dependency: $cmd"
    }
}

New-Item -ItemType Directory -Force -Path (Join-Path $Root ".deps") | Out-Null
if (-not (Test-Path (Join-Path $Sdk ".git"))) {
    git clone --recursive $Repo $Sdk
}

git -C $Sdk fetch --all --tags
git -C $Sdk checkout --detach $Commit
git -C $Sdk submodule update --init --recursive

python (Join-Path $PSScriptRoot "ensure-rexglue-binary-patches.py") $Sdk
python (Join-Path $PSScriptRoot "ensure-rexglue-timerqueue-blocking-wait.py") $Sdk
python (Join-Path $PSScriptRoot "ensure-disruptorplus-blocking-wait-fix.py") $Sdk
python (Join-Path $PSScriptRoot "ensure-rexglue-db16cyc-noop.py") $Sdk

Write-Host "ReXGlue source ready: $Sdk"
