#!/bin/sh
# @title: Remove the plugin folder (only on a real removal, never on upgrade)
case "$1" in
    remove|purge|"") ;;
    *) exit 0 ;;
esac
if [ -d "{PLUGIN_DIR}" ]; then
    rm -rf "{PLUGIN_DIR}" > /dev/null 2>&1
    echo "Plugin folder removed: {PLUGIN_DIR}"
fi
echo "****************************************"
echo "*  {PLUGIN_NAME} removed."
echo "*  Please restart Enigma2.             *"
echo "****************************************"
exit 0
