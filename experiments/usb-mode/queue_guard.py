"""Interlock command 0/1 and their senders with teardown. ARMv7 shared RAM."""
LOAD = "movw ip,#0x4ff4\nmovt ip,#0xa03d\n"
DROP = LOAD + """
    dmb ish
again:
    ldrex r2,[ip]
    sub r2,r2,#1
    strex r3,r2,[ip]
    cmp r3,#0
    bne again
"""


def install_queue(section):
    # Rejected send owes no worker completion. A successful send can
    # immediately wake a higher priority worker before the sender resumes.
    # Start completion, plus a helper for rejected sends and senders.
    section.redirect(34, 0xa046f07c,
                     "bl drop_ref\nb 0xa046ec44\ndrop_ref:\n" + DROP + "bx lr")
    section.drop_ref = section.blocks[34][0] + 8
    section.redirect(33, 0xa046eae0,
                     f"bl 0x{section.drop_ref:x}\nb 0xa046eb58", "bne")
    # Failed channel-zero stop reaches the original unlock rather than the
    # success publisher. Release its queue reference after the last access.
    section.redirect(49, 0xa046f068, f"""
        bl 0xa03bc498
        bl 0x{section.drop_ref:x}
        b 0xa046ec44
    """)
    # Pin the complete stop invocation, including the synchronous polling
    # and auxiliary check after enqueue. Its original epilogue returns here.
    section.redirect(50, 0xa046e48c, LOAD + f"""
        ldrex r2,[ip]
        cmp r2,#0x40000000
        bhs busy
        add r2,r2,#1
        strex r3,r2,[ip]
        cmp r3,#0
        bne busy
        dmb ish
        push {{r4,lr}}
        ldr r2,[r0]
        cmp r2,#0
        beq invalid
        ldrb r2,[r2,#8]
        cmp r2,#0
        beq invalid
        bl original
    done:
        bl 0x{section.drop_ref:x}
        pop {{r4,pc}}
    invalid:
        mvn r0,#0
        b done
    busy:
        clrex
        mvn r0,#0
        bx lr
    original:
        push {{r4,r5,r6,r7,r8,lr}}
        b 0xa046e490
    """)
    # This point is reached only for a new stop; ticket retries branch
    # directly to the existing bounded poll. Reserve before send can wake
    # the worker. A rejected send owes no completion.
    section.redirect(51, 0xa046e4c4, LOAD + f"""
        push {{r4,lr}}
    reserve:
        ldrex r3,[ip]
        add r3,r3,#1
        strex r4,r3,[ip]
        cmp r4,#0
        bne reserve
        dmb ish
        mov r2,#0
        bl 0xa03bc598
        cmp r0,#0
        beq accepted
        bl 0x{section.drop_ref:x}
    accepted:
        pop {{r4,lr}}
        b 0xa046e4c8
    """)


def wrap(at, body, drop_ref=None):
    if at == 0xa046e508 and drop_ref is not None:
        # A zero readiness byte can predate an untagged stop. With this
        # sender pinned, count==1 proves no queued command/other sender can
        # still change it. Tagged stops additionally require their ticket.
        return body.replace('done:', """done:
            ldr r0,[ip,#52]
            dmb ish
            cmp r0,#1
            movne r5,#1
        """).replace('bl 0xa03bc498', """bl 0xa03bc498
            cmp r0,#0
            movne r7,r0
            bne 0xa046e4d8
        """)
    if at in (0xa046f034,0xa046f064) and drop_ref is not None:
        # Account every command-one exit: rejected ticket, failed unlock,
        # untagged success, and acknowledged tagged success.
        return body.replace('0xa046ec44','stop_done') + f"""
        stop_done:
            bl 0x{drop_ref:x}
            b 0xa046ec44
        """
    if at == 0xa046eaa4:
        # Keep the original stop-ticket check before reserving two references.
        head,tail = body.split("allow:")
        drop = f"bl 0x{drop_ref:x}\n" if drop_ref is not None else DROP
        return head + "allow:\n" + LOAD + """
        ldrex r2,[ip]
        cmp r2,#0x40000000
        bhs busy
        add r2,r2,#2
        strex r3,r2,[ip]
        cmp r3,#0
        bne busy
        dmb ish
        ldr r2,[r0]
        cmp r2,#0
        beq invalid
        ldrb r3,[r2,#8]
        cmp r3,#0
        beq invalid
        push {r4,lr}
        bl send
    done:
        """ + drop + """
        pop {r4,pc}
    invalid:
        push {r4,lr}
        mvn r0,#0
        b cancel
    busy:
        clrex
        mvn r0,#0
        bx lr
    cancel:
        """ + (drop if drop_ref is not None else DROP.replace("again","cancel_retry")) + """
        b done
    send:
        """ + tail
    if at not in (0xa021e658,0xa04704fc):
        return body
    # Only the two direct calls inside the reserved teardown inherit it.
    nested = """
        movw r2,#0xe6b4
        movt r2,#0xa021
        cmp lr,r2
        add r2,r2,#0x24
        cmpne lr,r2
        beq protected
    """ if at == 0xa04704fc else ""
    if nested:
        body = """
            ldr r2,[r0]
            cmp r2,#0
            mvneq r0,#0
            bxeq lr
            ldrb r2,[r2,#9]
            cmp r2,#0
            mvnne r0,#0
            bxne lr
        """ + body
    return nested + LOAD + """
        ldrex r2,[ip]
        cmp r2,#0
        bne busy
        mvn r2,#0
        strex r3,r2,[ip]
        cmp r3,#0
        bne busy
        dmb ish
        push {r4,lr}
        bl protected
        """ + LOAD + """
        mov r2,#0
        dmb ish
        str r2,[ip]
        pop {r4,pc}
    busy:
        clrex
        mvn r0,#0
        bx lr
    protected:
        """ + body
