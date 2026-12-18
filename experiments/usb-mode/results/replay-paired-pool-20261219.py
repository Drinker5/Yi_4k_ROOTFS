"""Reproduce paired FIFO registration control/failure with identical boot pool."""
import hashlib
import sys
from pathlib import Path
from paired_harness import replay

EXPECTED = "523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7"
raw = Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(raw).hexdigest() == EXPECTED

# The shared boot fixture initializes pool, selector state and all manager
# inputs once per replay. The only intervention is allocator return at the
# real A029A7D8 API boundary (caller return address A0450C4C).
# A nonzero -1 is the caller-tested failure status: CMP r0,#0; BNE failure.
print("PAIR CONTROL: shared boot fixture; allocator executes normally")
replay(raw, 0x20, "boot", fail_alloc=False)
print("PAIR FAILURE: same boot fixture; allocator returns -1 at A029A7D8")
# The copied harness's alloc_error branch applies this API return. This mode is
# adapted below in the temporary replay harness so no other fixture differs.
replay(raw, 0x20, "boot", fail_alloc=True)
