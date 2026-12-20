[CmdletBinding()]
param(
    [ValidateSet('detect','program','spi')]
    [string]$Action='detect',
    [string]$Vivado='C:\AMDDesignTools\2026.2\Vivado\bin\vivado.bat'
)
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$false
$root=$PSScriptRoot
$bit=Join-Path $root 'fpga/reports/zero7_test_100MHz.bit'
$script=Join-Path $root 'fpga/jtag.tcl'
$tool=(Get-Command $Vivado -CommandType Application -ErrorAction Stop).Source
$stamp=[DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffffffZ')
$folder=Join-Path $root "docs/evidence/jtag_$stamp"
New-Item -ItemType Directory -Path $folder | Out-Null
if ($Action -eq 'spi') {
    $bit=Join-Path $root 'pico/spi_125MHz.bit'
    if ((Get-FileHash -LiteralPath $bit -Algorithm SHA256).Hash -ne 'c00d78d1dbc10784bc707d5a6a5ff31f1955d8d6772f2078fd500fae838caba3') {throw 'SPI bitstream mismatch'}
    Write-Output 'Loading SPI image into volatile SRAM. No flash writes.'
} elseif ($Action -eq 'program') {
    $expected=(Get-Content -LiteralPath (Join-Path $root 'fpga/reports/run.json') -Raw | ConvertFrom-Json).bit_sha256
    if (!$expected -or (Get-FileHash -LiteralPath $bit -Algorithm SHA256).Hash -ne $expected) { throw 'Bitstream mismatch' }
    Write-Output 'Loading the test into FPGA SRAM. No flash writes.'
} else {
    Write-Output 'Detection only. No programming.'
}
Push-Location -LiteralPath $folder
try {
    & $tool -mode batch -nojournal -log vivado.log -source $script -tclargs $Action $bit 2>&1 | Tee-Object -FilePath console.log | Out-Host
    $code=$LASTEXITCODE
    $marker=if ($Action -ne 'detect') {'^TEST_PROGRAMMED '} else {'^TEST_DEVICE_FOUND '}
    if ($code -ne 0 -or !(Select-String -LiteralPath console.log -Pattern $marker -Quiet)) {
        throw "JTAG did not complete. See $folder\console.log"
    }
    Write-Output "JTAG log in $folder"
} finally {
    Pop-Location
}
