sleep 15000
rmdir c:\yirec\once
if $?; then cp c:\yirec\mark.txt c:\yirec\before.log; else false; fi
if $?; then t app msg 0xE2001005 1280 720; else false; fi
if $?; then cp c:\yirec\mark.txt c:\yirec\posted.log; else false; fi
if $?; then sleep 10000; else false; fi
if $?; then cp c:\yirec\mark.txt c:\yirec\after.log; else false; fi
if $?; then dmesg rtos -512 > c:\yirec\trace.log; fi
