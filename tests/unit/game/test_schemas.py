import pytest

from PyPoE.game.constants import VERSION
from PyPoE.game.schemas import load, load_for_poe2_patch


@pytest.mark.parametrize("version", [VERSION.STABLE, VERSION.GENERATED, VERSION.POE2])
def test_bundled_schema_references_resolve(version):
    load(version=version, validate=True)


def test_poe2_patch_references_resolve():
    load_for_poe2_patch("1.0.0.1").validate()


def test_preview_schemas_are_independent():
    alpha = load(version=VERSION.ALPHA, validate=True)
    beta = load(version=VERSION.BETA, validate=True)
    assert alpha.as_dict() == beta.as_dict()
    table = "BestiaryFamilies.dat"
    assert len(alpha[table].fields) == 13
    assert alpha[table].fields["Id"] is not beta[table].fields["Id"]
    assert load(version=VERSION.BETA, reload=True) is not beta
    assert load(version=VERSION.ALPHA) is alpha
