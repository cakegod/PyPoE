"""GGPK Viewer code

Specific code for the GGPK Viewer UI application.
"""


from PyPoE.legacy_ui.ggpk_viewer.core import GGPKViewerMainWindow
from PyPoE.legacy_ui.shared import main


__all__ = ["GGPKViewerMainWindow"]


if __name__ == "__main__":
    main(GGPKViewerMainWindow)
