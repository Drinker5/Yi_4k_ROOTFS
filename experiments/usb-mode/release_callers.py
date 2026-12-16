"""Stop native continuations when encoder teardown refuses or fails.

Epilogues preserve R0, the existing stack frame and saved registers. They
do not manufacture successful reconfiguration or discard retained resources.
"""

# site after BL A021E658, epilogue preserving R0, original instruction.
CALLERS = (
    (0xa0174a64, 0xa0174afc, 'mov r0,#2'),
    (0xa0174bfc, 0xa0174afc, 'ldr r5,[r4,#4]'),
    (0xa0174f08, 0xa0174afc, 'mov r3,#1'),
    (0xa0174f70, 0xa0174afc, 'b 0xa0174c4c'),
    (0xa0175048, 0xa0174afc, 'mov r0,#2'),
    (0xa01a2404, 0xa01a19fc, 'mov r0,r5'),
    (0xa01a3738, 0xa01a19fc, 'bl 0xa02134fc'),
    (0xa01a37d0, 0xa01a19fc, 'bl 0xa021d998'),
    (0xa01b0f04, 0xa01b0d78, 'mov r0,#2'),
)


def install_callers(section):
    for index, (site, epilogue, original) in enumerate(CALLERS, 40):
        section.redirect(index, site, f"""
            cmp r0,#0
            bne 0x{epilogue:x}
            {original}
            b 0x{site+4:x}
        """ if not original.startswith('b ') else f"""
            cmp r0,#0
            bne 0x{epilogue:x}
            {original}
        """)
