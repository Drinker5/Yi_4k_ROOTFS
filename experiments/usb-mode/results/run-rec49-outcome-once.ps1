param(
    [Parameter(Mandatory)][string]$Probe,
    [Parameter(Mandatory)][string]$Output
)
$ErrorActionPreference = 'Stop'
$watchdog = Join-Path (Split-Path -Parent $PSScriptRoot) 'run_dshow_stage_probe.py'
if ((Get-FileHash -LiteralPath $Probe).Hash -ne '806e682d7f78b91b6ac81264a148fb1a593e322a3770db617e817cbb2684e7d1' -or
    (Get-FileHash -LiteralPath $watchdog).Hash -ne 'dcc9f52a16c3c5d95e0b0bbd3e6b40c329e0d02df6e2801263840f45a79a88c8') {
    throw 'Probe or watchdog changed.'
}
if ((Test-Path -LiteralPath $Output) -or !(Test-Path -LiteralPath (Split-Path -Parent $Output) -PathType Container)) {
    throw 'Missing report parent or attempt already recorded.'
}
Write-Host 'Only press Enter if YI Webcam is ready by 15 seconds from camera power-on. Otherwise close this window.'
$null = Read-Host
$camera = @(Get-PnpDevice -PresentOnly | Where-Object {
    $_.FriendlyName -eq 'Amba Video Class MJPG+H264' -and $_.Class -eq 'Camera'
})
if ($camera.Count -ne 1 -or $camera[0].Status -ne 'OK' -or
    $camera[0].InstanceId -notmatch '^USB\\VID_4255&PID_00BF(?:&|\\)') {
    throw 'Expected unique, healthy YI Webcam not found. Capture not started.'
}
python -B $watchdog $Probe $Output --live
exit $LASTEXITCODE
