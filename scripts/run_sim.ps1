param(
    [string]$TopTb = "tb_cnn_top",
    [string]$TbFile = "",
    [string]$IcarusBin = "C:\Users\rbmoh\Kuliah\Semester 7\VLSI\iverilog\bin",
    [string[]]$Define = @(),
    [string[]]$Parameter = @(),
    [string[]]$PlusArg = @(),
    [string]$OutputTag = "",
    [switch]$CompileOnly
)

$ErrorActionPreference = "Stop"

$Root   = Split-Path -Parent $PSScriptRoot
$RtlDir = Join-Path $Root "hw_rtl\rtl"
$TbDir  = Join-Path $Root "hw_rtl\tb"
$SimDir = Join-Path $Root "hw_rtl\sim"
$SwDir  = Join-Path $Root "sw"

New-Item -ItemType Directory -Force -Path $SimDir | Out-Null

$iverilog = Join-Path $IcarusBin "iverilog.exe"
$vvp      = Join-Path $IcarusBin "vvp.exe"

if (-not (Test-Path $iverilog)) {
    throw "iverilog.exe not found at: $iverilog"
}

$rtlFiles = Get-ChildItem -Path $RtlDir -Filter "*.v" -Recurse | Select-Object -ExpandProperty FullName
if ($TbFile -ne "") {
    $tbFiles = @((Resolve-Path $TbFile).Path)
} else {
    $candidate = Join-Path $TbDir "$TopTb.v"
    if (Test-Path $candidate) {
        $tbFiles = @($candidate)
    } else {
        $tbFiles = Get-ChildItem -Path $TbDir -Filter "*.v" -Recurse | Select-Object -ExpandProperty FullName
    }
}

$outputName = if ([string]::IsNullOrWhiteSpace($OutputTag)) { $TopTb } else { "$TopTb`_$OutputTag" }
$simOut = Join-Path $SimDir "$outputName.vvp"
$allFiles = @() + $rtlFiles + $tbFiles
$compileOptions = @("-g2012", "-Wall", "-s", $TopTb)
foreach ($defineName in $Define) { $compileOptions += "-D$defineName" }
foreach ($parameterValue in $Parameter) { $compileOptions += @("-P", "$TopTb.$parameterValue") }
$compileOptions += @("-o", $simOut) + $allFiles

Write-Host "[1/2] Compiling ($TopTb)..." -ForegroundColor Cyan
Write-Host "[compile] $iverilog $($compileOptions -join ' ')"
& $iverilog @compileOptions
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if ($CompileOnly) {
    Write-Host "Elaboration passed ($TopTb). Artifact: $simOut" -ForegroundColor Green
    exit 0
}

Write-Host "[2/2] Running simulation (cwd=$SwDir so test_vectors/ resolves)..." -ForegroundColor Cyan
Push-Location $SwDir
try {
    & $vvp $simOut @PlusArg
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

# Move any VCD generated in sw/ into hw_rtl/sim/
Get-ChildItem -Path $SwDir -Filter "*.vcd" -ErrorAction SilentlyContinue | ForEach-Object {
    Move-Item -Force $_.FullName (Join-Path $SimDir $_.Name)
}

Write-Host "Simulation passed ($TopTb). Artifacts in: $SimDir" -ForegroundColor Green
