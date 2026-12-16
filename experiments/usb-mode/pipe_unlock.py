"""In-memory candidate for the Z16V13L RTOS. No image packing or device I/O."""
import hashlib

BASE_SHA256 = 'c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141'


def fix_pipe_unlock(raw):
    if hashlib.sha256(raw).hexdigest() != BASE_SHA256:
        raise ValueError('unexpected RTOS base')
    out = bytearray(raw)
    # ARM BEQ/BNE at A045C220/A045C230. Keep the condition and target
    # A045C318 (unlock, return -1) instead of A045C30C (return -1).
    for offset, old in ((0x35C220, 0x0A000039), (0x35C230, 0x1A000035)):
        if int.from_bytes(raw[offset:offset+4], 'little') != old:
            raise ValueError('unexpected branch')
        out[offset:offset+4] = (old + 3).to_bytes(4, 'little')
    return bytes(out)


def fix_rec_start(raw):
    """Guard the REC-49 flag on explicit errors from the stock start wrapper."""
    out = bytearray(fix_pipe_unlock(raw))
    # MOVS r0,r4 sets Z on success. POP and MOVW/MOVT preserve flags.
    # The direct ARM caller uses EQ only for the flag read/modify/write.
    for offset, old, new in (
        (0x11E210, 0xE1A00004, 0xE1B00004),
        (0x2910C, 0xE5932018, 0x05932018),
        (0x29110, 0xE3822601, 0x03822601),
        (0x29114, 0xE5832018, 0x05832018),
    ):
        if int.from_bytes(raw[offset:offset+4], 'little') != old:
            raise ValueError('unexpected REC instruction')
        out[offset:offset+4] = new.to_bytes(4, 'little')
    return bytes(out)


def propagate_start_error(raw):
    """Experimental mode-0 path only. Other method contracts need review."""
    out = bytearray(fix_rec_start(raw))
    # Reuse the now unreachable error epilogue. On -1 fall through to
    # unlock and return the error. Otherwise resume the original loop.
    for offset, old, new in (
        (0x35C2FC, 0xE5953040, 0xEA000002),  # b A045C30C
        (0x35C30C, 0xE3E00000, 0xE3700001),  # cmn r0,#1
        (0x35C310, 0xE28DD00C, 0x15953040),  # ldrne r3,[r5,#64]
        (0x35C314, 0xE8BD80F0, 0x1AFFFFF9),  # bne A045C300
    ):
        if int.from_bytes(raw[offset:offset+4], 'little') != old:
            raise ValueError('unexpected method return path')
        out[offset:offset+4] = new.to_bytes(4, 'little')
    return bytes(out)


def bound_start_wait(raw):
    """Experimental nonblocking send and bounded polling, not cancellation."""
    out = bytearray(propagate_start_error(raw))
    # Exact base checked above. Keep the queue literal, timeout log and
    # original stack frame. R4 counts down even when the channel is busy.
    def branch(pc, target, opcode):
        return (opcode << 24) | (((target - pc - 8) // 4) & 0xffffff)

    words = {
        0x46eac4: 0xe3a02000,  # queue wait = 0
        0x46eadc: 0xe3500000,  # cmp r0,0
        0x46eae0: branch(0x46eae0,0x46eb58,0x1a),  # bne fail
        0x46eae4: 0xe1150005,  # tst r5,r5
        0x46eae8: branch(0x46eae8,0x46eb5c,0x5a),  # bpl return success
        0x46eaec: 0xe3a04f7d,  # mov r4,500
        0x46eaf8: 0xe3a01000,  # mutex wait = 0
        0x46eafc: 0xe1a00005,  # mov r0,r5
        0x46eb00: branch(0x46eb00,0x3bc46c,0xeb),
        0x46eb04: 0xe3500000,  # cmp r0,0
        0x46eb08: 0x13a06000,  # movne r6,0
        0x46eb0c: 0x05d76009,  # ldrbeq r6,[r7,9]
        0x46eb10: 0x01a00005,  # moveq r0,r5
        0x46eb14: branch(0x46eb14,0x3bc498,0x0b),  # bleq unlock
        0x46eb18: 0xe3a0000a,  # sleep 10
        0x46eb1c: branch(0x46eb1c,0x3bc320,0xeb),
        0x46eb20: 0xe3560002,  # cmp r6,2
        0x46eb24: branch(0x46eb24,0x46eb64,0x0a),
        0x46eb28: 0xe2544001,  # subs r4,r4,1
        0x46eb2c: branch(0x46eb2c,0x46eaf8,0x1a),
        0x46eb68: branch(0x46eb68,0x46eb5c,0xea),
    }
    for pc, word in words.items():
        offset = pc - 0x100000
        out[offset:offset+4] = word.to_bytes(4, 'little')
    return bytes(out)


def bound_channel_stop(raw):
    """Offline channel-level stop experiment. Not a complete pipe rollback."""
    out = bytearray(bound_start_wait(raw))

    def branch(pc, target, opcode=0xea):
        return (opcode << 24) | (((target-pc-8)//4) & 0xffffff)

    # Keep the existing 1000-unit send timeout and return its error
    # immediately after logging. Only the synchronous path polls.
    words = {
        0x36e590: branch(0x36e590,0x36e4d8),
        0x36e4f0: 0xe3a07f7d,  # mov r7,500
        0x36e4f4: 0xe3a01000,  # no wait
        0x36e4f8: 0xe1a00004,  # mov r0,r4
        0x36e4fc: branch(0x36e4fc,0x2bc46c,0xeb),
        0x36e500: 0xe3500000,
        0x36e504: 0x13a05001,  # busy: treat as not stopped
        0x36e508: 0x05d65009,  # ldrbeq r5,[r6,#9]
        0x36e50c: 0x01a00004,
        0x36e510: branch(0x36e510,0x2bc498,0x0b),
        0x36e514: 0xe3a00001,
        0x36e518: branch(0x36e518,0x2bc320,0xeb),
        0x36e51c: 0xe3550000,
        0x36e520: branch(0x36e520,0x36e534,0x0a),
        0x36e524: 0xe2577001,
        0x36e528: branch(0x36e528,0x36e4f4,0x1a),
        0x36e52c: 0xe3e07000,  # timeout
        0x36e530: branch(0x36e530,0x36e4d8),
        0x36e534: 0xe1a00008,  # original auxiliary check
        0x36e538: branch(0x36e538,0x35fef4,0xeb),
        0x36e53c: 0xe1a07000,
        0x36e540: branch(0x36e540,0x36e4d8),
        # LiveviewCtrl failure: log as before, release the lock without
        # publishing an idle state. Only tested for stop flags 0xc0000000.
        0x36f400: branch(0x36f400,0x36e544,0x0a),
        0x36e544: 0xe1a00004,
        0x36e548: branch(0x36e548,0x36f068),
    }
    for offset, word in words.items():
        out[offset:offset+4] = word.to_bytes(4, 'little')
    return bytes(out)
