"""Specification smaller than the real row, used to test the accepted side"""

from PyPoE.game.schemas.fields import Field, File, Specification

specification = Specification(
    1,
    {
        "Main.dat": File(
            fields=(
                Field(
                    name="One",
                    type="int",
                ),
            ),
        ),
    },
)
