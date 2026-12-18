[CmdletBinding()]
param(
    [string]$IcarusBin = "C:\Users\rbmoh\Kuliah\Semester 7\VLSI\iverilog\bin",
    [int]$Seed = 20261206,
    [switch]$Quick
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest
$Root = Split-Path -Parent $PSScriptRoot
$SwDir = Join-Path $Root "sw"
$RtlDir = Join-Path $Root "hw_rtl\rtl"
$TbFile = Join-Path $Root "hw_rtl\tb\tb_gate2_stream.v"
$SimDir = Join-Path $Root "hw_rtl\sim"
$EvidenceDir = Join-Path $Root "docs\evidence"
$GateDir = Join-Path $EvidenceDir $(if ($Quick) { "gate2_quick" } else { "gate2" })
$BankDir = Join-Path $SwDir "trained_64x64"
$Python = (Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$PowerShell = (Get-Command pwsh -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$RunSim = Join-Path $PSScriptRoot "run_sim.ps1"
$UnitTb = Join-Path $Root "hw_rtl\tb\tb_cnn_signed_mac.v"
$RowBankTb = Join-Path $Root "hw_rtl\tb\tb_cnn_row_banks.v"
$RowWindowTb = Join-Path $Root "hw_rtl\tb\tb_cnn_row_window3x3.v"
foreach ($required in @($TbFile, $UnitTb, $RowBankTb, $RowWindowTb, $RunSim, (Join-Path $BankDir "quant_params.json"))) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing Gate 2 input: $required" }
}
New-Item -ItemType Directory -Force -Path $SimDir, $GateDir | Out-Null
$runLog = Join-Path $EvidenceDir $(if ($Quick) { "gate2_quick_sim_regression.log" } else { "sim_regression.log" })
$combined = [System.Collections.Generic.List[string]]::new()
$reports = [System.Collections.Generic.List[object]]::new()
$elaborations = [System.Collections.Generic.List[object]]::new()
$startedUtc = [datetime]::UtcNow

function Get-RtlHashes {
    $hashes = [ordered]@{}
    foreach ($rtl in (Get-ChildItem -LiteralPath $RtlDir -Filter "*.v" -File -Recurse | Sort-Object FullName)) {
        $name = [IO.Path]::GetRelativePath($RtlDir, $rtl.FullName).Replace('\', '/')
        $hashes[$name] = (Get-FileHash -LiteralPath $rtl.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    return $hashes
}

function Invoke-Logged {
    param([string]$Stage, [string]$Executable, [string[]]$Arguments, [hashtable]$ScriptParameters)
    $command = if ($null -ne $ScriptParameters) {
        ($ScriptParameters.GetEnumerator() | Sort-Object Key | ForEach-Object { "-$($_.Key) $($_.Value -join ', ')" }) -join ' '
    } else { $Arguments -join ' ' }
    $combined.Add("[$Stage] $Executable $command")
    Write-Host "[$Stage] $Executable $command"
    $output = if ($null -ne $ScriptParameters) {
        @(& $Executable @ScriptParameters 2>&1 6>&1)
    } else {
        @(& $Executable @Arguments 2>&1)
    }
    $output = @($output)
    $exitCode = $LASTEXITCODE
    foreach ($line in $output) {
        $text = $line.ToString()
        $combined.Add($text)
        Write-Host $text
    }
    if ($exitCode -ne 0) { throw "[$Stage] exited with code $exitCode" }
    $joined = $output -join "`n"
    if ($joined -match '(?im)\bwidth\s+mismatch\b|\binferred\s+latch\b|\bsyntax\s+error\b') {
        throw "[$Stage] emitted a width mismatch, latch, or syntax error"
    }
    $warningLines = @($output | ForEach-Object { $_.ToString() } | Where-Object { $_ -match '(?i)\bwarning\s*:' })
    $unexpectedWarnings = @($warningLines | Where-Object { $_ -notmatch '(?i)warning\s*:\s*@\* is sensitive to all \d+ words in array' })
    if ($unexpectedWarnings.Count -gt 0) {
        throw "[$Stage] emitted an unintended warning: $($unexpectedWarnings[0])"
    }
    return $joined
}

function Run-Configuration {
    param([int]$Width, [int]$Height, [int]$Pe, [int]$CaseCount, [string]$Variant)
    $tag = "$($Variant.ToLower())_p${Pe}_${Width}x${Height}"
    if ($Quick) { $tag = "quick_$tag" }
    $workRelative = "gate2_work/$tag"
    $workAbsolute = Join-Path $SwDir $workRelative.Replace('/', '\')
    New-Item -ItemType Directory -Force -Path $workAbsolute | Out-Null
    Invoke-Logged -Stage "generate $tag" -Executable $Python -Arguments @(
        "-B", (Join-Path $SwDir "gate2_regression.py"), "generate",
        "--size", "$Width", "--bank", $BankDir, "--evidence", $EvidenceDir, "--out", $workAbsolute,
        "--seed", "$Seed", "--count", "$CaseCount"
    ) | Out-Null

    $traceRelative = "../hw_rtl/sim/${tag}.csv"
    $vcdRelative = if ($Pe -eq 8 -and ($Variant -eq "Proposed" -or $Width -eq 64)) {
        "../hw_rtl/sim/${tag}.vcd"
    } else { "" }
    # Splat real arrays into the script. pwsh -File flattens them into positional arguments.
    $simArgs = @{
        TopTb = "tb_gate2_stream"; IcarusBin = $IcarusBin; OutputTag = $tag
        Parameter = @("IMG_W=$Width", "IMG_H=$Height", "P=$Pe", "NCASES=$CaseCount")
        PlusArg = @("+VECTORS=$workRelative", "+TRACE=$traceRelative", "+NCASES=$CaseCount")
    }
    if ($Variant -eq "Baseline") { $simArgs.Define = @("BASELINE") }
    if ($vcdRelative -ne "") { $simArgs.PlusArg += "+VCD=$vcdRelative" }
    $tracePath = Join-Path $SimDir "${tag}.csv"
    $simulationStartedUtc = [datetime]::UtcNow
    $simOutput = Invoke-Logged -Stage "simulate $tag" -Executable $RunSim -ScriptParameters $simArgs
    if ($simOutput -notmatch "GATE2_DONE variant=$($(if ($Variant -eq 'Baseline') { 0 } else { 1 })) P=$Pe size=$($Width)x$($Height) cases=$CaseCount") {
        throw "Simulation completion marker did not confirm requested dimensions/PE for $tag"
    }

    if (-not (Test-Path -LiteralPath $tracePath -PathType Leaf) -or (Get-Item $tracePath).Length -le 0) {
        throw "Missing or empty RTL trace: $tracePath"
    }
    if ((Get-Item -LiteralPath $tracePath).LastWriteTimeUtc -lt $simulationStartedUtc) {
        throw "RTL trace is stale: $tracePath"
    }
    if ($vcdRelative -ne "") {
        $vcdPath = Join-Path $SimDir "${tag}.vcd"
        if (-not (Test-Path -LiteralPath $vcdPath -PathType Leaf) -or
            (Get-Item -LiteralPath $vcdPath).LastWriteTimeUtc -lt $simulationStartedUtc -or
            (Get-Item -LiteralPath $vcdPath).Length -le 0) {
            throw "VCD is missing, stale, or empty: $vcdPath"
        }
    }
    $diffPath = Join-Path $GateDir "${tag}_diff.json"
    Invoke-Logged -Stage "diff $tag" -Executable $Python -Arguments @(
        "-B", (Join-Path $SwDir "gate2_regression.py"), "compare",
        "--vectors", $workAbsolute, "--trace", $tracePath, "--json", $diffPath
    ) | Out-Null
    $diff = Get-Content -LiteralPath $diffPath -Raw | ConvertFrom-Json -AsHashtable
    if (-not $diff.passed) { throw "Numerical diff failed for $tag" }
    if ($CaseCount -ge 50 -and $diff.cases -lt 50) { throw "$tag did not exercise at least 50 frames" }
    $reports.Add([pscustomobject]@{ tag = $tag; variant = $Variant; pe = $Pe; width = $Width;
        height = $Height; seed = $diff.seed; cases = $diff.cases; case_sources = $diff.case_sources;
        trace_values = $diff.trace_values;
        outputs = $diff.outputs; mismatches = $diff.mismatches.Count;
        mode_switch_delta_cycles = $diff.mode_switch_delta_cycles;
        mode_switch_comparison = $diff.mode_switch_comparison;
        cycles_per_frame = $diff.cycles_per_frame })
    Write-Host "[PASS] $tag cases=$($diff.cases) trace=$($diff.trace_values) outputs=$($diff.outputs) switch_delta=$($diff.mode_switch_delta_cycles)"
}

function Run-ElaborationOnly {
    param([int]$Width, [int]$Height, [int]$Pe, [string]$Variant)
    $tag = "elab_$($Variant.ToLower())_p${Pe}_${Width}x${Height}"
    $simArgs = @{
        TopTb = "tb_gate2_stream"; IcarusBin = $IcarusBin; OutputTag = $tag; CompileOnly = $true
        Parameter = @("IMG_W=$Width", "IMG_H=$Height", "P=$Pe", "NCASES=3")
    }
    if ($Variant -eq "Baseline") { $simArgs.Define = @("BASELINE") }
    $output = Invoke-Logged -Stage "elaboration $tag" -Executable $RunSim -ScriptParameters $simArgs
    if ($output -notmatch "Elaboration passed \(tb_gate2_stream\)") {
        throw "Elaboration did not confirm $tag"
    }
    $elaborations.Add([pscustomobject]@{ tag = $tag; variant = $Variant; pe = $Pe;
        width = $Width; height = $Height; status = "elaborated" })
}

try {
    Write-Host "Gate 2 regression (seed=$Seed, quick=$Quick)"
    $initialRtlHashes = Get-RtlHashes
    $manifestOutput = Invoke-Logged -Stage "Gate1 golden export checksum validation" -Executable $Python -Arguments @(
        "-B", (Join-Path $SwDir "verify_golden_exports.py"), "--root", $EvidenceDir
    )
    if ($manifestOutput -notmatch '^Golden manifest verified:') {
        throw "Gate 1 golden export manifest was not verified"
    }
    $transportScript = Join-Path $SwDir "transport_regression.py"
    if (-not (Test-Path -LiteralPath $transportScript -PathType Leaf)) { throw "Missing host transport regression: $transportScript" }
    $transportLogName = if ($Quick) { "gate2_quick_transport_regression.log" } else { "transport_regression.log" }
    $transportLog = Join-Path $EvidenceDir $transportLogName
    $transportStart = [datetime]::UtcNow
    $transportOutput = Invoke-Logged -Stage "batched host transport regression" -Executable $Python -Arguments @(
        "-B", $transportScript, "--icarus-bin", $IcarusBin, "--log", $transportLog
    )
    if ($transportOutput -notmatch 'PASS: 3 batched frames, 12 bytes each, 36 checked output beats') {
        throw "Batched host transport scoreboard did not report all 36 beats"
    }
    if (-not (Test-Path -LiteralPath $transportLog -PathType Leaf) -or
        (Get-Item -LiteralPath $transportLog).LastWriteTimeUtc -lt $transportStart) {
        throw "Transport regression evidence is missing or stale"
    }
    $spiScript = Join-Path $SwDir "zero7_spi_regression.py"
    if (-not (Test-Path -LiteralPath $spiScript -PathType Leaf)) { throw "Missing ZERO7 SPI regression: $spiScript" }
    $spiLogName = if ($Quick) { "gate2_quick_zero7_spi_regression.log" } else { "zero7_spi_regression.log" }
    $spiLog = Join-Path $EvidenceDir $spiLogName
    $spiStart = [datetime]::UtcNow
    $spiOutput = Invoke-Logged -Stage "trained core ZERO7 SPI shell" -Executable $Python -Arguments @(
        "-B", $spiScript, "--icarus-bin", $IcarusBin, "--core-rtl-dir", $RtlDir, "--log", $spiLog
    )
    if ($spiOutput -notmatch 'PASS: SPI board shell, 3 trained-core frames at 4x4, malformed header detected') {
        throw "ZERO7 SPI scoreboard did not report its three checked frames"
    }
    if (-not (Test-Path -LiteralPath $spiLog -PathType Leaf) -or
        (Get-Item -LiteralPath $spiLog).LastWriteTimeUtc -lt $spiStart) {
        throw "ZERO7 SPI regression evidence is missing or stale"
    }
    $unitArgs = @("-NoProfile", "-File", $RunSim, "-TopTb", "tb_cnn_signed_mac",
        "-IcarusBin", $IcarusBin, "-OutputTag", $(if ($Quick) { "gate2_quick_mac" } else { "gate2_mac" }))
    $unitOutput = Invoke-Logged -Stage "directed MAC arithmetic unit" -Executable $PowerShell -Arguments $unitArgs
    if ($unitOutput -notmatch '\[PASS\] cnn_signed_mac directed checks: 16') {
        throw "Directed MAC arithmetic unit did not report all 16 checks"
    }
    $rowBankArgs = @("-NoProfile", "-File", $RunSim, "-TopTb", "tb_cnn_row_banks",
        "-IcarusBin", $IcarusBin, "-OutputTag", $(if ($Quick) { "gate2_quick_row_banks" } else { "gate2_row_banks" }))
    $rowBankOutput = Invoke-Logged -Stage "row-bank memory unit" -Executable $PowerShell -Arguments $rowBankArgs
    if ($rowBankOutput -notmatch '\[PASS\] cnn_row_bank3 concurrent reads, byte-mask write, and read hold') {
        throw "Row-bank memory unit did not report all directed checks"
    }
    $rowWindowArgs = @("-NoProfile", "-File", $RunSim, "-TopTb", "tb_cnn_row_window3x3",
        "-IcarusBin", $IcarusBin, "-OutputTag", $(if ($Quick) { "gate2_quick_row_window" } else { "gate2_row_window" }))
    $rowWindowOutput = Invoke-Logged -Stage "row-window padding and reset unit" -Executable $PowerShell -Arguments $rowWindowArgs
    if ($rowWindowOutput -notmatch '\[PASS\] row windows across banks, full-map and ring, borders, hold and reset') {
        throw "Row-window memory unit did not report all directed checks"
    }
    # P=8 receives the complete adversarial 64x64 corpus and 128x128 stress set.
    # P=1/4 exercise the same dual-mode controls at 64x64 for the PE sweep.
    foreach ($variant in @("Baseline", "Proposed")) {
        foreach ($pe in @(1, 4)) { Run-Configuration -Width 64 -Height 64 -Pe $pe -CaseCount 3 -Variant $variant }
        $count64 = if ($Quick) { 3 } else { 58 }
        Run-Configuration -Width 64 -Height 64 -Pe 8 -CaseCount $count64 -Variant $variant
        $count128 = if ($Quick) { 3 } else { 7 }
        Run-Configuration -Width 128 -Height 128 -Pe 8 -CaseCount $count128 -Variant $variant
        if (-not $Quick) {
            foreach ($pe in @(1, 4)) { Run-ElaborationOnly -Width 128 -Height 128 -Pe $pe -Variant $variant }
        }
    }
    $rtlHashes = Get-RtlHashes
    if (($initialRtlHashes | ConvertTo-Json -Compress) -cne ($rtlHashes | ConvertTo-Json -Compress)) {
        throw "RTL changed during regression. Use a separate checkout or rerun from a stable revision."
    }
    $summaryPath = Join-Path $EvidenceDir $(if ($Quick) { "gate2_quick_rtl_vs_golden_diff.json" } else { "rtl_vs_golden_diff.json" })
    $summary = [ordered]@{
        generated_utc = [datetime]::UtcNow.ToString("o")
        seed = $Seed
        status = if ($Quick) { "quick_pass_not_gate_evidence" } else { "passed" }
        rtl_sha256 = $rtlHashes
        total_iverilog_configurations = $reports.Count + $elaborations.Count
        configurations = $reports
        elaboration_only = $elaborations
        evidence = @{ traces = "hw_rtl/sim/*.csv"; vcd = "hw_rtl/sim/*.vcd";
            transport_log = "docs/evidence/$transportLogName";
            zero7_spi_log = "docs/evidence/$spiLogName" }
    }
    $summary | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $summaryPath -Encoding utf8
    $combined.Add("Gate 2 passed: $($reports.Count) configurations, seed=$Seed")
    $combined | Set-Content -LiteralPath $runLog -Encoding utf8
    if ((Get-Item $runLog).LastWriteTimeUtc -lt $startedUtc) { throw "Simulation log was not refreshed" }
    if ($Quick) { Write-Host "Gate 2 quick run passed (not final evidence). Summary: $summaryPath" }
    else { Write-Host "Gate 2 verification passed. Summary: $summaryPath" }
}
catch {
    $combined.Add("ERROR: $($_.Exception.Message)")
    $combined | Set-Content -LiteralPath $runLog -Encoding utf8
    [Console]::Error.WriteLine("ERROR: Gate 2 verification failed: {0}", $_.Exception.Message)
    exit 1
}
