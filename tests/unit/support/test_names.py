import pytest

from pypoe.support.names import exact_names, matching_names


@pytest.mark.shared_native("names.matching_names")
@pytest.mark.usefixtures("check_native_calls")
def test_search_orders_level_numbers_and_suggests_near_misses() -> None:
    names = {"Level 10", "Level 2", "Spark"}
    assert matching_names(names, "lev", "gem") == ["Level 2", "Level 10"]
    with pytest.raises(ValueError, match="Did you mean Spark"):
        assert not matching_names(names, "sparc", "gem")


@pytest.mark.shared_native("names.exact_names")
@pytest.mark.usefixtures("check_native_calls")
def test_exact_names_prefer_multiple_valid_terms_and_keep_their_order() -> None:
    names = {"Blue", "Red", "Red Blue", "Shortbow"}
    assert exact_names(["red", "BLUE"], names, "") == ["Red", "Blue"]
    assert exact_names(["Red Blue"], names, "") == ["Red Blue"]
    with pytest.raises(ValueError, match="Did you mean Shortbow"):
        assert not exact_names(["Short", "Bow"], names, "")


@pytest.mark.shared_native("names.matching_names")
@pytest.mark.usefixtures("check_native_calls")
def test_search_ignores_punctuation_and_spaces_when_needed() -> None:
    names = {"Shortbow", "Two-Stone Ring", "Prospero's Coin"}
    assert matching_names(names, "short bow", "item") == ["Shortbow"]
    assert matching_names(names, "two stone", "item") == ["Two-Stone Ring"]
    assert matching_names(names, "prosperos", "item") == ["Prospero's Coin"]


@pytest.mark.shared_native("names.exact_names", "names.matching_names")
@pytest.mark.usefixtures("check_native_calls")
def test_full_name_without_spaces_is_not_hidden_by_unrelated_substrings() -> None:
    names = {"Bleed I", "Bleed II", "Bleeding Concoction"}
    assert matching_names(names, "BleedI", "gem") == ["Bleed I", "Bleeding Concoction"]
    # With no literal matches, keep the broader punctuation-insensitive fallback.
    assert matching_names(names, "bleed-i", "gem") == ["Bleed I", "Bleed II", "Bleeding Concoction"]
    with pytest.raises(ValueError, match="No matching export"):
        assert not exact_names(["BleedI"], names, "")


@pytest.mark.shared_native("names.matching_names")
@pytest.mark.usefixtures("check_native_calls")
def test_punctuation_insensitive_exact_matches_outrank_substring_hits() -> None:
    names = {"Got Short Bow", "Short-Bow", "Shortbow Ring"}
    assert matching_names(names, "Short Bow", "item") == ["Short-Bow", "Got Short Bow"]
    aliases = {"Old-Name": "New"}
    assert matching_names(["Old Name II", "New"], "Old Name", "unique item", aliases=aliases) == [
        "New",
        "Old Name II",
    ]


@pytest.mark.shared_native("names.exact_names")
@pytest.mark.usefixtures("check_native_calls")
def test_case_insensitive_lookup_never_guesses_between_variants() -> None:
    names = {"First", "FIRST"}
    names.add("Second")
    assert exact_names(["First", "SECOND", "FIRST", "SECOND"], names, "") == [
        "First",
        "Second",
        "FIRST",
        "Second",
    ]
    with pytest.raises(ValueError, match="exact spelling"):
        assert not exact_names(["first"], names, "")


@pytest.mark.shared_native("names.exact_names", "names.matching_names")
@pytest.mark.usefixtures("check_native_calls")
def test_find_ranks_exact_names_and_keeps_original_spelling() -> None:
    assert matching_names(["Old Mjölner", "Mjölner"], "  MJOLNER ", "unique item") == [
        "Mjölner",
        "Old Mjölner",
    ]
    assert matching_names(["Ice Nova", "Fire Nova"], "nova ice", "gem") == ["Ice Nova"]
    assert matching_names(["BaseItems.dat", "Items.dat"], "items", "table") == [
        "Items.dat",
        "BaseItems.dat",
    ]
    aliases = {"Old Name": "New", "Old Names": "New"}
    assert matching_names(["New", "Old Name II"], "old name", "unique item", aliases=aliases) == [
        "New",
        "Old Name II",
    ]
    with pytest.raises(ValueError, match="No matching export"):
        assert not exact_names(["Mjolner"], {"Mjölner"}, "")
