sleep 5000
rmdir c:\yiuvc\once
if $?; then t ants usb_mode uvc; else false; fi
if $?; then cp c:\yiuvc\mark.txt c:\yiuvc\result.log; fi
