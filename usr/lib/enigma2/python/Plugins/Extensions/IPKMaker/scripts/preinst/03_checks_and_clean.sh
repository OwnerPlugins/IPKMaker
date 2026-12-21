#!/bin/sh
# @title: Checks (opkg, Python 3, Enigma2) + clean install, with header
echo "############################################################"
echo "#  {PLUGIN_NAME} {VERSION} - installation"
echo "#  {MAINTAINER}"
echo "############################################################"
command -v opkg > /dev/null 2>&1 || command -v dpkg > /dev/null 2>&1 || {
    echo "ERROR: no package manager found (opkg / dpkg)."
    exit 1
}
if [ -e /usr/bin/python3 ]; then
    echo "Python 3 found."
else
    echo "WARNING: /usr/bin/python3 not found."
fi
[ -e /usr/bin/enigma2 ] && echo "Enigma2 found."
if [ -d "{PLUGIN_DIR}" ]; then
    rm -rf "{PLUGIN_DIR}" > /dev/null 2>&1
    echo "Previous version removed."
else
    echo "No previous installation found."
fi
# never run "opkg install" or "opkg update" here: opkg holds its lock while this script runs
echo "Pre-installation checks completed, proceeding..."
exit 0
