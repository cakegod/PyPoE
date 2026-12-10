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
                ),
                Field(
                    name="ForeignKeyOffset",
                    type="int",
                ),
                Field(
                    name="ForeignKeyMismatch",
                    type="int",
                    key="Other.dat",
                ),
                Field(
                    name="ForeignKeyNone",
                    type="int",
                ),
                Field(
                    name="ForeignKeyCellValue",
                    type="int",
                ),
                Field(
                    name="ConstTest",
                    type="int",
                ),
            ),
        ),
        "Other.dat": File(
            fields=(
                Field(
                    name="Value",
                    type="int",
                    unique=True,
                ),
            ),
        ),
    },
)
