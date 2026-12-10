"""UI Code"""


from PyPoE.legacy_ui.ggpk_viewer import GGPKViewerMainWindow
from PyPoE.legacy_ui.launchpad import launchpad_main


__all__ = []

_apps = [GGPKViewerMainWindow]

# Entry point


def main(*args, **kwargs):
    launchpad_main(_apps, *args, **kwargs)


if __name__ == "__main__":
    main()
