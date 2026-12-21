#!/bin/sh
# @title: Remove folder + /tmp cache + userbouquet.{PLUGIN_LOWER}_* and reload the channel list
case "$1" in
    remove|purge|"") ;;
    *) exit 0 ;;
esac
rm -rf "{PLUGIN_DIR}" > /dev/null 2>&1
rm -rf /tmp/{PLUGIN_LOWER}* > /dev/null 2>&1
find /etc/enigma2 -maxdepth 1 -name "userbouquet.{PLUGIN_LOWER}_*.tv" -exec rm -f {} \; > /dev/null 2>&1
find /etc/enigma2 -maxdepth 1 -name "userbouquet.{PLUGIN_LOWER}_*.radio" -exec rm -f {} \; > /dev/null 2>&1
if [ -e /usr/bin/enigma2 ]; then
    wget -q -O - "http://127.0.0.1/web/servicelistreload?mode=0" > /dev/null 2>&1
fi
echo "{PLUGIN_NAME}, its cache and bouquets removed. Please restart Enigma2."
exit 0
