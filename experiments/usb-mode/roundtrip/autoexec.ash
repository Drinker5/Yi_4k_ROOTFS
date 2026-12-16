sleep 5000
rmdir c:\yiusb\restore
if $?; then t ants usb_mode msc; else false; fi
if $?; then cp c:\yiusb\msc.txt c:\yiusb\msc.log; fi
rmdir c:\yiusb\restore\uvc
if $?; then t ants usb_mode uvc; else false; fi
if $?; then cp c:\yiusb\uvc.txt c:\yiusb\uvc.log; fi
