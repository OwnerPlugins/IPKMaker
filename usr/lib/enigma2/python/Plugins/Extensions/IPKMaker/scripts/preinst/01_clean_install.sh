#!/bin/sh
# @title: Clean install: remove the old plugin folder if it exists
echo "Checking for an older version of {PLUGIN_NAME}..."
if [ -d "{PLUGIN_DIR}" ]; then
    rm -rf "{PLUGIN_DIR}" > /dev/null 2>&1
    echo "An older version of {PLUGIN_NAME} was found and removed."
else
    echo "{PLUGIN_NAME} was not found on the box: new installation."
fi
echo "Proceeding to installation..."
exit 0
