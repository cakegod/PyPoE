"""Specification used for tests"""

from PyPoE.game.schemas.fields import Field, Specification, TableSpec, VirtualField

specification = Specification(
    1,
    {
        "Main.dat": TableSpec(
            fields=(
                Field(
                    name="One",
                    type="ref|list|int",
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
            ),
            virtual_fields=(
                VirtualField(
                    name="Virtual",
                    fields=("One", "Two"),
                    zip=True,
                ),
            ),
        ),
    },
)
