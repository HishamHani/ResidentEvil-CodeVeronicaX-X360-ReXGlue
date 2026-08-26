param(
    [string]$Preset = "win-amd64-relwithdebinfo",
    [switch]$Force
)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Sdk = Join-Path $Root ".deps\rexglue-sdk"

if (-not (Test-Path (Join-Path $Sdk ".git"))) {
    & (Join-Path $PSScriptRoot "bootstrap-sdk.ps1")
}

if ($Force) {
    Remove-Item -Force -ErrorAction SilentlyContinue `
        (Join-Path $Root "generated\default\codegen.build.stamp")
}

cmake --preset $Preset -S $Root -DREXSDK_DIR="$Sdk"
cmake --build --preset $Preset --target recvx_codegen --parallel
