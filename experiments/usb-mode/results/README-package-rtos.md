# Offline RTOS packaging

`package-rtos.py` checks explicitly supplied parent, RTOS, packer SHA-256 and
sizes. It accepts a new, nonexistent output directory only. Its container
checker is deliberately limited to the exact YDXJ_Z16 structure and length
supported by `check_image_container.inspect`; it rejects Python `-O` because
that checker uses assertions. This is packaging, not evidence that an RTOS
implements diagnostics, that a Linux service is present, or that a device may
install the result. It does not modify any other partition or add a service.
Expected sizes are mandatory for parent and raw RTOS; the tool is pinned by
mandatory SHA-256, with its measured size recorded in the manifest. The
verified tool snapshot is copied to `work` and its hash checked before and
after each invocation; the external original is not executed or modified.
The result is reread and compared with the checked snapshot after the final
extraction subprocess, before writing the manifest.
The retained `parent.bin` and `control.bin` are also reread and compared
against the verified parent snapshot and each other at that point.

The output contains the copied parent, extracted sections, exact round-trip
control, result, re-extracted sections, four packer logs, and a manifest with
commands, input/output/tool hashes and partition differences. An error after
the output directory is created leaves it for inspection; choose a fresh
directory for another run. The caller must independently verify provenance,
integration, function, ABI and installation authorization.

Run local tests. The synthetic packer cases use a previous successful
packaging-selftest directory as their read-only fixture; they do not execute the
real packer. Without `YI_PACKAGE_FIXTURE`, those five cases are skipped.

```powershell
$env:TEMP='Z:\opencode'; $env:TMP='Z:\opencode'
$env:YI_PACKAGE_FIXTURE='F:\TEMP\opencode\yi-preserved-20261219\packaging-selftest-2b69d7b411504460b3dfd20395e01e6e'
py -3 -B experiments/usb-mode/results/test-package-rtos.py
```

Example packaging-only selftest, with verified local files; `$out` must not
exist. This particular RTOS is already in this parent, so the resulting image
must be identical and **is not diagnostic firmware**.

```powershell
$base = 'F:\TEMP\opencode\yi-preserved-20261219'
$out = Join-Path $base ('packaging-selftest-' + [guid]::NewGuid().ToString('N'))
py -3 -B experiments/usb-mode/results/package-rtos.py `
  --parent "$base\yi-localbusy-v2-2749r-20261219-r4.experimental.bin" `
  --parent-sha256 b359b100831e3d888a87cd8afdbc333ab7eacd1404b8fc51a612c8f2c254a716 --parent-size 59188220 `
  --rtos "$base\yi-localbusy-v2-2749r-marked.a9s" `
  --rtos-sha256 38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9 --rtos-size 7491432 `
  --packer 'F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\src\amba_fwpak_yi.py' `
  --packer-sha256 239d7831d8bfe9dd72a19f977c6e3c6317aafa22bbc99abdf14cff2caafd8fc2 `
  --purpose packaging-selftest --out-dir $out
```

For a future integrated RTOS, supply its independently verified path, size and
hash and choose `--purpose rtos-package`. This builder only permits RTOS
replacement of the same size; it cannot assemble an RFS change.
