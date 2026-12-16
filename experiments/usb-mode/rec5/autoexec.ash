sleep 15000
rmdir c:\yirec5\once
if $?; then readl 0xA13A211C 1 > c:\yirec5\manager0.log; else false; fi
if $?; then readl 0xA13A215C 1 > c:\yirec5\object0.log; else false; fi
if $?; then readl 0xA19C9EDC 1 > c:\yirec5\inner0.log; else false; fi
if $?; then readl 0xA19C6F50 1 > c:\yirec5\count0.log; else false; fi
if $?; then readl 0xA19C6F54 1 > c:\yirec5\owner0.log; else false; fi
if $?; then readl 0xA13C8224 1 > c:\yirec5\handle0.log; else false; fi
if $?; then readl 0xA13C82D8 1 > c:\yirec5\key0.log; else false; fi
if $?; then readb 0xA19C9EC9 1 > c:\yirec5\state0.log; else false; fi
if $?; then readl 0xA069B3C8 1 > c:\yirec5\flags0.log; else false; fi
if $?; then readl 0xA19C9DD8 1 > c:\yirec5\worker0.log; else false; fi
if $?; then readl 0xA19C9E90 1 > c:\yirec5\depth0.log; else false; fi
if $?; then t app msg 0xE2001005 1280 720; else false; fi
if $?; then rmdir c:\yirec5\posted; else false; fi
sleep 1000
rmdir c:\yirec5\early
if $?; then readl 0xA13A211C 1 > c:\yirec5\manager1.log; else false; fi
if $?; then readl 0xA13A215C 1 > c:\yirec5\object1.log; else false; fi
if $?; then readl 0xA19C9EDC 1 > c:\yirec5\inner1.log; else false; fi
if $?; then readl 0xA19C6F50 1 > c:\yirec5\count1.log; else false; fi
if $?; then readl 0xA19C6F54 1 > c:\yirec5\owner1.log; else false; fi
if $?; then readl 0xA13C8224 1 > c:\yirec5\handle1.log; else false; fi
if $?; then readl 0xA13C82D8 1 > c:\yirec5\key1.log; else false; fi
if $?; then readb 0xA19C9EC9 1 > c:\yirec5\state1.log; else false; fi
if $?; then readl 0xA069B3C8 1 > c:\yirec5\flags1.log; else false; fi
if $?; then readl 0xA19C9DD8 1 > c:\yirec5\worker1.log; else false; fi
if $?; then readl 0xA19C9E90 1 > c:\yirec5\depth1.log; else false; fi
sleep 9000
rmdir c:\yirec5\late
if $?; then readl 0xA13A211C 1 > c:\yirec5\manager2.log; else false; fi
if $?; then readl 0xA13A215C 1 > c:\yirec5\object2.log; else false; fi
if $?; then readl 0xA19C9EDC 1 > c:\yirec5\inner2.log; else false; fi
if $?; then readl 0xA19C6F50 1 > c:\yirec5\count2.log; else false; fi
if $?; then readl 0xA19C6F54 1 > c:\yirec5\owner2.log; else false; fi
if $?; then readl 0xA13C8224 1 > c:\yirec5\handle2.log; else false; fi
if $?; then readl 0xA13C82D8 1 > c:\yirec5\key2.log; else false; fi
if $?; then readb 0xA19C9EC9 1 > c:\yirec5\state2.log; else false; fi
if $?; then readl 0xA069B3C8 1 > c:\yirec5\flags2.log; else false; fi
if $?; then readl 0xA19C9DD8 1 > c:\yirec5\worker2.log; else false; fi
if $?; then readl 0xA19C9E90 1 > c:\yirec5\depth2.log; else false; fi
