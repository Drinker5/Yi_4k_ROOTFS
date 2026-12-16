sleep 5000
rmdir c:\yimsc\once
if $?; then t ants usb_mode msc; else false; fi
if $?; then cp c:\yimsc\mark.txt c:\yimsc\result.log; fi
