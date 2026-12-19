# MEM-01 SharePreview endpoint-ID dataflow, 2026-12-20

**Static result: the previous endpoint mismatch is corrected.** The preserved
Linux caller creates its client for program `0x1000000c`, version `1`; the
SharePreview RTOS registration uses the same program/version. The earlier
`0x10000004` attribution was an error: that value was inferred as an endpoint
ID from proc 1 in `ambaipc_clnt_call`, not read from the client-create path.
There is no ID transformation in the analyzed Linux caller wrapper. The call
stops at the dynamic `ambaipc_clnt_create` import, so no claim is made about
downstream library/wire behavior, runtime delivery, all build/ABI variants, or
resource ownership. This does not close MEM-01.

## Linux client-create backward slice

Source is `example_sharepreview`, SHA-256
`fe543c5076f466e10abf935936616bec80be042ae320ce1dceb197a1e04d20b8`,
ELF32 ARM little endian EXEC, metadata imageBase `0x10000`; the first PT_LOAD
maps file offset 0 to VA `0x10000`, so the listed Linux code offsets are
`VA-0x10000`. Runtime load bias is unknown.

The existing full caller export `mem01-linux-example-lifetime-20261220/
preview-main.txt` (SHA-256
`c3a10293fe5093c42484397335092d310d4e50951cce6189a3d05cbc32f5f208`) shows
the main path calls `FUN_000110c4` to obtain the client, then later calls
`ambaipc_clnt_call(client,1,0,0,response,0x18,0xffffffff)`. Thus `1` at that
later call is the procedure number, not the client program ID.

One new isolated, read-only CFG export was made for the complete
`FUN_000110c4` wrapper, body `0x109a8..0x109b3` and `0x110c4..0x110d3`.
Raw bytes were checked against the hash-matched isolated ELF:

| Linux VA | ELF offset | bytes (LE) | instruction / value |
|---|---:|---|---|
| `0x110c4` | `0x10c4` | `01 20 a0 e3` | `mov r2,#1` |
| `0x110c8` | `0x10c8` | `c1 12 a0 e3` | `mov r1,#0x1000000c` |
| `0x110cc` | `0x10cc` | `02 00 a0 e1` | `mov r0,r2` |
| `0x110d0` | `0x10d0` | `34 fe ff ea` | branch to veneer |
| `0x109a8` | `0x09a8` | `00 c6 8f e2` | veneer address setup |
| `0x109ac` | `0x09ac` | `10 ca 8c e2` | veneer address setup |
| `0x109b0` | `0x09b0` | `70 fe bc e5` | indirect branch via PLT/GOT |

Backward register slice at the indirect entry is therefore `r0=1`,
`r1=0x1000000c`, `r2=1`. The export labels the indirect target
`PTR_ambaipc_clnt_create_00021820`; the existing `sharepreview-readelf.txt`
identifies dynamic undefined symbol `ambaipc_clnt_create`. This is the precise
external-library boundary. No local instruction in this wrapper adds,
subtracts, or maps the program value.

The existing primary `ipc01-receiver-20261219/linux-socket.txt` contains the
library-side `ambaipc_clnt_create` implementation, but that is not this
executable's PLT target body and does not establish a transformation in the
unexamined library/runtime path. No new transport implementation CFG was
exported. Likewise, the `0x10000004` occurrence in Linux NetFifo evidence
belongs to a different selected service path; similar API/procedure names do
not make those service identities interchangeable.

## RTOS registration comparison

The source is marked RTOS
`yi-localbusy-v2-2749r-marked.a9s`, SHA-256
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`,
raw ARM LE32 map `0xa0100000..0xa0824f67`, offset `VA-0xa0100000`;
imageBase 0 is metadata only. No RTOS registration or handler was re-exported
for this test; the assigned primary `mem01-preview-registration-20261220/
registration-full.txt` is used.

That existing complete registration body `a0247e54..a024802f` contains:

| RTOS VA | raw bytes | finding |
|---|---|---|
| `a0247ec4` | `01 b0 a0 e3` | `mov r11,#1` |
| `a0247ff4` | `0b 10 a0 e1` | `mov r1,r11`, hence registration version 1 |
| `a0247fec` | `70 22 08 e3` | `movw r2,#0x8270` |
| `a0247ffc` | `5a 20 4a e3` | `movt r2,#0xa05a`, yielding service-name pointer `a05a8270` |
| `a0248004` | `c1 02 a0 e3` | `mov r0,#0x1000000c` |
| `a0248018` | `a5 0a 06 eb` | call `a03caab4` with assembled registration arguments |

Raw file offsets are respectively `0x147ec4`, `0x147ff4`, `0x147fec`,
`0x147ffc`, `0x148004`, `0x148018`. Existing registration evidence resolves
`a05a8270` to `APPLIB_RPC_SVC_SHAREPREVIEW`, and its table maps procedure 1 to
handler `a0247a20` (procedures 2 and 3 to `a024840c` and `a02478f4`).
At the registration call the program/version are therefore statically
`0x1000000c/1`, matching Linux client creation's `r1/r2` values at the
import boundary (Linux argument order in registers is mode, program, version;
RTOS registration order is program, version, name, and remaining registration
arguments). This establishes constant agreement at the two caller boundaries,
not actual registration success, IPC transport compatibility, delivery, or
runtime interoperability. Different builds or ABI versions may differ.

The existing full proc-1 handler export reports conditional response bytes
W0..W5 and a 24-byte response. It is not reanalyzed here and is not evidence
that a `0x10000004` call reaches that handler. The response's candidate
SharePreview data fields do not establish identity with the MEM-01
NetFifo/VideoEnc buffer or prove retention, release, or ownership.

## Reproducibility and boundaries

New durable artifacts:
`F:\TEMP\opencode\yi-preserved-20261219\mem01-preview-id-contract-20261220\`
(`client-create-wrapper.txt`, `ExportReceiverEdges.java`, `headless.log`,
`invocation.log`, `manifest.txt`). Temp script/project work is under
`Z:\opencode\mem01-preview-id-contract-20261220`; the existing isolated Linux
Ghidra project was processed read-only. Exact invocation and recorded artifact
hashes are in the manifest. Exit code was 0; log confirms read-only processing
and contains no SCRIPT ERROR/REPORT ERROR. No explicit discard message appeared,
so discard is not claimed. Source before/after hashes match preserved values.

Scope ended at the imported library entry. No second CFG, library traversal,
handler re-export, generic IPC/RPMsg reanalysis, target execution, emulator,
device, SD, USB, or target network was used. This is a safe static
service-interoperability dataflow check only.

**Interpretation:** correction of the earlier static mismatch, not proof of
runtime interoperability. No downstream ID transform was needed or found in
the Linux wrapper. The ID's further treatment at the imported library/transport
boundary remains outside this measurement. MEM-01 remains PARTIAL; plan counts
remain author 14/20 and confirmed 9/20.
