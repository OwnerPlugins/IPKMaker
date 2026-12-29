#!/bin/bash
## setup command=wget -q --no-check-certificate https://raw.githubusercontent.com/Belfagor2005/IPKMaker/main/installer.sh -O - | /bin/sh

version='1.1'
changelog='- Popup when a new version is available'
TMPPATH=/tmp/ipkmaker-install
FILEPATH=/tmp/ipkmaker-main.tar.gz

echo "Starting IPK Maker installation..."

# Determine plugin path based on architecture
if [ ! -d /usr/lib64 ]; then
    PLUGINPATH=/usr/lib/enigma2/python/Plugins/Extensions/IPKMaker
else
    PLUGINPATH=/usr/lib64/enigma2/python/Plugins/Extensions/IPKMaker
fi

# Cleanup function
cleanup() {
    echo "Cleaning up temporary files..."
    [ -d "$TMPPATH" ] && rm -rf "$TMPPATH"
    [ -f "$FILEPATH" ] && rm -f "$FILEPATH"
}

# Detect OS type
detect_os() {
    if [ -f /var/lib/dpkg/status ]; then
        OSTYPE="DreamOs"
        STATUS="/var/lib/dpkg/status"
    elif [ -f /etc/opkg/opkg.conf ] || [ -f /var/lib/opkg/status ]; then
        OSTYPE="OE"
        STATUS="/var/lib/opkg/status"
    else
        OSTYPE="Unknown"
        STATUS=""
    fi
    echo "Detected OS type: $OSTYPE"
}

detect_os

# IPK Maker needs Python 3
if ! python --version 2>&1 | grep -q '^Python 3\.'; then
    if ! python3 --version >/dev/null 2>&1; then
        echo "IPK Maker requires a Python 3 image (OpenPLi 9+, OpenATV 7+)."
        exit 1
    fi
fi
echo "Python3 image detected"

# Cleanup before starting
cleanup
mkdir -p "$TMPPATH"

# Install wget if missing
if ! command -v wget >/dev/null 2>&1; then
    echo "Installing wget..."
    case "$OSTYPE" in
        "DreamOs")
            apt-get update && apt-get install -y wget || { echo "Failed to install wget"; exit 1; }
            ;;
        "OE")
            opkg update && opkg install wget || { echo "Failed to install wget"; exit 1; }
            ;;
        *)
            echo "Unsupported OS type. Cannot install wget."
            exit 1
            ;;
    esac
else
    echo "wget is available"
fi

# Remove an older version (settings and profiles stay in /etc/enigma2/ipkmaker)
if [ -d "$PLUGINPATH" ]; then
    echo "Removing the previous version of IPK Maker..."
    rm -rf "$PLUGINPATH"
fi

# Download and extract
echo "Downloading IPK Maker..."
wget --no-check-certificate 'https://github.com/Belfagor2005/IPKMaker/archive/refs/heads/main.tar.gz' -O "$FILEPATH"
if [ $? -ne 0 ]; then
    echo "Failed to download IPK Maker package!"
    cleanup
    exit 1
fi

echo "Extracting package..."
tar -xzf "$FILEPATH" -C "$TMPPATH"
if [ $? -ne 0 ]; then
    echo "Failed to extract IPK Maker package!"
    cleanup
    exit 1
fi

# Install plugin files
echo "Installing plugin files..."
mkdir -p "$PLUGINPATH"

if [ -d "$TMPPATH/IPKMaker-main/usr/lib/enigma2/python/Plugins/Extensions/IPKMaker" ]; then
    cp -r "$TMPPATH/IPKMaker-main/usr/lib/enigma2/python/Plugins/Extensions/IPKMaker"/* "$PLUGINPATH/" 2>/dev/null
    echo "Copied from standard plugin directory"
elif [ -d "$TMPPATH/IPKMaker-main/usr" ]; then
    cp -r "$TMPPATH/IPKMaker-main/usr"/* /usr/ 2>/dev/null
    echo "Copied entire usr structure"
else
    echo "Could not find plugin files in extracted archive"
    find "$TMPPATH" -type d | head -10
    cleanup
    exit 1
fi

# Script templates must stay executable
find "$PLUGINPATH/scripts" -name '*.sh' -exec chmod 755 {} \; > /dev/null 2>&1

# Old work folder from previous versions
rm -rf /tmp/ipkmaker > /dev/null 2>&1

sync

# Verify installation
echo "Verifying installation..."
if [ -f "$PLUGINPATH/plugin.py" ]; then
    echo "Plugin installed in: $PLUGINPATH"
else
    echo "Plugin installation failed!"
    cleanup
    exit 1
fi

# Cleanup
cleanup
sync

# System info
FILE="/etc/image-version"
box_type=$(head -n 1 /etc/hostname 2>/dev/null || echo "Unknown")
distro_value=$(grep '^distro=' "$FILE" 2>/dev/null | awk -F '=' '{print $2}')
distro_version=$(grep '^version=' "$FILE" 2>/dev/null | awk -F '=' '{print $2}')
python_vers=$(python --version 2>&1)

cat <<EOT

#########################################################
#               INSTALLED SUCCESSFULLY                  #
#                developed by LULULLA                   #
#               https://corvoboys.org                   #
#########################################################
#           your Device will RESTART Now                #
#########################################################
Debug information:
BOX MODEL: $box_type
OS SYSTEM: $OSTYPE
PYTHON: $python_vers
IMAGE NAME: ${distro_value:-Unknown}
IMAGE VERSION: ${distro_version:-Unknown}
PLUGIN VERSION: $version
CHANGES: $changelog
EOT

sleep 3
killall -9 enigma2 > /dev/null 2>&1
exit 0
