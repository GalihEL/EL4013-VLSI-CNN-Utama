[CmdletBinding()]
param(
    [string]$Port='',
    [string]$Image='',
    [ValidateSet(0,1)]
    [int]$Mode=0
)
$ErrorActionPreference='Stop'
$python=Join-Path $env:LOCALAPPDATA 'EL4013-ZERO7-Pico/venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $python)) {
    python -m venv (Join-Path $env:LOCALAPPDATA 'EL4013-ZERO7-Pico/venv')
    if ($LASTEXITCODE -ne 0) {throw 'Python venv failed'}
    & $python -m pip install mpremote pillow
    if ($LASTEXITCODE -ne 0) {throw 'Install failed'}
}
if (!$Port) {
    & $python -m mpremote connect list
    if ($LASTEXITCODE -ne 0) {throw 'Could not list MicroPython devices'}
    return
}
if ($Port -notmatch '^COM[0-9]+$') { throw 'Choose the COM number of the Pico H' }
$program=Join-Path $PSScriptRoot 'pico/run_pc.py'
if ($Image) {
    & $python $program --port $Port --image $Image --mode $Mode
} else {
    & $python $program --port $Port
}
if ($LASTEXITCODE -ne 0) {throw 'Pico test failed. See messages above.'}
