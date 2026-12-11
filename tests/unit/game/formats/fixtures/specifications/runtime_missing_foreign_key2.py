"""Specification used for tests"""

from PyPoE.game.schemas.fields import Field, Specification, TableSpec

specification = Specification(
    1,
    {
        "Main.dat": TableSpec(
            fields=(
                Field(
                    name="ForeignKey",
                    type="int",
                    key="Other.dat",
                    key_id="Value",
                ),
                Field(
                    name="ForeignKeyOffset",
                    type="int",
                ),
                Field(
                    name="ForeignKeyMismatch",
                    type="int",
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
        "Other.dat": TableSpec(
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
