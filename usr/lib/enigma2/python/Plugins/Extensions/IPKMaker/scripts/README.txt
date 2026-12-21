IPK Maker - script templates

One folder per script type: preinst, postinst, prerm, postrm.
Every .sh file is a template; the first one (by name) is the default.
Line 2 "# @title: ..." is the name shown in the menu (removed from the script).

Placeholders, replaced when the package is built:
  {PLUGIN_DIR}    /usr/lib/enigma2/python/Plugins/Extensions/Name
  {PLUGIN_NAME}   Name
  {PLUGIN_LOWER}  name (lowercase)
  {PACKAGE}       enigma2-plugin-extensions-name
  {VERSION}       package version
  {MAINTAINER}    maintainer

Your own templates: put them in /etc/enigma2/ipkmaker/scripts/<type>/
(same format): they survive plugin updates and appear first in the list.
