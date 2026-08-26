param(
    [string]$Preset = "win-amd64-relwithdebinfo",
    [switch]$Clean
)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Sdk = Join-Path $Root ".deps\rexglue-sdk"
$Xex = Join-Path $Root "game\Default.xex"
$ExpectedSha256 = "c552c6995462a5cefdd52c07bebd28fff4481164b19a445c636d7b54736f3c70"

foreach ($cmd in @("cmake", "ninja", "clang", "clang++")) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
        throw "Missing dependency: $cmd"
    }
}

if (-not (Test-Path $Xex)) { throw "Missing game\Default.xex" }
$ActualSha256 = (Get-FileHash -Algorithm SHA256 $Xex).Hash.ToLowerInvariant()
if ($ActualSha256 -ne $ExpectedSha256) {
    throw "Unexpected Default.xex SHA-256: $ActualSha256"
}

if (-not (Test-Path (Join-Path $Sdk ".git"))) {
    & (Join-Path $PSScriptRoot "bootstrap-sdk.ps1")
}

$ConfigureArgs = @("--preset", $Preset, "-S", $Root, "-DREXSDK_DIR=$Sdk")
if ($Clean) { $ConfigureArgs += "--fresh" }
cmake @ConfigureArgs
cmake --build --preset $Preset --parallel
