"""Specification used for tests"""

from PyPoE.game.schemas.fields import Field, File, Specification

specification = Specification(
    1,
    {
        "Main.dat": File(
            fields=(
                Field(
                    name="Invalid",
                    type="int",
                    key="Other.dat",
                    enum="MOD_DOMAIN",
                ),
            ),
        ),
        "Other.dat": File(
            fields=(),
        ),
    },
)
