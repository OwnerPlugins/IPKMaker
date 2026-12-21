#!/bin/sh
# @title: Check Python modules (requests, six) and say what is missing + message
# only reports: never install from here, opkg / dpkg hold their lock while this runs
MISSING=""
if command -v python3 > /dev/null 2>&1; then
    for MOD in requests six; do
        python3 -c "import $MOD" > /dev/null 2>&1 || MISSING="$MISSING python3-$MOD"
    done
fi
if [ -n "$MISSING" ]; then
    echo ""
    echo "Required, missing:$MISSING"
    if command -v opkg > /dev/null 2>&1; then
        echo "Install it:  opkg install$MISSING"
    else
        echo "Install it:  apt-get install$MISSING"
    fi
fi
echo ""
echo "{PLUGIN_NAME} {VERSION} installed. Please restart Enigma2."
exit 0
