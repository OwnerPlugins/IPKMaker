#!/bin/sh
# @title: Restart the GUI at the end (immediately, without asking)
echo "{PLUGIN_NAME} {VERSION} installed: restarting the GUI..."
sync
( sleep 2; killall -9 enigma2 > /dev/null 2>&1 ) &
exit 0
