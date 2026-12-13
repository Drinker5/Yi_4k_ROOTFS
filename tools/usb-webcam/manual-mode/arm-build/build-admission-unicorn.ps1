param(
    [string]$TempRoot = 'F:\TEMP\opencode'
)

$ErrorActionPreference = 'Stop'
$image = 'yi-manual-mode-arm-toolchain:bookworm-gcc12.2.0-14'
$imageIdExpected = 'sha256:9fa7c2e7b473d3115545e6b93cf8ba357878485446ff18e8db0cce0c3efe8d2f'
$expectedObject = '7c24c0e11b94ee3467af360b8b30d18592626499232df68c0194f775fa89fa13'
$expectedElf = 'f1eda30bce7708eb5ce485d12ed8716fed3dfeb85ee01ac1a44a935736e7e97a'
$expectedSource = @{
    'admission.c' = '61543c980559c81e5e6e65125312fbfea145fd1cc7bee0e2ee66dfe004a09883'
    'admission.h' = '22c294700651051b5538bdec4ce2bac0fe9f1c4ae6309118c5eee0ee4d390ea5'
}

$runId = [guid]::NewGuid().ToString('N')
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
$sourceDir = Join-Path $repoRoot 'tools\usb-webcam\manual-mode\admission'
$workDir = Join-Path $TempRoot "yi-admission-unicorn-$runId"
$snapshotDir = Join-Path $workDir 'src'
$outputDir = Join-Path $workDir 'out'
$runnerPath = Join-Path $workDir 'build.sh'
$container = "yi-admission-link-$runId"
$label = "org.yi4k.temp-task=admission-unicorn-$runId"

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'docker executable not found'
}
New-Item -ItemType Directory -Force $snapshotDir, $outputDir | Out-Null
foreach ($name in $expectedSource.Keys) {
    $src = Join-Path $sourceDir $name
    Copy-Item -LiteralPath $src -Destination (Join-Path $snapshotDir $name)
    $hash = (Get-FileHash -LiteralPath (Join-Path $snapshotDir $name) -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($hash -ne $expectedSource[$name]) {
        throw "Refusing source not matching admission fixture pin: $name"
    }
}
$localImageId = docker image inspect $image --format '{{.Id}}'
if ($LASTEXITCODE -ne 0 -or $localImageId -ne $imageIdExpected) {
    throw "Expected existing local image $image ($imageIdExpected); no pull attempted"
}

# Scratch executable is solely for the pinned RAM/Unicorn fixture, never firmware.
$cmd = @'
set -eu
G=arm-linux-gnueabi-gcc
LD=arm-linux-gnueabi-ld
N=arm-linux-gnueabi-nm
R=arm-linux-gnueabi-readelf
$G -dumpfullversion -dumpversion | grep -qx 12.2.0
dpkg-query -W -f='${Version}' gcc-12-arm-linux-gnueabi | grep -qx 12.2.0-14cross1
echo "GCC_TARGET:"
$G -dumpmachine
$G --version | head -1
$LD --version | head -1
$G -I/src -c /src/admission.c -o /out/admission-armv7.o \
    -std=c11 -ffreestanding -O2 -Wall -Wextra -Werror \
    -mcpu=cortex-a9 -marm -mfloat-abi=soft -mabi=aapcs-linux \
    -fno-common -fno-pic
$N -u /out/admission-armv7.o > /tmp/undefined
if test -s /tmp/undefined; then cat /tmp/undefined; exit 32; fi
echo "OBJECT_UNDEFINED_IMPORTS: none"
$R -h -A /out/admission-armv7.o
sha256sum /out/admission-armv7.o
$LD -Ttext=0x100000 -e admission_init --build-id=none \
    -o /out/admission-fix-test.elf /out/admission-armv7.o
$R -h -lW /out/admission-fix-test.elf
$N -n /out/admission-fix-test.elf
sha256sum /out/admission-fix-test.elf
'@
[System.IO.File]::WriteAllText(
    $runnerPath,
    (($cmd -replace "`r`n", "`n") + "`n"),
    [System.Text.Encoding]::ASCII
)

docker run --rm --name $container --label $label --network none --platform linux/amd64 `
    --read-only --tmpfs /tmp:rw,nosuid,size=64m `
    --mount "type=bind,source=$snapshotDir,target=/src,readonly" `
    --mount "type=bind,source=$outputDir,target=/out" `
    --mount "type=bind,source=$runnerPath,target=/build.sh,readonly" `
    --entrypoint /bin/sh $image /build.sh
$buildCode = $LASTEXITCODE
if ($buildCode -ne 0) { throw "Offline ARM build/link failed: $buildCode; temp=$workDir" }

$object = Join-Path $outputDir 'admission-armv7.o'
$elf = Join-Path $outputDir 'admission-fix-test.elf'
if (-not (Test-Path -LiteralPath $object -PathType Leaf) -or
    -not (Test-Path -LiteralPath $elf -PathType Leaf)) {
    throw "Expected scratch outputs missing; temp=$workDir"
}
$objectHash = (Get-FileHash -LiteralPath $object -Algorithm SHA256).Hash.ToLowerInvariant()
$elfHash = (Get-FileHash -LiteralPath $elf -Algorithm SHA256).Hash.ToLowerInvariant()
"BUILD_LINK_EXIT=$buildCode"
"OBJECT=$object"
"OBJECT_SHA256=$objectHash"
"ELF=$elf"
"ELF_SHA256=$elfHash"
"TEMP=$workDir"
if ($objectHash -ne $expectedObject) {
    throw "ARM object differs from pinned SHA; expected=$expectedObject actual=$objectHash; temp=$workDir"
}
if ($elfHash -ne $expectedElf) {
    throw "Scratch ELF differs from fixture pin; expected=$expectedElf actual=$elfHash; temp=$workDir"
}
"FIXTURE_PINS_MATCH=1"
