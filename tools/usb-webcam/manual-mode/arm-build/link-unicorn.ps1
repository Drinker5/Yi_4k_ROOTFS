param(
    [Parameter(Mandatory = $true)]
    [string]$ObjectPath,
    [string]$TempRoot = 'F:\TEMP\opencode'
)

$ErrorActionPreference = 'Stop'
$packageVersion = '2.40-2+18+b1'
$packageFile = "binutils-arm-none-eabi_${packageVersion}_amd64.deb"
$baseImage = 'debian:bookworm-slim'
$baseImageId = 'sha256:b1cc73e64d14d8ef890b767427fe0cc67eb4b78ee513cc7166e739f25e2de095'
$expectedObject = 'c174ebe65999757778ab7d833086a5625a507c6c0947c2b0f6ce2660d599746a'
$expectedElf = '46df7b54cdbcbd150a5a44acf7387d4dba1e1434b69bc83e585d1cd5c0e12570'
$runId = [guid]::NewGuid().ToString('N')
$workDir = Join-Path $TempRoot "yi-manual-mode-unicorn-link-$runId"
$depsDir = Join-Path $workDir 'deps'
$outputDir = Join-Path $workDir 'out'
$object = (Resolve-Path -LiteralPath $ObjectPath).Path
$setupName = "yi-mm-ld-setup-$runId"
$linkName = "yi-mm-ld-offline-$runId"
$label = "org.yi4k.temp-task=manual-mode-unicorn-link-$runId"

if ((Get-FileHash -LiteralPath $object -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedObject) {
    throw "Refusing unexpected relocatable object: $object"
}
New-Item -ItemType Directory -Force $depsDir, $outputDir | Out-Null
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'docker executable not found'
}
$imageId = docker image inspect $baseImage --format '{{.Id}}'
if ($LASTEXITCODE -ne 0 -or $imageId -ne $baseImageId) {
    throw "Expected local $baseImage ($baseImageId); refusing pull or substitute"
}

# Network is used only to fetch the pinned Debian linker package into this temp directory.
docker run --rm --name $setupName --label $label --network default --platform linux/amd64 `
    --mount "type=bind,source=$depsDir,target=/deps" $baseImage `
    sh -c "set -eu; apt-get update -qq; cd /deps; apt-get download binutils-arm-none-eabi=$packageVersion"
if ($LASTEXITCODE -ne 0) { throw "Linker package setup failed: $LASTEXITCODE; temp=$workDir" }
if (-not (Test-Path -LiteralPath (Join-Path $depsDir $packageFile) -PathType Leaf)) {
    throw "Pinned linker package missing; temp=$workDir"
}

# Install inside a disposable container, then link with no network access.
# This pinned ELF is for RAM-only Unicorn tests; never use it for firmware,
# bootloader, ROM/flash, physical USB, or device installation.
docker run --rm --name $linkName --label $label --network none --platform linux/amd64 `
    --mount "type=bind,source=$depsDir,target=/deps,readonly" `
    --mount "type=bind,source=$object,target=/src/manual-mode-armv7.o,readonly" `
    --mount "type=bind,source=$outputDir,target=/out" $baseImage `
    sh -c "set -eu; dpkg -i /deps/$packageFile >/dev/null; test `$(dpkg-query -W -f='`${Version}' binutils-arm-none-eabi) = '$packageVersion'; arm-none-eabi-ld -Ttext=0x100000 -e manual_mode_init --build-id=none -o /out/manual-test.elf /src/manual-mode-armv7.o; arm-none-eabi-readelf -h -lW /out/manual-test.elf; arm-none-eabi-nm -n /out/manual-test.elf; sha256sum /out/manual-test.elf"
$linkCode = $LASTEXITCODE
if ($linkCode -ne 0) { throw "Offline scratch link failed: $linkCode; temp=$workDir" }

$elf = Join-Path $outputDir 'manual-test.elf'
if (-not (Test-Path -LiteralPath $elf -PathType Leaf)) { throw "Scratch ELF missing; temp=$workDir" }
$hash = (Get-FileHash -LiteralPath $elf -Algorithm SHA256).Hash.ToLowerInvariant()
"LINK_EXIT=$linkCode"
"OBJECT_SHA256=$expectedObject"
"ELF=$elf"
"ELF_SHA256=$hash"
"TEMP=$workDir"
Remove-Item -LiteralPath $depsDir -Recurse -Force
if ($hash -ne $expectedElf) {
    throw "Scratch ELF differs from integration-fixture pin; expected=$expectedElf actual=$hash; temp=$workDir"
}
"PIN_MATCH=1"
