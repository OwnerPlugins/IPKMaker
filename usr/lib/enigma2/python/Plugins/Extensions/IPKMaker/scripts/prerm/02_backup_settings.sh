#!/bin/sh
# @title: Back up user files (*.json *.conf) to /etc/enigma2/{PLUGIN_NAME}_backup before removal
[ "$1" = "upgrade" ] && exit 0
BACKUP="/etc/enigma2/{PLUGIN_NAME}_backup"
if [ -d "{PLUGIN_DIR}" ]; then
    mkdir -p "$BACKUP"
    for f in "{PLUGIN_DIR}"/*.json "{PLUGIN_DIR}"/*.conf; do
        [ -f "$f" ] && cp -p "$f" "$BACKUP"/
    done
    echo "User files saved in $BACKUP"
fi
exit 0
