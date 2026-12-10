"""Specification used for tests"""

from PyPoE.game.schemas.fields import Field, File, Specification

specification = Specification(
    1,
    {
        "Main.dat": File(
            fields=(
                Field(
                    name="ForeignKey",
                    type="int",
                    key="Other.dat",
                    key_id="Missing",
                ),
            ),
        ),
        "Other.dat": File(
            fields=(),
        ),
    },
)
