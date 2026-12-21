#!/bin/sh
# @title: Clean __pycache__, set permissions (files 644, folders 755, .sh 755) + message
find "{PLUGIN_DIR}" -name '__pycache__' -type d -exec rm -rf {} + > /dev/null 2>&1
find "{PLUGIN_DIR}" -type f -exec chmod 644 {} \; > /dev/null 2>&1
find "{PLUGIN_DIR}" -type d -exec chmod 755 {} \; > /dev/null 2>&1
find "{PLUGIN_DIR}" -name '*.sh' -exec chmod 755 {} \; > /dev/null 2>&1
echo "{PLUGIN_NAME} {VERSION} installed successfully."
echo "Please restart Enigma2 to load the plugin."
exit 0
