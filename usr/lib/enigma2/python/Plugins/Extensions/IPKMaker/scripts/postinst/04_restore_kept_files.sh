#!/bin/sh
# @title: Restore kept user files (pair of preinst "Clean install keeping user files")
KEEP="/tmp/{PLUGIN_NAME}_keep"
if [ -d "$KEEP" ]; then
    cp -p "$KEEP"/* "{PLUGIN_DIR}"/ > /dev/null 2>&1 && echo "User files restored."
    rm -rf "$KEEP" > /dev/null 2>&1
fi
echo "{PLUGIN_NAME} {VERSION} installed. Please restart Enigma2."
exit 0
