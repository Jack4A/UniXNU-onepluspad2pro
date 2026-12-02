#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause-Patent
# Bounded local evidence survives unplugging the debug cable to test a USB mouse.
umask 077
log=/private/var/tmp/erhai-fork-usb-display.log
exec > "$log" 2>&1
echo 'erhai fork RAM bring-up: USB role, enumeration, HID and display observation'
date -u
n=0
while ! /usr/bin/pgrep -x WindowServer >/dev/null 2>&1 && [ "$n" -lt 90 ]; do
    sleep 2
    n=$((n + 1))
done
n=0
while [ "$n" -lt 180 ]; do
    echo "--- observation $n ---"
    date -u
    /usr/sbin/ioreg -r -c PianoUsbHost -l -w0 -d1
    /usr/sbin/ioreg -r -c PianoXhciHost -l -w0 -d1
    /usr/sbin/ioreg -r -c IOUSBHostDevice -l -w0 -d1
    if [ $((n % 5)) -eq 0 ]; then
        /usr/sbin/ioreg -r -c IOHIDDevice -l -w0 -d1
        /usr/sbin/ioreg -r -c NativeGopDisplay -l -w0 -d1
        /sbin/dmesg | /usr/bin/tail -n 120
    fi
    # RAM Data is deliberately small. Stop before this diagnostic can fill it.
    bytes=$(/usr/bin/stat -f %z "$log" 2>/dev/null)
    [ "${bytes:-0}" -lt 8388608 ] || break
    sleep 2
    n=$((n + 1))
done
echo 'observation complete'
