sleep 15000
rmdir c:\yirec3\once
if $?; then readl 0xA13C82D8 1 > c:\yirec3\key0.log; else false; fi
if $?; then readb 0xA19C9EC9 1 > c:\yirec3\state0.log; else false; fi
if $?; then readl 0xA069B3C8 1 > c:\yirec3\rec0.log; else false; fi
if $?; then t app msg 0xE2001005 1280 720; else false; fi
if $?; then rmdir c:\yirec3\posted; else false; fi
sleep 1000
rmdir c:\yirec3\early
if $?; then readl 0xA13C82D8 1 > c:\yirec3\key1.log; else false; fi
if $?; then readb 0xA19C9EC9 1 > c:\yirec3\state1.log; else false; fi
if $?; then readl 0xA069B3C8 1 > c:\yirec3\rec1.log; else false; fi
sleep 9000
rmdir c:\yirec3\late
if $?; then readl 0xA13C82D8 1 > c:\yirec3\key2.log; else false; fi
if $?; then readb 0xA19C9EC9 1 > c:\yirec3\state2.log; else false; fi
if $?; then readl 0xA069B3C8 1 > c:\yirec3\rec2.log; else false; fi
