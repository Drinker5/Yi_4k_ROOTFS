param(
    [string]$TempRoot = 'F:\TEMP\opencode'
)

$ErrorActionPreference = 'Stop'
$image = 'yi-manual-mode-arm-toolchain:bookworm-gcc12.2.0-14'
$expectedLabel = 'manual-mode relocatable ARM object toolchain'
$runId = [guid]::NewGuid().ToString('N')
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
$sourceDir = Join-Path $PSScriptRoot '..'
$workDir = Join-Path $TempRoot "yi-manual-mode-arm-$runId"
$snapshotDir = Join-Path $workDir 'src'
$outputDir = Join-Path $workDir 'out'

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'docker executable not found'
}
New-Item -ItemType Directory -Force $snapshotDir, $outputDir | Out-Null
foreach ($name in 'manual-mode.c', 'manual-mode.h', 'usb-choice.c', 'usb-choice.h') {
    Copy-Item -LiteralPath (Join-Path $sourceDir $name) -Destination (Join-Path $snapshotDir $name)
}

$snapshotHashes = @{}
foreach ($name in 'manual-mode.c', 'manual-mode.h', 'usb-choice.c', 'usb-choice.h') {
    $snapshotHashes[$name] = (Get-FileHash -LiteralPath (Join-Path $snapshotDir $name) -Algorithm SHA256).Hash.ToLowerInvariant()
    $repoSource = Join-Path (Join-Path $repoRoot 'tools\usb-webcam\manual-mode') $name
    $repoHash = (Get-FileHash -LiteralPath $repoSource -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($snapshotHashes[$name] -ne $repoHash) {
        throw "Source snapshot mismatch: $name"
    }
}

$buildScriptSha = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot 'build.sh') -Algorithm SHA256).Hash.ToLowerInvariant()
$inspect = docker image inspect $image 2>$null
$needsBuild = $LASTEXITCODE -ne 0
if (-not $needsBuild) {
    $currentImage = ($inspect | ConvertFrom-Json)[0]
    $labels = $currentImage.Config.Labels
    $needsBuild = ($labels.'org.yi4k.purpose' -ne $expectedLabel) -or
        ($labels.'org.yi4k.build-script.sha256' -ne $buildScriptSha) -or
        ($labels.'org.opencontainers.image.base.digest' -ne 'debian@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e') -or
        ($labels.'org.yi4k.base.image-id' -ne 'sha256:b1cc73e64d14d8ef890b767427fe0cc67eb4b78ee513cc7166e739f25e2de095')
}
if ($needsBuild) {
    docker build --network default --pull=false --build-arg "BUILD_SCRIPT_SHA256=$buildScriptSha" --tag $image (Join-Path $PSScriptRoot '.')
    if ($LASTEXITCODE -ne 0) { throw "Toolchain image build failed: $LASTEXITCODE" }
    $inspect = docker image inspect $image
}
$metadata = ($inspect | ConvertFrom-Json)[0]
$label = $metadata.Config.Labels.'org.yi4k.purpose'
if ($label -ne $expectedLabel -or $metadata.Config.Labels.'org.yi4k.build-script.sha256' -ne $buildScriptSha) {
    throw "Refusing unverified image '$image' (purpose label mismatch)"
}

docker run --rm --name "yi-mm-arm-$runId" `
    --label "org.yi4k.build-id=$runId" `
    --network none --read-only --tmpfs /tmp:rw,nosuid,size=64m `
    --mount "type=bind,source=$snapshotDir,target=/src,readonly" `
    --mount "type=bind,source=$outputDir,target=/out" `
    $image
$buildCode = $LASTEXITCODE
if ($buildCode -ne 0) { throw "Offline ARM build failed: $buildCode; temp=$workDir" }

$object = Join-Path $outputDir 'manual-mode-armv7.o'
if (-not (Test-Path -LiteralPath $object -PathType Leaf)) { throw "Object missing; temp=$workDir" }
$hash = (Get-FileHash -LiteralPath $object -Algorithm SHA256).Hash.ToLowerInvariant()
"BUILD_EXIT=$buildCode"
"OBJECT=$object"
"OBJECT_SHA256=$hash"
"TEMP=$workDir"
"SOURCE_SHA256=$($snapshotHashes | ConvertTo-Json -Compress)"
