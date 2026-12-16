sleep 15000
rmdir c:\yirec2\once
if $?; then t app msg 0xE2001005 1280 720; else false; fi
if $?; then rmdir c:\yirec2\posted; else false; fi
sleep 10000
rmdir c:\yirec2\after
if $?; then dmesg rtos -512 > c:\yirec2\trace.log; fi
