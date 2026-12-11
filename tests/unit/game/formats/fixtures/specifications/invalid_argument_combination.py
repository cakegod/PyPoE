"""Specification used for tests"""

from PyPoE.game.schemas.fields import Field, Specification, TableSpec

specification = Specification(
    1,
    {
        "Main.dat": TableSpec(
            fields=(
                Field(
                    name="Invalid",
                    type="int",
                    key="Other.dat",
                    enum="MOD_DOMAIN",
                ),
            ),
        ),
        "Other.dat": TableSpec(
            fields=(),
        ),
    },
)
