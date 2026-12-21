#!/bin/sh
# @title: Clean install keeping user files (*.json *.conf *.txt *.xml) - use with postinst "Restore kept user files"
KEEP="/tmp/{PLUGIN_NAME}_keep"
if [ -d "{PLUGIN_DIR}" ]; then
    rm -rf "$KEEP" > /dev/null 2>&1
    mkdir -p "$KEEP"
    for f in "{PLUGIN_DIR}"/*.json "{PLUGIN_DIR}"/*.conf "{PLUGIN_DIR}"/*.txt "{PLUGIN_DIR}"/*.xml; do
        [ -f "$f" ] && cp -p "$f" "$KEEP"/ && echo "Kept: $(basename "$f")"
    done
    rm -rf "{PLUGIN_DIR}" > /dev/null 2>&1
    echo "Previous version of {PLUGIN_NAME} removed, user files kept in $KEEP"
fi
exit 0
