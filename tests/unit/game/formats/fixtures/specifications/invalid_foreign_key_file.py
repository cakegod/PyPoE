"""Specification used for tests"""

from PyPoE.game.schemas.fields import Field, Specification, TableSpec

specification = Specification(
    1,
    {
        "Main.dat": TableSpec(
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
