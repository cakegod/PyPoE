"""Specification used for tests"""

from PyPoE.game.schemas.fields import Field, File, Specification

specification = Specification(
    1,
    {
        "Main.dat": File(
            fields=(
                Field(
                    name="Missing",
                    type="int",
                    key="Missing.dat",
                ),
            ),
        ),
    },
)
