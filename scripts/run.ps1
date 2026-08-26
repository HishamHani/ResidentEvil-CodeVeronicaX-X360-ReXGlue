param(
    [string]$Preset = "win-amd64-relwithdebinfo",
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ArgsRest
)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Exe = Join-Path $Root "out\build\$Preset\recvx.exe"

if (-not (Test-Path $Exe)) {
    & (Join-Path $PSScriptRoot "build.ps1") -Preset $Preset
}

Push-Location $Root
try {
    & $Exe "--game_data_root=$Root\game" "--gpu_plugin=xenos" "--input_backend=sdl" @ArgsRest
} finally {
    Pop-Location
}
