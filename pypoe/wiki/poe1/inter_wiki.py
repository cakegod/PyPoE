"""Link English PoE 1 stat text without changing existing wiki links."""

import re
from collections import defaultdict
from functools import lru_cache, partial
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator


def _titles(names: str, prefix: str = "") -> Iterator[str]:
    """Ordered literal page names, separated by commas rather than regex syntax.

    Yields:
        Each trimmed, optionally prefixed literal page name.
    """
    for name in names.split(","):
        yield prefix + name.strip()


def _plural(title: str) -> tuple[str, str]:
    """The singular title also matches the regular plural ending in s.

    Returns:
        The plural-aware pattern and the canonical title.
    """
    return f"{title}(?:|s)", title


def _plurals(names: str) -> Iterator[tuple[str, str]]:
    return map(_plural, _titles(names))


def _of(item: str, kinds: str) -> Iterator[tuple[str, str]]:
    for kind in kinds.split():
        yield f"{item}(?:|s) of {kind}", f"{item} of {kind}"


def _gem_tags(tags: str, target: str = "{} (gem tag)") -> Iterator[tuple[str, str]]:
    for tag in tags.split():
        yield f"{tag} (?:Skill|Gem)(?:|s)", target.format(tag)


def _scarabs(kinds: str) -> Iterator[tuple[str, str]]:
    for kind in kinds.split():
        yield f"{kind} Scarab(?:|s)", f"{kind} Scarab (disambiguation)"


# Earlier passes have priority. Within a pass, the first matching rule wins.
# Keep split families in their original passes; only expand them at import time.
# A name links to itself. For other forms, give a regex and its wiki title.
Rule = str | tuple[str, str]
_PASSES: tuple[tuple[Rule, ...], ...] = (
    (
        *(
            (f"(?<=ll is ){name}", f"{name} (passive skill)")
            for name in _titles(
                "Adrenaline, Blacksmith, Eye of the Storm, Feast of Flesh, Intensity"
            )
        ),
        ("(?<=ll is )(?!a Jewel).+", "{text}"),
        # Crucible notables
        ("(?<=Allocates ).+", "{text}"),
        # Enchantments repeat the same fifteen effects, in rank order.
        *(
            f"{rank} of {effect}"
            for rank in ("Commandment", "Decree", "Edict", "Word")
            for effect in _titles(
                "Blades, Flames, Force, Frost, Fury, Inferno, Ire, Light, Reflection, Spite, Thunder, War, Winter, the Grave, the Tempest"
            )
        ),
        # Vaal Skills
        *_titles(
            """
            Absolution, Animate Weapon, Arctic Armour, Arc, Blade Flurry, Blade Vortex,
            Blight, Breach, Burning Arrow, Caustic Arrow, Clarity, Cleave, Cold Snap,
            Cyclone, Detonate Dead, Discipline, Domination, Double Strike, Earthquake,
            Fireball, Firestorm, Flameblast, Flicker Strike, Glacial Hammer, Grace,
            Ground Slam, Haste, Ice Nova, Ice Shot, Immortal Call
            """,
            prefix="Vaal ",
        ),
    ),
    (
        *_titles(
            """
            Impurity of Fire, Impurity of Ice, Impurity of Lightning, Lightning Arrow,
            Lightning Strike, Lightning Trap, Lightning Warp, Molten Shell, Molten Strike,
            Power Siphon, Rain of Arrows, Reap, Reave, Rejuvenation Totem, Righteous Fire,
            Spark, Spectral Throw, Storm Call, Summon Skeletons, Venom Gyre,
            Volcanic Fissure
            """,
            prefix="Vaal ",
        ),
        # Skills
        *_titles("Alchemist's Mark, Ancestral Cry, Ancestral Protector, Ancestral Warchief, Anger"),
        ("Animate(?:|d) Guardian(?!'s Weapon)", "Animate Guardian"),
        ("Animate(?:|d) Weapon(?:|s)", "Animate Weapon"),
        *_titles(
            """
            Arcane Cloak, Arcanist Brand, Arctic Armour, Armageddon Brand,
            Artillery Ballista, Assassin's Mark, Autoexertion, Automation, Ball Lightning,
            Bane, Barrage, Battlemage's Cry, Bear Trap, Berserk, Blade Blast, Blade Flurry,
            Blade Trap, Blade Vortex, Bladefall, Bladestorm, Blast Rain, Blazing Salvo,
            Blink Arrow, Blood and Sand, Blood Rage, Bodyswap, Bone Offering, Boneshatter,
            Brand Recall, Burning Arrow, Caustic Arrow, Chain Hook, Charged Dash, Clarity,
            Cleave, Cobra Lash, Cold Snap, Conductivity, Conflagration, Consecrated Path,
            Contagion, Conversion Trap, Convocation, Corrupting Fever, Crackling Lance,
            Creeping Frost, Cremation, Crushing Fist, Cyclone, Dark Bargain, Decoy Totem,
            Defiance Banner, Desecrate, Despair, Destructive Link, Determination,
            Detonate Dead, Detonate Mines, Devouring Totem, Discharge, Discipline,
            Divine Blast, Divine Ire, Divine Retribution, Dominating Blow, Double Strike,
            Dread Banner, Dual Strike, Earthquake
            """
        ),
    ),
    (
        *_titles(
            """
            Earthshatter, Elemental Hit, Elemental Weakness, Enduring Cry, Energy Blade,
            Enfeeble, Ensnaring Arrow, Essence Drain, Ethereal Knives, Eviscerate,
            Explosive Arrow, Explosive Concoction, Explosive Trap, Exsanguinate,
            Eye of Winter, Fire Trap, Fireball, Firestorm, Flame Dash, Flame Link,
            Flame Surge, Flame Wall, Flameblast, Flamethrower Trap, Flammability,
            Flesh and Stone, Flesh Offering, Flicker Strike, Forbidden Rite, Freezing Pulse,
            Frost Blades, Frost Bomb, Frost Shield, Frost Wall, Frostbite, Frostblink,
            Frostbolt, Frozen Legion, Galvanic Arrow, Galvanic Field, General's Cry,
            Glacial Cascade, Glacial Hammer, Glacial Shield Swipe, Grace, Ground Slam,
            Haste, Hatred, Heavy Strike, Herald of Agony, Herald of Ash, Herald of Ice,
            Herald of Purity, Herald of Thunder, Hexblast, Holy Flame Totem, Holy Hammers,
            Holy Strike, Holy Sweep, Hydrosphere, Ice Crash, Ice Nova, Ice Shot, Ice Spear,
            Ice Trap, Icicle Mine, Immortal Call, Incinerate, Infernal Blow, Infernal Cry,
            Intimidating Cry, Intuitive Link, Kinetic Blast, Kinetic Bolt,
            Kinetic Fusillade, Kinetic Rain, Lacerate, Lancing Steel, Leap Slam,
            Lightning Arrow, Lightning Conduit, Lightning Spire Trap, Lightning Strike,
            Lightning Tendrils, Lightning Trap, Lightning Warp, Malevolence, Manabond,
            Mana-Infused Staff, Mirror Arrow, Molten Shell, Molten Strike, Orb of Storms,
            Pact of Beidat, Pact of Ghorr, Pact of K'Tash, Pact of Lycia
            """
        ),
    ),
    (
        *_titles(
            """
            Penance Brand, Perforate, Pestilent Strike, Petrified Blood, Phase Run,
            Plague Bearer, Poacher's Mark, Poisonous Concoction, Portal, Power Siphon,
            Precision, Pride, Protective Link, Puncture, Punishment, Purifying Flame,
            Purity of Elements, Purity of Fire, Purity of Ice, Purity of Lightning,
            Pyroclast Mine, Quickstep, Rage Vortex, Rain of Arrows
            """
        ),
        ("Raise(?:|d) Spectre(?:|s)", "Raise Spectre"),
        ("Raise(?:|d) Zombie(?:|s)", "Raise Zombie"),
        *_titles(
            """
            Rallying Cry, Reave, Rejuvenation Totem, Righteous Fire, Rolling Magma,
            Scorching Ray, Scourge Arrow, Searing Bond, Seismic Cry, Seismic Trap,
            Shattering Steel, Shield Charge, Shield Crush, Shield of Light, Shock Nova,
            Shockwave Totem, Shrapnel Ballista, Siege Ballista, Sigil of Power,
            Siphoning Trap, Smite, Smoke Mine, Snipe, Sniper's Mark, Somatic Shell,
            Soul Link, Soulrend, Spark, Spectral Helix, Spectral Shield Throw,
            Spectral Throw, Spellslinger, Spirit Offering, Split Arrow, Splitting Steel,
            Static Strike, Steelskin, Storm Brand, Storm Burst, Storm Call, Storm Rain,
            Stormbind, Stormblast Mine
            """
        ),
        *(
            (f"Summon(?:|ed) {minion.removesuffix('s')}(?:|s)", f"Summon {minion}")
            for minion in _titles(
                "Carrion Golem, Chaos Golem, Flame Golem, Holy Relic, Ice Golem, Lightning Golem, Raging Spirit, Reaper, Skeletons, Skitterbots, Stone Golem"
            )
        ),
        *_titles(
            """
            Sunder, Swordstorm, Tectonic Slam, Tempest Shield, Temporal Chains,
            Temporal Rift, Thunderstorm, Tornado Shot, Tornado, Toxic Rain, Unearth,
            Vampiric Link, Vengeful Cry, Venom Gyre, Vigilant Strike, Viper Strike,
            Vitality
            """
        ),
    ),
    (
        *_titles(
            """
            Void Sphere, Volatile Dead, Volcanic Fissure, Voltaxic Burst, Vortex,
            Vulnerability, War Banner, Warlord's Mark, Wave of Conviction, Whirling Blades,
            Wild Strike, Winter Orb, Wintertide Brand, Wither, Withering Step, Wrath,
            Zealotry, Wall of Force
            """
        ),
        # Other skills
        *_titles(
            """
            Abberath's Fury, Animate Guardian's Weapon, Approaching Flames, Arcane Wake,
            Aspect of the Avian, Aspect of the Cat, Aspect of the Crab,
            Aspect of the Spider, Avenging Flame, Barkskin, Blazing Glare, Blood Offering,
            Blood Sacrament, Bone Corpses, Bone Nova, Brandsurge, Call of Steel,
            Caustic Retribution, Ceaseless Flesh, Cinders, Cold Aegis, Consecrate,
            Contaminate, Corpse Walk, Crab Totem, Create Lesser Shrine, Death Aura,
            Death Walk, Death Wish, Doom Blast, Doryani's Touch, Elemental Aegis,
            Elemental Warding, Embrace Madness, Envy, Feast of Flesh, Fire Aegis,
            Fire Burst, Fiery Impact, Flames of Judgement, Fog of War, Frozen Sweep,
            Glimpse of Eternity, Gluttony of Elements, Gore Shockwave, Gravity Sphere,
            Icestorm, Icicle Burst, Illusory Warp, Lightning Aegis, Lightning Bolt,
            Manifest Dancing Dervishes, Misty Reflection, Molten Burst, Pacify,
            Penance Mark, Petrification Statue, Physical Aegis, Primal Aegis,
            Queen's Demand
            """
        ),
        ("Raise(?:|d) Spider(?:|s)", "Raise Spiders"),
        *_titles("Ravenous, Savage Barnacle, Shade Form, Shield Shatter, Shock Ground"),
        ("Shockwave", "Shockwave (skill)"),
        *_titles(
            """
            Signal Prey, Spectral Spirits, Spirit Burst, Stalking Pustule, Stance Swap,
            Starfall, Storm of Judgement
            """
        ),
        ("Summon(?:|ed) Arbalist(?:|s)", "Summon Arbalists"),
        *_titles(
            "Summon Bestial Rhoa, Summon Bestial Snake, Summon Bestial Ursa, Summon Doedre's Effigy"
        ),
    ),
    (
        "Summon Elemental Relic",
        *(
            f"Summon {kind} of {effect}"
            for kind in ("Greater Harbinger", "Harbinger")
            for effect in ("Brutality", "Directions", "Focus", "Storms", "the Arcane", "Time")
        ),
        *_titles("Summon Phantasm, Summon Sentinel of Radiance, Summon Shaper Memory"),
        ("Summon(?:|ed) Spectral (?:Wolf|Wolves)", "Summon Spectral Wolf"),
        *(
            f"Summon Spirit of {name}"
            for name in [
                "Ahuana",
                "Akoya",
                "Ikiaho",
                "Kahuturoa",
                "Kaom",
                "Kiloava",
                "Maata",
                "Rakiata",
                "Tawhanuku",
                "Utula",
            ]
        ),
        *_titles("Summon Taunting Contraption, Summon Triggerbots, Summon Void Spawn"),
        ("(?:Summon )?Volatile Anomaly", "Volatile Anomaly"),
        *_titles(
            """
            Suspend in Time, Tawhoa's Chosen, Tears of Rot, Tentacle Whip, Thirst for Blood,
            Twister, Unbound Avatar, Unhinge, Unseen Strike, Void Gaze, Void Shot,
            Ward Shatter
            """
        ),
        # Minions
        "Agony Crawler",
        *_of("Sentinel", "Absolution Dominance Purity Radiance"),
        ("Summoned Golem(?:|s)", "Golem"),
        ("Summoned Phantasm(?:|s)", "Summon Phantasm Support"),
        # Passive skills
        "Crucible Passive Skill Tree",
        _plural("Crucible Passive Skill"),
        ("Passive (?:Skill )?Tree", "Passive Skill Tree"),
        ("Passive Skill(?:|s)|Passives", "Passive Skill"),
        _plural("Jewel Socket"),
        # Ordinary keystones
        *_titles(
            """
            Acrobatics, Ancestral Bond, Arrow Dancing, Arsenal of Vengeance, Avatar of Fire,
            Bitter Frost, Blood Magic, Bloodsoaked Blade, Call to Arms, Chaos Inoculation,
            Conduit, Crimson Dance, Divine Shield, Eldritch Battery, Elemental Equilibrium,
            Elemental Overload, Eternal Youth, Ghost Dance, Ghost Reaver, Glancing Blows,
            Hex Master, Imbalanced Guard, Iron Grip, Iron Reflexes, Iron Will, Lethe Shade,
            Magebane, Mind Over Matter, Minion Instability, Necromantic Aegis,
            Pain Attunement, Perfect Agony, Point Blank, Precise Technique,
            Resolute Technique, Roiling Tempest, Runebinder, Solipsism, Supreme Ego,
            The Agnostic, The Impaler, Unwavering Stance
            """
        ),
    ),
    (
        *_titles(
            "Vaal Pact, Versatile Combatant, Voracious Flame, Wicked Ward, Wind Dancer, Zealot's Oath"
        ),
        # Timeless jewel keystones
        *_titles(
            """
            Chainbreaker, Corrupted Soul, Dance with Death, Divine Flesh, Immortal Ambition,
            Inner Conviction, Power of Purpose, Second Sight, Strength of Blood,
            Supreme Decadence, Supreme Grandstanding, Supreme Ostentation, Tempered by War,
            The Traitor, Transcendence
            """
        ),
        # Cluster jewel keystones
        *_titles(
            """
            Disciple of Kitava, Hollow Palm Technique, Kineticism, Lone Messenger,
            Nature's Patience, Secrets of Suffering, Veteran's Awareness
            """
        ),
        # Keyword-only keystones
        "Everlasting Sacrifice",
        "Shepherd of Souls",
        # Charges
        (
            "(?:Endurance|Frenzy|Power), (?:Endurance|Frenzy|Power)(?:|,) (?:and|or) (?:Endurance|Frenzy|Power) Charge(?:|s)",
            "Charge",
        ),
        *(
            _plural(f"{kind} Charge")
            for kind in [
                "Endurance",
                "Frenzy",
                "Power",
                "Brutal",
                "Affliction",
                "Absorption",
                "Spirit",
                "Divine",
                "Void",
                "Siphoning",
                "Fanatic",
                "Inspiration",
                "Blood",
            ]
        ),
        # Status effects
        # Buffs
        "Adrenaline",
        "Arcane Surge",
        ("Fortify|Fortified", "Fortify"),
        *_titles(
            """
            Fortification, Onslaught, Tailwind, Phasing, Elusive, Unholy Might, Soul Eater,
            Shaper's Presence, Maddening Presence, Alchemist's Genius, Igniting Conflux,
            Chilling Conflux, Shocking Conflux, Elemental Conflux, Scorching Conflux,
            Brittle Conflux, Sapping Conflux, Sacrificial Zeal, Rampage, Gale Force,
            Avian's Flight, Avian's Might, Cat's Agility, Cat's Stealth, Glorious Madness,
            Phantasmal Might, Blood Stance, Sand Stance
            """
        ),
        # Debuffs
        ("Blind(?:|ed)", "Blind"),
        ("Maim(?:|ed)", "Maim"),
        ("Hinder(?:|ed)", "Hinder"),
        ("Intimidate(?:|d)", "Intimidate"),
        ("Unnerve(?:|d)", "Unnerve"),
        "Covered in Ash",
        ("Cover Enemies in Ash", "Covered in Ash"),
        "Covered in Frost",
        ("Cover Enemies in Frost", "Covered in Frost"),
        *_titles("Fire Exposure, Cold Exposure, Lightning Exposure, Exposure"),
        ("Taunt(?:|s|ed)", "Taunt"),
        *_titles("Withered, Grasping Vines, Malediction, Debilitate"),
        ("Impale(?:|s|d)", "Impale"),
        "Corrosion",
        "Corrupted Blood",
    ),
    (
        *_titles("Mana Burn, Marked for Death, Malignant Madness, Cinderflame, Hallowing Flame"),
        # Ground effects
        *_titles("Burning Ground, Desecrated Ground, Caustic Ground"),
        ("Spreads Tar", "Tarred Ground"),
        *_titles(
            """
            Chilled Ground, Shocked Ground, Scorched Ground, Brittle Ground, Sapped Ground,
            Consecrated Ground, Profane Ground, Fungal Ground, Smoke Cloud
            """
        ),
        # Stats
        *_titles(
            "Accuracy Rating, Accuracy, Attack Speed, Cast Speed, Critical Strike Chance, Critical Strike Multiplier"
        ),
        _plural("Critical Strike"),
        "Movement Speed",
        ("Leech(?:|ed|ing)", "Leech"),
        ("Recoup(?:|ed)", "Recoup"),
        *_titles("Low Life, Full Life, Low Mana, Full Mana"),
        ("Reservation|Reserve(?:|d)", "Reservation"),
        ("Regeneration|Regenerate(?:|d)", "Regeneration"),
        *(
            _plural(f"{kind} Resistance")
            for kind in ("Chaos", "Cold", "Fire", "Lightning", "Elemental")
        ),
        *_plurals("Resistance, Flask Charge"),
        ("(?<!are |ain | to )Charge(?:|s)(?! Duration)", "Flask Charge"),
        *_titles(
            """
            Character Size, Hits can't be Evaded, Far Shot, Area of Effect,
            Projectile Speed, Action Speed, Culling Strike, Stun Duration, Stun Threshold
            """
        ),
        # Support-gem grants include the gem level and support name in one
        # phrase. Match the whole phrase before the generic Stun term, but
        # leave Stun Duration, Stun Threshold and existing Support names alone.
        "Stun Support",
        "Faster Casting Support",
        ("level \\d+ Stun(?![A-Za-z ])", "Stun Support"),
        ("level \\d+ Faster Casting(?![A-Za-z ])", "Faster Casting Support"),
        ("Stun(?:|s|ned|ning)", "Stun"),
        *_titles(
            "Soul Gain Prevention, Hex Reflection, Physical Damage Reduction, Elemental Damage Reduction, Damage Reduction"
        ),
        ("Item Quantity|Quantity of Items", "IIQ"),
        ("Item Rarity|Rarity of Items", "IIR"),
        *_titles("Cooldown, Rage, Armour Rating, Energy Shield, Evasion Rating, Evasion, Ward"),
        ("Block(?:|ed)", "Block"),
        "Dodge",
        ("Suppress(?:|ed)", "Suppress"),
        "Avoid",
        ("Defence(?:|s)", "Defences"),
        *_plurals("Double Damage, Triple Damage"),
        *_titles(
            "Omniscience, Light Radius, Hexproof, Transfiguration of Body, Transfiguration of Mind, Transfiguration of Soul"
        ),
        # Grouped skills
        # Attribute
        *_gem_tags("Strength Dexterity Intelligence", "{} Gems"),
        # Gem tag
        *_gem_tags("AoE Arcane Attack Aura Blessing Blink Bow Brand Chaining Channelling Chaos"),
    ),
    (
        *_gem_tags(
            "Cold Critical Curse Duration Fire Golem Guard Herald Hex Lightning Link Mark Melee Mine Minion Movement Nova Orb Pact Physical Prismatic Projectile Retaliation Slam Spell Stance Strike Totem Trap Travel"
        ),
        ("Trigger(?:|ed) (?:Skill|Gem)(?:|s)", "Trigger (gem tag)"),
        *_gem_tags("Vaal Warcry"),
        # Damage
        # Base types
        *_titles("Chaos Damage, Cold Damage, Fire Damage, Lightning Damage, Physical Damage"),
        # Mixed and special
        *_titles(
            """
            Attack Damage, Spell Damage, Damage over Time, Melee Damage, Elemental Damage,
            Minion Damage, Area Damage, Projectile Damage, Mine Damage, Trap Damage,
            Totem Damage, Damage
            """
        ),
        # Attributes
        _plural("Attribute"),
        *_titles("Dexterity, Intelligence, Strength"),
        # Item types
        # Armour
        _plural("Body Armour"),
        "Boots",
        "Gloves",
        *_plurals("Helmet, Shield"),
        # Weapon
        *_plurals("Axe, Bow, Claw, Dagger, Fishing Rod, Mace, Sceptre"),
        ("Staff|Staves", "Staff"),
        *_plurals(
            "Sword, Wand, One Handed Melee Weapon, Two Handed Melee Weapon, Melee Weapon, Ranged Weapon, Weapon"
        ),
        # Jewellery
        *_plurals("Amulet, Belt"),
        ("(?<!small |edium |large |ssive )Ring(?:|s)", "Ring"),
        "Jewellery",
        # Flasks
        *_plurals("Life Flask, Mana Flask, Utility Flask, Flask"),
        # Jewels
        *_plurals(
            "Murderous Eye Jewel, Ghastly Eye Jewel, Searching Eye Jewel, Hypnotic Eye Jewel, Abyss Jewel, Jewel"
        ),
        # Scarabs
        *_scarabs("Abyss Ambush Anarchy Bestiary Betrayal Beyond Blight Breach Cartography"),
    ),
    (
        *_scarabs(
            "Delirium Sulphite Divination Domination Essence Expedition Harbinger Harvest Incursion Influencing Kalguuran Legion Ritual Titanic Torment Trarthan Ultimatum"
        ),
        *_plurals("Horned Scarab, Scarab"),
        # Currency items
        "Lifeforce",
        *_of("Remnant", "Corruption"),
        "Dead Man's Sulphur",
        *_plurals(
            "Cartographer's Chisel, Glassblower's Bauble, Gemcutter's Prism, Eldritch Chaos Orb"
        ),
        *_of("Eldritch Orb", "Annulment"),
        *_plurals("Eldritch Exalted Orb, Divine Orb, Exalted Orb, Regal Orb, Chaos Orb"),
        *_of("Orb", "Alteration Scouring"),
        *_plurals("Blessed Orb, Chromatic Orb"),
        *_of("Orb", "Fusing"),
        _plural("Jeweller's Orb"),
        *_of("Orb", "Horizons Binding Unmaking Annulment"),
        *_plurals("Vaal Orb, Instilling Orb, Enkindling Orb"),
        *_of("Orb", "Regret"),
        _plural("Stacked Deck"),
        *(
            _plural(f"{tier} Eldritch {item}")
            for item in ("Ember", "Ichor")
            for tier in ("Lesser", "Greater", "Grand", "Exceptional")
        ),
        ("Basic Currency(?: Item(?:|s))?", "Basic Currency"),
        ("Currency(?: Item(?:|s))?", "Currency"),
        # Other
        *_plurals("Quiver, Tincture"),
        ("Blight(?:|ed) Map(?:|s)", "Blighted Map"),
        *_plurals("Blight-Ravaged Map, Map, Breach Splinter, Breachstone"),
        ("Rogue(?:|'s) Marker(?:|s)", "Rogue's Marker"),
        *_plurals("Contract, Blueprint, Inscribed Ultimatum"),
        ("Maven(?:|'s) Chisel(?:|s)", "Maven's Chisel"),
        *_plurals(
            "Simulacrum Splinter, Delirium Orb, Divine Vessel, Divination Card, Support Gem, Skill Gem"
        ),
        "Improved Offering to the Goddess",
        "Offering to the Goddess",
        _plural("Forbidden Tome"),
        # Ailments
        *_plurals("Elemental Ailment, Cold Ailment, Fire Ailment, Lightning Ailment"),
        _plural("Ailment"),
        ("Bleed(?:|ing)", "Bleeding"),
        "Brittle",
        ("Chill(?:|s|ed)", "Chill"),
        ("Frozen|Freeze(?:|s)", "Freeze"),
        ("Ignite(?:|s|d)", "Ignite"),
        ("Poison(?:|s|ed)", "Poison"),
        ("Sap(?:|ped)", "Sapped"),
        ("Scorch(?:|ed)", "Scorch"),
        ("Shock(?:|s|ed)", "Shock"),
        # Area, content, monsters, masters
        *_plurals("Imprisoned Monster, Monster"),
        ("Boss(?:|es)", "Boss"),
        ("Abyss(?:|es)", "Abyss"),
        _plural("Incursion"),
    ),
    (
        *_titles("Alva, Beyond Demon, Beyond"),
        ("Breach(?:|es)", "Breach"),
        _plural("Blight Encounter"),
        ("Blight(?:|ed)(?= Ches| Mons| Towe| Boss| Enem)", "Blight Encounter"),
        _plural("Beast"),
        "Einhar",
        _plural("Harbinger"),
        "Niko",
        ("(?:Voltaxic )?Sulphite(?: Vein(?:|s))?", "Voltaxic Sulphite"),
        ("Expedition(?: Encounter(?:|s))?", "Expedition"),
        "Jun",
        ("(?:Immortal )?Syndicate", "Immortal Syndicate"),
        ("Legion(?: Encounter(?:|s))?", "Legion"),
        ("Delirium(?: Encounter(?:|s))?", "Delirium"),
        *_plurals("Essence, Ore Deposit, Ritual, Ritual Altar, Rogue Exile"),
        "The Sacred Grove",
        ("Harvest(?:|ed)", "Harvest"),
        *_plurals("Shrine, Smuggler's Cache"),
        ("Ultimatum(?: Encounter(?:|s))?", "Ultimatum"),
        ("Strongbox(?:|es)", "Strongbox"),
        _plural("Tormented Spirit"),
        "Wildwood",
        _plural("Map Crafting Option"),
        ("(?:The )?Maven", "The Maven"),
        ("(?:Eldritch|Searing Exarch|Eater of Worlds) Altar(?:|s)", "Eldritch Altar"),
        ("(?:The )?Searing Exarch", "The Searing Exarch"),
        ("(?:The )?Eater of Worlds", "The Eater of Worlds"),
        *_plurals("Vaal Side Area, Vaal Vessel, Tempest, Labyrinth Trial, Area"),
        # Other game mechanics
        "Experience",
        _plural("Aura"),
        "Herald",
        ("Curse(?:|s|d)", "Curse"),
        ("Hex(?:|es|ed)", "Hex"),
        ("Mark(?:|s|ed)", "Mark"),
        *_plurals("Spell, Attack, Minion, Corpse, Mine, Totem, Trap"),
        ("Warcry|Warcries", "Warcry"),
        _plural("Brand"),
        ("(?:Melee )?Strike(?:|s)", "Strike"),
        "Slam",
        ("Trigger(?:|s|ed)", "Trigger"),
        ("Linked(?= Targ| Play)", "Link skill"),
        "Stance",
        ("Banner(?:|s)(?: Skill(?:|s))?", "Banner"),
        ("Offering(?:|s)(?: Skill(?:|s))?", "Offering"),
        _plural("Projectile"),
        ("Pierce(?:|d)|Piercing", "Pierce"),
        ("Chain(?:|ed|ing)", "Chain"),
        ("Fork(?:|ed|ing)", "Fork"),
        ("Return(?= to you)|Returning(?= Projec)", "Return"),
        ("Shrine Buff(?:|s)", "Shrine"),
        ("Guard(?: Buff(?:|s))?", "Guard skill"),
        ("Dual Wield(?:|ing)", "Dual Wielding"),
        "Unarmed",
        "Unencumbered",
        _plural("Hit"),
        ("Kill(?:|s|ed|ing)", "Kill"),
        *_titles("Lucky, Unlucky, Stationary, Recently, Range, Nearby"),
        ("in your Presence", "In your Presence"),
        ("Shatter(?:|ed)", "Shatter"),
        ("Socket(?:|s|ed)", "Item socket"),
        *_plurals("Skill, Buff"),
        "Duration",
        *_plurals("Implicit Modifier, Modifier"),
        "Corrupted",
        ("Reflect(?:|s|ed)", "Reflect"),
        _plural("Penetrate"),
        *_titles("PvP, Quality, Fractured, Foulborn, Vestigial, Mercenary, Battlemage"),
    ),
    (
        "Arcane Might",
        # Late matching
        "Absolution",
        ("Affliction", "Affliction (skill)"),
        ("(?<!ng in )Ambush", "Ambush"),
        *_titles("Arc, Blight, Dash, Reap, Focus, Focused, Frenzy, Reflection, Armour"),
        ("(?<! to )Charge(?:|s)", "Charge"),
        ("Crush(?:|ed)", "Crushed"),
        *_titles("Life, Mana, Gold"),
    ),
)


def _compile(rules: tuple[Rule, ...]) -> Callable[[str], str]:
    # Probe by initial before trying the ordered captures. A literal stem is
    # enough for regular suffixes. Keep other regexes (e.g. A|B) intact.
    by_initial: dict[str, list[str]] = defaultdict(list)
    patterns: list[str] = []
    titles: list[str] = []
    for rule in rules:
        if isinstance(rule, str):
            pattern, title = re.escape(rule), rule
            initial = re.escape(rule[0])
            stem = pattern
        else:
            pattern, title = rule
            literal = re.fullmatch(r"([A-Za-z][\w '-]+)(?:\(\?:[a-zA-Z| ]+\)[\w '-]*)*", pattern)
            stem = literal[1] if bool(literal) else pattern
            initial = stem[0] if bool(literal) else ""
        by_initial[initial].append(stem[len(initial) :])
        patterns.append(f"({pattern})")
        titles.append(title)

    probe = "|".join(first + "(?:" + "|".join(tails) + ")" for first, tails in by_initial.items())
    terms = "|".join(patterns)
    regex = re.compile(rf"\b(?={probe})(?![^\[]*\]\])(?:{terms})\b", re.IGNORECASE)
    if regex.groups != len(titles):
        raise ValueError("Wiki link rules must use non-capturing groups")

    def replace(match: re.Match[str]) -> str:
        assert match.lastindex is not None  # ruff: ignore[assert] - Each alternative captures its term.
        text = match[0]
        link = titles[match.lastindex - 1].format(text=text)
        return f"[[{text}]]" if link == text else f"[[{link}|{text}]]"

    return partial(regex.sub, replace)


_LINKERS = tuple(_compile(rules) for rules in _PASSES)


@lru_cache(maxsize=8192)
def link_english(text: str) -> str:
    for apply in _LINKERS:
        text = apply(text)
    return text
