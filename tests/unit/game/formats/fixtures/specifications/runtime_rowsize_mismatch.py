"""Specification used for tests"""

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
                Field(
                    name="Two",
                    type="int",
                ),
                Field(
                    name="Three",
                    type="int",
                ),
                Field(
                    name="Four",
                    type="int",
                ),
                Field(
                    name="Five",
                    type="int",
                ),
                Field(
                    name="Six",
                    type="int",
                ),
                Field(
                    name="Seven",
                    type="int",
                ),
            ),
        ),
    },
)
