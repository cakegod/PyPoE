"""Administrative parser init"""

from PyPoE.wiki.poe2.admin.unique import UniqueCommandHandler

ADMIN_HANDLERS = [UniqueCommandHandler]

__all__ = ["ADMIN_HANDLERS"]
