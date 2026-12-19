# MEM-01 SharePreview → RTOS applicability check, 2026-12-20

**Correction (2026-12-20):** the prior attribution of program ID
`0x10000004` to Linux SharePreview was incorrect. The bounded follow-up
[endpoint-ID dataflow](mem01-preview-id-contract-20261220.md) traces the
existing client-create wrapper and finds program `0x1000000c`, version 1,
matching the marked RTOS SharePreview registration's constants. In the
original `ambaipc_clnt_call`, `1` is the procedure number, not program ID.
This corrects the static endpoint mismatch but does not establish runtime
delivery or library/transport compatibility. The earlier response-buffer
analysis below remains conditional local dataflow and does not close MEM-01.

## Exact Linux request and the distinction from a signal

Source is the preserved `example_sharepreview`, SHA-256
`fe543c5076f466e10abf935936616bec80be042ae320ce1dceb197a1e04d20b8`,
ELF32 ARM little endian, Ghidra imageBase `0x10000`; selected ELF offsets are
VA minus `0x10000` for the first PT_LOAD only. No runtime load bias was
observed. The original main-loop export was not repeated; one bounded
client-create wrapper export was made for the follow-up.

In the existing primary `mem01-linux-example-lifetime-20261220/preview-main.txt`
(SHA-256 `c3a10293fe5093c42484397335092d310d4e50951cce6189a3d05cbc32f5f208`),
the caller at VA `0x10c40..0x10c64` sets **procedure 1**, null/zero input, response
buffer `B+0x24`, response length `0x18`, timeout `-1`, and continues only for
transport result zero. Existing literal evidence resolves `B=0x218a8`, hence
response begins at `0x218cc`. These are six output words W0..W5, not named
typed fields. The call site is in `FUN_00010a14`; existing helper export
`mapping-helper.txt` covers `FUN_000110d4` and is not expanded here.

The client used for that call is created by `FUN_000110c4` with program
`0x1000000c`, version 1; see the endpoint-ID dataflow evidence. The same Linux
caller separately invokes procedure 2 with the four-byte
argument `1` before the loop and `0` after it, via `FUN_000111a4`. The helper
returns the IPC result or `-1`; caller does not check it. Neither this
session-level call nor a response/message is evidence of a shared reset,
per-frame release, card/resource release, or hardware acknowledgement.

The already-preserved field result reports conditional physical field
addresses W1+4 for reader `k` and W4+4 for publisher `k`, assuming successful
`/dev/mem` mappings and ordinary linear physical-offset interpretation.
W1/W4 are runtime-unknown. In the caller, `k` is read from S+4 and copied to
R+4 before payload access/write; P is `D1+*(u32*)(S+0x28+4*k)` and N is
`*(u32*)(S+0x10+0x0c*(k-1))` when `k != 0`. This is conditional local dataflow,
not proof that the service treats these words as a lock/ack or that a producer
retains P through `fwrite`.

## RTOS applicability attempt and bounded evidence

Ghidra MCP `get_program_info` confirmed the open program is
`yi-localbusy-v2-2749r-marked.a9s`, Raw Binary, ARM:LE:32:v7, metadata
imageBase 0, mapped `0xa0100000..0xa0824f67`, SHA-256
`38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9`.
This is the marked RTOS instance, not the stock image; no source change,
headless export, or CodeBrowser edit was made in this package.

The exact server registration is now identified by the bounded
endpoint-ID dataflow evidence as SharePreview `program 0x1000000c/version 1`,
procedure 1. The previously preserved
IPC-01 primary, `netfifo-cross-system-contract-20261219.md`, establishes a
different selected contract: Linux frontend NetFifo proc 1 reaches RTOS
`0x10000004/v1/proc 2` for Create. That remains a distinct service. The
SharePreview Linux caller and RTOS registration constants match at the static
client-create/registration boundaries; downstream library and runtime
compatibility are unproven.

The existing cross-system MEM-01 evidence documents a candidate
VideoEnc/FIFO/NetFifo payload and its mapping/lifetime gaps. The SharePreview
caller instead opens `/dev/mem` using response-derived page mappings and its
own indexed metadata layout. There is no established ID/address/descriptor
edge from its W1/W4 or P/N to the NetFifo ring/type-0 mapping or RTOS payload.
That is a real applicability limitation: preview may be a separate stream
domain. It is not a counterexample proving no sharing, and no retention defect
or missing release is inferred.

## Sources, checks, and stop boundary

Checked the prior evidence and assigned primary files:

* `mem01-linux-example-lifetime-20261220/preview-main.txt`,
  `preview-enable.txt`, `manifest.txt`, and both source hash records.
* `mem01-sharepreview-fields-20261220/findings.md`, `mapping-helper.txt`,
  `literals.txt`, `manifest.txt`, and before/after source hashes.
* `docs/wiki/evidence/shared-payload-ownership-20261219.md` and
  `docs/wiki/evidence/netfifo-cross-system-contract-20261219.md`.
* Read-only MCP program metadata and the bounded point query
  `get_xrefs_to(a010c01c)`, which returned one local read at `a010be14` in
  `FUN_a010bdd4`; this unrelated UI/data xref is not a service-registration
  search. No negative xref claim is made.

The prior attempt used read-only MCP point access to the marked RTOS program;
the follow-up used the explicit Ghidra 12.2 headless executable on the
isolated Linux project. No RTOS artifact was changed. The Linux project was
processed read-only; the export/log and discard limitation are recorded in
the endpoint-ID evidence. Hashes of the Linux sources are the matching
preserved before/after values recorded in the existing manifests; RTOS source
was queried read-only through MCP and not copied or rehashed in this bounded
package. Hardware STOP was respected: no device, SD, USB, target network,
firmware execution, QEMU, or Unicorn.

**Remaining boundary:** no evidence traces the registered SharePreview service
response fields W1/W4 to the MEM-01 NetFifo/VideoEnc buffer or proves
retention/ownership. Do not equate the endpoint match with that payload, and
do not continue into generic IPC or infer absence.
MEM-01 remains PARTIAL; plan counts remain author 14/20 and confirmed 9/20.
