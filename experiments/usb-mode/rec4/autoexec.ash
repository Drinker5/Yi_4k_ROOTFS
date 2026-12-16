sleep 15000
rmdir c:\yirec4\once
if $?; then readl 0xA13C82D8 1 > c:\yirec4\key0.log; else false; fi
if $?; then readb 0xA19C9EC9 1 > c:\yirec4\state0.log; else false; fi
if $?; then readl 0xA19C9DD8 1 > c:\yirec4\worker0.log; else false; fi
if $?; then readl 0xA19C9E18 1 > c:\yirec4\object0.log; else false; fi
if $?; then readl 0xA19C9E90 1 > c:\yirec4\depth0.log; else false; fi
if $?; then readl 0xA19C6F54 1 > c:\yirec4\owner0.log; else false; fi
if $?; then t app msg 0xE2001005 1280 720; else false; fi
if $?; then rmdir c:\yirec4\posted; else false; fi
sleep 1000
rmdir c:\yirec4\early
if $?; then readl 0xA13C82D8 1 > c:\yirec4\key1.log; else false; fi
if $?; then readb 0xA19C9EC9 1 > c:\yirec4\state1.log; else false; fi
if $?; then readl 0xA19C9DD8 1 > c:\yirec4\worker1.log; else false; fi
if $?; then readl 0xA19C9E18 1 > c:\yirec4\object1.log; else false; fi
if $?; then readl 0xA19C9E90 1 > c:\yirec4\depth1.log; else false; fi
if $?; then readl 0xA19C6F54 1 > c:\yirec4\owner1.log; else false; fi
sleep 9000
rmdir c:\yirec4\late
if $?; then readl 0xA13C82D8 1 > c:\yirec4\key2.log; else false; fi
if $?; then readb 0xA19C9EC9 1 > c:\yirec4\state2.log; else false; fi
if $?; then readl 0xA19C9DD8 1 > c:\yirec4\worker2.log; else false; fi
if $?; then readl 0xA19C9E18 1 > c:\yirec4\object2.log; else false; fi
if $?; then readl 0xA19C9E90 1 > c:\yirec4\depth2.log; else false; fi
if $?; then readl 0xA19C6F54 1 > c:\yirec4\owner2.log; else false; fi
