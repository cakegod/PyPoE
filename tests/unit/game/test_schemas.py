"""The PoE 1 preview versions share layouts, but each owns its mutable schema."""

from PyPoE.game.constants import VERSION
from PyPoE.game.schemas import load


def test_preview_schemas_are_independent():
    alpha = load(version=VERSION.ALPHA, validate=True)
    beta = load(version=VERSION.BETA, validate=True)
    assert alpha.as_dict() == beta.as_dict()
    table = "BestiaryFamilies.dat"
    assert len(alpha[table].fields) == 13
    assert alpha[table].fields["Id"] is not beta[table].fields["Id"]
    assert load(version=VERSION.BETA, reload=True) is not beta
    assert load(version=VERSION.ALPHA) is alpha
