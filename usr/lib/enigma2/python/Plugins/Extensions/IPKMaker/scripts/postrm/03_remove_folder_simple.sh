#!/bin/sh
# @title: Remove the plugin folder (always, simple version)
if [ -d "{PLUGIN_DIR}" ]; then
    rm -rf "{PLUGIN_DIR}" > /dev/null 2>&1
fi
echo "{PLUGIN_NAME} removed. Please restart Enigma2."
exit 0
