"""Propagate restart failures and bound the stock reconfiguration wait."""


def install_reconfigure(section):
    # A04705D8's reconfiguration path previously ignored A046EAA4's status.
    # No mutex is held here; preserve its error through the existing epilogue.
    section.redirect(35, 0xa0470a40, """
        cmp r0,#0
        bne 0xa047091c
        mov r5,#500
        movw r0,#0x3b60
        b 0xa0470a44
    """)
    # R5 has no remaining live value in this continuation and is restored
    # by the stock epilogue. Every acquired mutex is released before sleep.
    section.redirect(36, 0xa0470a4c, """
        mov r1,#10
        b 0xa0470a50
    """)
    section.redirect(37, 0xa0470a58, """
        cmp r0,#0
        bne 0xa047091c
        ldrb r4,[r9,#0x149]
        b 0xa0470a5c
    """)
    section.redirect(38, 0xa0470a70, """
        cmp r4,#0
        bne 0xa0470a74
        subs r5,r5,#1
        bne 0xa0470a4c
        mvn r0,#0
        b 0xa047091c
    """)
    section.redirect(39, 0xa0470a64, """
        cmp r0,#0
        bne 0xa047091c
        mov r0,#1
        b 0xa0470a68
    """)
