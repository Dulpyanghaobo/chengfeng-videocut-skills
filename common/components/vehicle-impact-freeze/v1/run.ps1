[CmdletBinding()]
param(
    [string]$Config,
    [string]$Left,
    [string]$Right,
    [ValidateSet('+X','-X','+Y','-Y')][string]$LeftForward = '-Y',
    [ValidateSet('+X','-X','+Y','-Y')][string]$RightForward = '-Y',
    [double]$LeftLengthM,
    [double]$RightLengthM,
    [string]$OutputDir,
    [string]$Blender = 'blender',
    [switch]$Render
)
$ErrorActionPreference = 'Stop'
function Select-Car([string]$Side) {
    Add-Type -AssemblyName System.Windows.Forms
    $picker = New-Object System.Windows.Forms.OpenFileDialog
    $picker.Title = "Select the $Side car"
    $picker.Filter = 'Car models (*.glb;*.gltf;*.blend)|*.glb;*.gltf;*.blend'
    try {
        if ($picker.ShowDialog() -eq 'OK') { return $picker.FileName }
    } finally { $picker.Dispose() }
}
function Run-Blender([string[]]$Arguments) {
    & $Blender @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Blender exited with code $LASTEXITCODE" }
}
if ($Config -and ($Left -or $Right)) { throw 'Choose a job JSON or a pair of models.' }
if (-not ($Config -or $Left -or $Right)) {
    $Left = Select-Car 'LEFT'
    if (-not $Left) { return }
    $Right = Select-Car 'RIGHT'
    if (-not $Right) { return }
}
if ($Config) {
    $Config = (Resolve-Path -LiteralPath $Config).Path
    $parent = Split-Path -LiteralPath $Config
} else {
    if (-not ($Left -and $Right)) { throw 'Both -Left and -Right are required.' }
    $Left = (Resolve-Path -LiteralPath $Left).Path
    $Right = (Resolve-Path -LiteralPath $Right).Path
    $parent = Split-Path -LiteralPath $Left
}
if (-not $OutputDir) {
    $OutputDir = Join-Path $parent ("impact-{0}-{1}" -f (Get-Date -Format 'yyyyMMdd-HHmmssfff'), $PID)
}
$OutputDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDir)
[void][IO.Directory]::CreateDirectory($OutputDir)
if (Get-ChildItem -LiteralPath $OutputDir -Force | Select-Object -First 1) {
    throw "Use an empty output folder. Previous files are preserved: $OutputDir"
}
if (-not $Config) {
    $Config = Join-Path $OutputDir 'models.json'
    $job = [ordered]@{
        version = 1
        seed = 32
        left = [ordered]@{file = $Left; forward = $LeftForward}
        right = [ordered]@{file = $Right; forward = $RightForward}
    }
    if ($PSBoundParameters.ContainsKey('LeftLengthM')) { $job.left['length_m'] = $LeftLengthM }
    if ($PSBoundParameters.ContainsKey('RightLengthM')) { $job.right['length_m'] = $RightLengthM }
    $job | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $Config -Encoding UTF8
}
$blend = Join-Path $OutputDir 'impact.blend'
Run-Blender @('-b', '--python-exit-code', '1', '-P', (Join-Path $PSScriptRoot 'build.py'), '--', $Config, $blend)
Run-Blender @('-b', $blend, '--python-exit-code', '1', '-P', (Join-Path $PSScriptRoot 'verify.py'), '--', (Join-Path $OutputDir 'checks.json'))
if ($Render) {
    $frames = Join-Path $OutputDir 'frames'
    Run-Blender @('-b', $blend, '--python-exit-code', '1', '-P', (Join-Path $PSScriptRoot 'render.py'), '--', $frames, '100', 'all')
    Run-Blender @('-b', '--python-exit-code', '1', '-P', (Join-Path $PSScriptRoot 'assemble.py'), '--', $frames, (Join-Path $OutputDir 'impact.mp4'))
}
Write-Output "Output: $OutputDir"

