from Plugins.Plugin import PluginDescriptor

PLUGIN_NAME = "MyHits"
PLUGIN_VERSION = "2.1.0"


def main(session, **kwargs):
    from .screens import MyhitsMainScreen
    session.open(MyhitsMainScreen)


def menu(menuid, **kwargs):
    if menuid == "mainmenu":
        return [(PLUGIN_NAME, main, "myhits_browser", 50)]
    return []


def Plugins(**kwargs):
    from .skins import PLUGIN_LOGO, register_fonts
    register_fonts()
    return [
        PluginDescriptor(
            name=PLUGIN_NAME,
            description="Browse online music providers",
            where=PluginDescriptor.WHERE_PLUGINMENU,
            icon=PLUGIN_LOGO,
            fnc=main
        ),
        PluginDescriptor(
            name=PLUGIN_NAME,
            description="Browse online music providers",
            where=PluginDescriptor.WHERE_MENU,
            fnc=menu
        ),
    ]
