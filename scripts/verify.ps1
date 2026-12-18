[CmdletBinding()]
param(
    [ValidateSet("All", "Model", "RTL")]
    [string]$Gate = "All",
    [string]$IcarusBin = ""
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$Root = Split-Path -Parent $PSScriptRoot
$EvidenceDir = Join-Path $Root "docs\evidence"
$CheckpointDir = $env:VLSI_CNN_CHECKPOINT_DIR

function Require-File {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Description
    )

    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "Missing required $Description`: $Path"
    }
}

function Require-Directory {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Description
    )

    if (-not (Test-Path -LiteralPath $Path -PathType Container)) {
        throw "Missing required $Description`: $Path"
    }
}

function Get-ApplicationPath {
    param([Parameter(Mandatory = $true)][string]$Name)

    $application = Get-Command -Name $Name -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($null -eq $application) {
        return $null
    }
    return $application.Source
}

function Invoke-CheckedChild {
    param(
        [Parameter(Mandatory = $true)][string]$Stage,
        [Parameter(Mandatory = $true)][string]$Executable,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )

    Write-Host "[$Stage] command: $Executable $($Arguments -join ' ')"
    $childOutput = @(& $Executable @Arguments 2>&1)
    $childExit = $LASTEXITCODE

    $lines = [System.Collections.Generic.List[string]]::new()
    foreach ($line in $childOutput) {
        $text = $line.ToString()
        $lines.Add($text)
        Write-Host $text
    }
    if ($childExit -ne 0) {
        throw "[$Stage] child process exited with code $childExit"
    }
    return ($lines -join "`n")
}

function Assert-MarkerCount {
    param(
        [Parameter(Mandatory = $true)][string]$Output,
        [Parameter(Mandatory = $true)][string]$Pattern,
        [Parameter(Mandatory = $true)][int]$Expected,
        [Parameter(Mandatory = $true)][string]$Description
    )

    $actual = [regex]::Matches(
        $Output,
        $Pattern,
        [System.Text.RegularExpressions.RegexOptions]::Multiline
    ).Count
    if ($actual -ne $Expected) {
        throw "${Description}: expected $Expected matching result(s), found $actual"
    }
}

function Assert-NoFailureMarkers {
    param(
        [Parameter(Mandatory = $true)][string]$Output,
        [Parameter(Mandatory = $true)][string]$Stage
    )

    if ($Output -match '(?im)(?:\[FAIL\]|\[ERROR\]|\bERROR\s*:|\bWARNING\s*:|\bFATAL\s*:|\bMISMATCH\b)') {
        throw "[$Stage] output contains a failure, warning, or fatal marker"
    }
}

function Assert-SequentialCaseIds {
    param(
        [Parameter(Mandatory = $true)][string]$Output,
        [Parameter(Mandatory = $true)][string]$Pattern,
        [Parameter(Mandatory = $true)][int]$Count,
        [Parameter(Mandatory = $true)][string]$Description
    )

    $matches = [regex]::Matches(
        $Output,
        $Pattern,
        [System.Text.RegularExpressions.RegexOptions]::Multiline
    )
    $actualIds = @($matches | ForEach-Object { [int]$_.Groups[1].Value })
    $expectedIds = @(0..($Count - 1))
    if (($actualIds -join ",") -ne ($expectedIds -join ",")) {
        throw "${Description}: expected case IDs 0 through $($Count - 1), found $($actualIds -join ',')"
    }
}

function Assert-FreshNonemptyFile {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][datetime]$StartedUtc
    )

    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "Required fresh output is missing: $Path"
    }
    $file = Get-Item -LiteralPath $Path
    if ($file.Length -le 0) {
        throw "Required fresh output is empty: $Path"
    }
    if ($file.LastWriteTimeUtc -lt $StartedUtc) {
        throw "Required output was not refreshed by this run: $Path"
    }
}

function Test-ModelEvidence {
    param([Parameter(Mandatory = $true)][datetime]$StartedUtc)

    $metricsPath = Join-Path $EvidenceDir "model_metrics.json"
    $manifestPath = Join-Path $EvidenceDir "golden_checksums.json"
    $samplesPath = Join-Path $EvidenceDir "restoration_samples.png"
    foreach ($path in @($metricsPath, $manifestPath, $samplesPath)) {
        Assert-FreshNonemptyFile -Path $path -StartedUtc $StartedUtc
    }

    try {
        $metrics = Get-Content -LiteralPath $metricsPath -Raw |
            ConvertFrom-Json -AsHashtable -ErrorAction Stop
        $manifest = Get-Content -LiteralPath $manifestPath -Raw |
            ConvertFrom-Json -AsHashtable -ErrorAction Stop
    }
    catch {
        throw "Fresh model evidence is not valid JSON: $($_.Exception.Message)"
    }

    $benchmark = $metrics["64x64"]
    if ($benchmark["evaluated_pair_count_per_mode"] -ne 30) {
        throw "Model evidence must report exactly 30 evaluated 64x64 pairs per mode"
    }
    foreach ($modeName in @("mode0_denoise", "mode1_deblur")) {
        $summary = $benchmark["mode_summaries"][$modeName]
        if ($summary["pair_count"] -ne 30 -or $summary["per_image"].Count -ne 30) {
            throw "$modeName must report all 30 per-image benchmark results"
        }
        $pairIndexes = @($summary["per_image"] | ForEach-Object { [int]$_["pair_index"] })
        if (($pairIndexes -join ",") -ne ((0..29) -join ",")) {
            throw "$modeName must report each fixture pair index exactly once in source order"
        }
        if (-not $summary["passed"]) {
            throw "$modeName model metrics report a failed gate"
        }
        foreach ($check in $summary["checks"].GetEnumerator()) {
            if (-not $check.Value) {
                throw "$modeName model check '$($check.Key)' is false"
            }
        }
        foreach ($record in $summary["per_image"]) {
            foreach ($layer in @("conv1", "conv2")) {
                if ($record["${layer}_element_count"] -ne (8 * 64 * 64)) {
                    throw "$modeName $($record['case_id']) has an unexpected $layer element count"
                }
                if ($record["${layer}_nonzero_density"] -le 0.10) {
                    throw "$modeName $($record['case_id']) does not exceed the $layer density threshold"
                }
            }
        }
    }

    if ($metrics["128x128_native_stress"]["cases"].Count -ne 6) {
        throw "Model evidence must contain all six separate native 128x128 stress cases"
    }
    if ($manifest["files"].Count -ne 88 -or $metrics["golden_exports"]["file_count"] -ne 88) {
        throw "Golden manifest must list exactly 88 generated .mem/.hex payloads"
    }
    foreach ($entry in $manifest["files"]) {
        if ($entry["path"] -notmatch '^golden/.+\.(?:hex|mem)$' -or $entry["word_count"] -le 0) {
            throw "Golden manifest contains an invalid path or empty payload entry: $($entry['path'])"
        }
        Assert-FreshNonemptyFile `
            -Path (Join-Path $EvidenceDir $entry["path"]) `
            -StartedUtc $StartedUtc
    }

    Write-Host "[model] evidence fresh: 30 pairs/mode, 6 native stress cases, 88 golden payloads"
}

function Get-LegacyExpectedFiles {
    $paths = @(
        "sw\test_vectors\mode0_denoise_input.mem",
        "sw\test_vectors\mode0_denoise_conv1_out.mem",
        "sw\test_vectors\mode1_deblur_input.mem",
        "sw\test_vectors\mode1_deblur_conv1_out.mem",
        "sw\test_vectors\unit_mac_pixels.hex",
        "sw\test_vectors\unit_mac_weights.hex",
        "sw\test_vectors\unit_mac_bias.hex",
        "sw\test_vectors\unit_mac_expected.hex",
        "sw\test_vectors\mode0_denoise_input.hex",
        "sw\test_vectors\mode0_denoise_w1.hex",
        "sw\test_vectors\mode1_deblur_w1.hex",
        "sw\test_vectors\mode0_denoise_b1.hex",
        "sw\test_vectors\mode1_deblur_b1.hex"
    )
    return $paths | ForEach-Object { Join-Path $Root $_ }
}

try {
    Write-Host "Gate 1 verifier (selector: $Gate)"

    if ($Gate -eq "RTL") {
        $powerShell = Get-ApplicationPath -Name "pwsh.exe"
        if (-not $powerShell) { $powerShell = Get-ApplicationPath -Name "pwsh" }
        if (-not $powerShell) { throw "PowerShell 7 (pwsh) is required to run Gate 2" }
        $gate2Script = Join-Path $Root "scripts\run_gate2.ps1"
        Require-File -Path $gate2Script -Description "Gate 2 regression runner"
        $gate2Args = @("-NoProfile", "-File", $gate2Script)
        if (-not [string]::IsNullOrWhiteSpace($IcarusBin)) { $gate2Args += @("-IcarusBin", $IcarusBin) }
        $gate2StartedUtc = [datetime]::UtcNow
        $gate2Output = Invoke-CheckedChild -Stage "Gate 2 RTL regression" -Executable $powerShell -Arguments $gate2Args
        if ($gate2Output -match '(?im)(?:\[FAIL\]|\[ERROR\]|\bERROR\s*:|\bFATAL\s*:|\bMISMATCH\b)') {
            throw "[Gate 2 RTL regression] output contains a failure or fatal marker"
        }
        Assert-FreshNonemptyFile -Path (Join-Path $EvidenceDir "rtl_vs_golden_diff.json") -StartedUtc $gate2StartedUtc
        Write-Host "Gate 2 verification passed."
        exit 0
    }

    $python = Get-ApplicationPath -Name "python.exe"
    if (-not $python) {
        $python = Get-ApplicationPath -Name "python"
    }
    if (-not $python) {
        throw "Python was not found on PATH; install Python 3.13 and the documented CPU packages"
    }

    $checkpointRequired = @(
        "sw\evaluate_export.py",
        "sw\verify_golden_exports.py",
        "sw\trained_64x64\heldout_test_set.npz",
        "sw\trained_64x64\quant_params.json"
    )
    foreach ($relativePath in $checkpointRequired) {
        Require-File -Path (Join-Path $Root $relativePath) -Description "model input"
    }
    if ([string]::IsNullOrWhiteSpace($CheckpointDir)) {
        throw "Checkpoint directory is not configured; set VLSI_CNN_CHECKPOINT_DIR to the local directory containing mode0_denoise.pt and mode1_deblur.pt"
    }
    if (-not (Test-Path -LiteralPath $CheckpointDir -PathType Container)) {
        throw "Checkpoint directory does not exist: $CheckpointDir"
    }
    foreach ($name in @("mode0_denoise.pt", "mode1_deblur.pt")) {
        Require-File -Path (Join-Path $CheckpointDir $name) -Description "QAT checkpoint"
    }

    $runLegacy = $Gate -eq "All"
    $iverilog = $null
    $resolvedIcarusBin = $null
    if ($runLegacy) {
        if ([string]::IsNullOrWhiteSpace($IcarusBin)) {
            $IcarusBin = $env:IVERILOG_BIN
        }
        if (-not [string]::IsNullOrWhiteSpace($IcarusBin)) {
            if (-not (Test-Path -LiteralPath $IcarusBin -PathType Container)) {
                throw "Icarus binary directory does not exist: $IcarusBin"
            }
            $resolvedIcarusBin = (Resolve-Path -LiteralPath $IcarusBin).Path
            $iverilog = Join-Path $resolvedIcarusBin "iverilog.exe"
            $vvp = Join-Path $resolvedIcarusBin "vvp.exe"
        }
        else {
            $iverilog = Get-ApplicationPath -Name "iverilog.exe"
            $vvp = Get-ApplicationPath -Name "vvp.exe"
            if (-not $iverilog -or -not $vvp) {
                throw "Icarus was not found; add iverilog.exe and vvp.exe to PATH or set IVERILOG_BIN"
            }
            $resolvedIcarusBin = Split-Path -Parent $iverilog
        }
        Require-File -Path $iverilog -Description "Icarus compiler"
        Require-File -Path $vvp -Description "Icarus runtime"

        $powerShell = Get-ApplicationPath -Name "pwsh.exe"
        if (-not $powerShell) {
            $powerShell = Get-ApplicationPath -Name "pwsh"
        }
        if (-not $powerShell) {
            throw "PowerShell 7 (pwsh) is required to run scripts/run_sim.ps1"
        }
        Require-File -Path (Join-Path $Root "scripts\run_sim.ps1") -Description "legacy simulation runner"
        Require-Directory -Path (Join-Path $Root "hw_rtl\rtl") -Description "RTL source directory"
        foreach ($path in Get-LegacyExpectedFiles) {
            Require-File -Path $path -Description "legacy test vector"
        }
        foreach ($top in @("tb_cnn_top", "tb_conv_pe", "tb_mac_3x3_relu", "tb_memory_blocks")) {
            Require-File `
                -Path (Join-Path $Root "hw_rtl\tb\$top.v") `
                -Description "legacy testbench"
        }
    }

    if ($runLegacy) {
        $legacyBenches = @(
            @{
                Name = "tb_cnn_top"
                Checks = @(
                    @{ Pattern = '^\[PASS\] MODE 0: 36/36 OUTPUT COCOK$'; Count = 1; Label = "mode 0 36/36" },
                    @{ Pattern = '^\[PASS\] MODE 1: 36/36 OUTPUT COCOK$'; Count = 1; Label = "mode 1 36/36" },
                    @{ Pattern = '^FULL DUAL-MODE CNN TEST PASSED$'; Count = 1; Label = "dual-mode completion" }
                )
            },
            @{
                Name = "tb_conv_pe"
                Checks = @(
                    @{ Pattern = '^\[PASS\] Kasus \d+ \| RTL=.*\| Golden=.*$'; Count = 10; Label = "10 passing cases" },
                    @{ Pattern = '^=== CONV PE RESULT: 10/10 PASS ===$'; Count = 1; Label = "10/10 summary" }
                )
            },
            @{
                Name = "tb_mac_3x3_relu"
                Checks = @(
                    @{ Pattern = '^\[PASS\] Kasus \d+ \| RTL =.*\| Golden =.*$'; Count = 10; Label = "10 passing cases" },
                    @{ Pattern = '^=== TOTAL MAC\+ReLU: 10/10 PASS ===$'; Count = 1; Label = "10/10 summary" }
                )
            },
            @{
                Name = "tb_memory_blocks"
                Checks = @(
                    @{ Pattern = '^\[PASS\] Dual-Mode Weight & Bias ROM: 144/144 akses \(Mode 0 & 1\) COCOK!$'; Count = 1; Label = "144/144 ROM reads" },
                    @{ Pattern = '^\[PASS\] Line Buffer 3x3: 36/36 jendela valid COCOK 100%[!]$'; Count = 1; Label = "36/36 line-buffer windows" }
                )
            }
        )

        foreach ($bench in $legacyBenches) {
            $output = Invoke-CheckedChild `
                -Stage "legacy $($bench.Name)" `
                -Executable $powerShell `
                -Arguments @(
                    "-NoProfile",
                    "-File",
                    (Join-Path $Root "scripts\run_sim.ps1"),
                    "-TopTb",
                    $bench.Name,
                    "-IcarusBin",
                    $resolvedIcarusBin
                )
            Assert-NoFailureMarkers -Output $output -Stage $bench.Name
            foreach ($check in $bench.Checks) {
                Assert-MarkerCount `
                    -Output $output `
                    -Pattern $check.Pattern `
                    -Expected $check.Count `
                    -Description "$($bench.Name) $($check.Label)"
            }
            if ($bench.Name -in @("tb_conv_pe", "tb_mac_3x3_relu")) {
                Assert-SequentialCaseIds `
                    -Output $output `
                    -Pattern '^\[PASS\] Kasus (\d+)' `
                    -Count 10 `
                    -Description "$($bench.Name) passing cases"
            }
            Write-Host "[legacy] PASS $($bench.Name): $($bench.Checks.Label -join ', ')"
        }
    }

    $evaluationStartedUtc = [datetime]::UtcNow
    $evaluatorOutput = Invoke-CheckedChild `
        -Stage "model evaluator/exporter" `
        -Executable $python `
        -Arguments @(
            "-P",
            "-B",
            (Join-Path $Root "sw\evaluate_export.py"),
            "--pair-fixture",
            (Join-Path $Root "sw\trained_64x64\heldout_test_set.npz"),
            "--checkpoint-dir",
            $CheckpointDir,
            "--bank-dir",
            (Join-Path $Root "sw\trained_64x64"),
            "--output-dir",
            $EvidenceDir,
            "--torch-threads",
            "1"
        )
    Assert-NoFailureMarkers -Output $evaluatorOutput -Stage "model evaluator/exporter"
    Assert-MarkerCount `
        -Output $evaluatorOutput `
        -Pattern '^mode=0 role=denoise pairs=30 .*passed=True$' `
        -Expected 1 `
        -Description "mode 0 evaluator result"
    Assert-MarkerCount `
        -Output $evaluatorOutput `
        -Pattern '^mode=1 role=deblur pairs=30 .*passed=True$' `
        -Expected 1 `
        -Description "mode 1 evaluator result"
    Assert-MarkerCount `
        -Output $evaluatorOutput `
        -Pattern '^native_128_stress_cases=6 golden_files=88 output=' `
        -Expected 1 `
        -Description "native stress and golden export result"
    Test-ModelEvidence -StartedUtc $evaluationStartedUtc

    $manifestOutput = Invoke-CheckedChild `
        -Stage "independent golden manifest verification" `
        -Executable $python `
        -Arguments @(
            "-P",
            "-B",
            (Join-Path $Root "sw\verify_golden_exports.py"),
            "--root",
            $EvidenceDir
        )
    Assert-MarkerCount `
        -Output $manifestOutput `
        -Pattern '^Golden manifest verified:' `
        -Expected 1 `
        -Description "independent golden manifest verification"

    if ($Gate -eq "All") {
        $powerShell = Get-ApplicationPath -Name "pwsh.exe"
        if (-not $powerShell) { $powerShell = Get-ApplicationPath -Name "pwsh" }
        if (-not $powerShell) { throw "PowerShell 7 (pwsh) is required to run Gate 2" }
        $gate2Script = Join-Path $Root "scripts\run_gate2.ps1"
        Require-File -Path $gate2Script -Description "Gate 2 regression runner"
        $gate2Args = @("-NoProfile", "-File", $gate2Script, "-IcarusBin", $resolvedIcarusBin)
        $gate2Output = Invoke-CheckedChild -Stage "Gate 2 RTL regression" -Executable $powerShell -Arguments $gate2Args
        if ($gate2Output -match '(?im)(?:\[FAIL\]|\[ERROR\]|\bERROR\s*:|\bFATAL\s*:|\bMISMATCH\b)') {
            throw "[Gate 2 RTL regression] output contains a failure or fatal marker"
        }
        Assert-FreshNonemptyFile -Path (Join-Path $EvidenceDir "rtl_vs_golden_diff.json") -StartedUtc $evaluationStartedUtc
    }

    Write-Host "Gate verification passed (selector: $Gate)."
    exit 0
}
catch {
    [Console]::Error.WriteLine("ERROR: Gate 1 verification failed: {0}", $_.Exception.Message)
    exit 1
}
