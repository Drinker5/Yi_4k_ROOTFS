sleep 5000
rmdir c:\yiframe\once
if $?; then dmesg rtos -512 > c:\yiframe\before.log; else false; fi
if $?; then sleep 85000; else false; fi
if $?; then dmesg rtos -512 > c:\yiframe\trace.log; fi
