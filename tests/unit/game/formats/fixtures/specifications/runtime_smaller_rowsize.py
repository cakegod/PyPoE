"""Specification smaller than the real row, used to test the accepted side"""

from PyPoE.game.schemas.fields import Field, Specification, TableSpec

specification = Specification(
    1,
    {
        "Main.dat": TableSpec(
            fields=(
                Field(
                    name="One",
                    type="int",
                ),
            ),
        ),
    },
)
