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
                ),
                Field(
                    name="ForeignKeyOffset",
                    type="int",
                    key="Other.dat",
                    key_offset=1,
                ),
                Field(
                    name="ForeignKeyMismatch",
                    type="int",
                ),
                Field(
                    name="ForeignKeyNone",
                    type="int",
                    key="Other.dat",
                ),
                Field(
                    name="ForeignKeyCellValue",
                    type="int",
                    key="Other.dat",
                    key_id="Value",
                ),
                Field(
                    name="ConstTest",
                    type="int",
                    enum="MOD_DOMAIN",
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
