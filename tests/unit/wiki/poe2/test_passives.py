from types import SimpleNamespace

from PyPoE.wiki.poe2.passives import PassiveSkillParser


def test_buff_reuses_final_zero_slot_without_renumbering_normal_stats(monkeypatch):
    parser = object.__new__(PassiveSkillParser)
    parser.specification = SimpleNamespace(poe2_patch=None)
    monkeypatch.setattr(parser, "_get_stats", lambda stats, values, **kwargs: list(stats))
    passive = {
        "Id": "test",
        "GrantedSkill": {"BaseItemType": {"Name": "Example"}},
        "SkillPointsGranted": 0,
        "WeaponPointsGranted": 0,
        "Stats": [{"Id": "unused"}, {"Id": "damage"}, {"Id": "unused"}],
        "Stat1Value": 0,
        "Stat2Value": 3,
        "Stat3Value": 0,
        "PassiveSkillBuffs": [
            {
                "BuffDefinition": {"Stats": [{"Id": "[[Nearby|nearby]]"}]},
                "Buff_StatValues": [10],
                "AuraRadius": 25,
            }
        ],
    }
    fields = {}
    text = parser._stats(passive, fields)
    assert text == "Grants Skill: [[Example]]<br>damage<br>{{Radius|nearby|2.5m}}"
    assert fields == {
        "stat2_id": "damage",
        "stat2_value": 3,
        "stat3_id": "[[Nearby|nearby]]",
        "stat3_value": 10,
    }
