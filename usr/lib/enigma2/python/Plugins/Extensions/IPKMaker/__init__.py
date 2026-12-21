# -*- coding: utf-8 -*-
# IPK Maker - localization (gettext). Source language: English.
# Translations live in locale/<lang>/LC_MESSAGES/IPKMaker.mo
import gettext
import os

PluginLanguageDomain = "IPKMaker"
PluginLanguagePath = os.path.join(
    os.path.dirname(
        os.path.abspath(__file__)),
    "locale")
__version__ = "1.0"


def localeInit():
    try:
        from Components.Language import language
        lang = language.getLanguage()[:2]
        os.environ["LANGUAGE"] = lang
    except Exception:
        pass
    gettext.bindtextdomain(PluginLanguageDomain, PluginLanguagePath)


def _(txt):
    if not txt:
        return txt
    t = gettext.dgettext(PluginLanguageDomain, txt)
    if t == txt:
        t = gettext.gettext(txt)
    return t


localeInit()
try:
    from Components.Language import language
    language.addCallback(localeInit)  # the function itself, not localeInit()
except Exception:
    pass
