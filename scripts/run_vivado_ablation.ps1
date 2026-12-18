[CmdletBinding()]
param(
    [string]$Vivado = "C:\AMDDesignTools\2026.2\Vivado\bin\vivado.bat",
    [ValidateSet("All", "Baseline", "Proposed", "Board", "BankBaseline", "BankProposed")]
    [string]$Variant = "All",
    [ValidateSet(64, 128)]
    [int[]]$Size = @(64, 128),
    [ValidateSet(1, 4, 8)]
    [int[]]$PE = @(1, 4, 8),
    [ValidateRange(1, 8)]
    [int]$Threads = 1,
    [ValidateRange(0, 65536)]
    [int]$MinFreePhysicalMiB = 2048,
    [ValidateRange(0, 65536)]
    [int]$MinFreeVirtualMiB = 4096,
    [switch]$SynthesisOnly
)

$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $false
$root = Split-Path -Parent $PSScriptRoot
$tool = (Get-Command $Vivado -CommandType Application -ErrorAction Stop).Source
$buildDir = New-Item -ItemType Directory -Force (Join-Path $root "fpga/build")
$stamp = [DateTime]::UtcNow.ToString("yyyyMMddTHHmmssfffffffZ")
$reportDir = (New-Item -ItemType Directory (Join-Path $root "fpga/reports/$stamp") -Force).FullName
$tcl = Join-Path $root "fpga/implement_cnn.tcl"
$rtlHashes = [ordered]@{}
foreach ($file in Get-ChildItem -LiteralPath (Join-Path $root "hw_rtl/rtl") -Filter "*.v" -File | Sort-Object Name) {
    $rtlHashes[$file.Name] = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
}

$variants = @($Variant.ToLowerInvariant())
if ($Variant -eq "All") {
    $variants = @("baseline", "proposed", "board")
}
$results = [System.Collections.Generic.List[object]]::new()
$licenseFailure = $false
$stopBuilds = $false
$bankProbe = $Variant -in @("BankBaseline", "BankProposed")
$stage = if ($SynthesisOnly -or $bankProbe) { "synth" } else { "all" }

Push-Location (Join-Path $root "sw")
try {
    foreach ($target in $variants) {
        foreach ($dimension in $Size) {
            foreach ($parallelism in $(if ($bankProbe) { 1 } else { $PE })) {
                # Sweep the cores. All also routes the default deployment configuration.
                if ($Variant -eq "All" -and $target -eq "board" -and
                    ($dimension -ne 64 -or $parallelism -ne 8)) { continue }
                $name = if ($bankProbe) { "${target}_${dimension}" } else { "${target}_${dimension}_p${parallelism}" }
                $buildPrefix = Join-Path $buildDir.FullName "${stamp}_${name}"
                $console = Join-Path $reportDir "${name}_console.log"
                $memory = Get-CimInstance -ClassName Win32_OperatingSystem
                $freePhysical = [int][Math]::Floor($memory.FreePhysicalMemory / 1024)
                $freeVirtual = [int][Math]::Floor($memory.FreeVirtualMemory / 1024)
                $memoryMessage = "Host headroom: $freePhysical MiB physical, $freeVirtual MiB virtual; minimums $MinFreePhysicalMiB/$MinFreeVirtualMiB MiB."
                Set-Content -LiteralPath $console -Value $memoryMessage -Encoding utf8
                Write-Host $memoryMessage
                if ($freePhysical -lt $MinFreePhysicalMiB -or $freeVirtual -lt $MinFreeVirtualMiB) {
                    Add-Content -LiteralPath $console -Value "Vivado not launched: insufficient host memory headroom."
                    $results.Add([ordered]@{
                        name = $name
                        exit_code = 1
                        console = Split-Path -Leaf $console
                        failure_kind = "host_memory_preflight"
                    })
                    $stopBuilds = $true
                    break
                }
                & $tool -mode batch -tempDir $buildDir.FullName -log "$buildPrefix.log" `
                    -journal "$buildPrefix.jou" -source $tcl `
                    -tclargs $target $dimension $parallelism $reportDir $Threads $stage 2>&1 |
                    Tee-Object -FilePath $console -Append | Out-Host
                $code = $LASTEXITCODE
                $licenseFailure = [bool](Select-String -LiteralPath $console -SimpleMatch "Common 17-3969")
                $hostMemoryFailure = $code -ne 0 -and [bool](Select-String -LiteralPath $console -Pattern 'out of memory|unable to allocate \d+ bytes')
                $results.Add([ordered]@{
                    name = $name
                    exit_code = $code
                    console = Split-Path -Leaf $console
                    failure_kind = if ($licenseFailure) { "license" } elseif ($hostMemoryFailure) { "host_memory" } else { $null }
                })
                $stopBuilds = $licenseFailure -or $hostMemoryFailure
                if ($stopBuilds) { break }
            }
            if ($stopBuilds) { break }
        }
        if ($stopBuilds) { break }
    }
} finally {
    Pop-Location
}

$record = [ordered]@{
    report_dir = "fpga/reports/$stamp"
    target_part = "xc7s25csga225-1"
    requested = @{ variant = $Variant; sizes = $Size; threads = $Threads; stage = $stage }
    runs = @($results.ToArray())
    rtl_sha256 = $rtlHashes
    vivado_launch_license_failure = $licenseFailure
}
if ($bankProbe) {
    $record["probe_sha256"] = (Get-FileHash -LiteralPath (Join-Path $root "fpga/probes/zero7_frame_store_probe.v") -Algorithm SHA256).Hash.ToLowerInvariant()
} else {
    $record["requested"]["pes"] = $PE
}
$record | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8 (Join-Path $reportDir "run.json")
Write-Host "Vivado run record $reportDir/run.json"
if ($licenseFailure) { exit $results[$results.Count - 1].exit_code }
if (@($results | Where-Object { $_.exit_code -ne 0 }).Count -ne 0) { exit 1 }
