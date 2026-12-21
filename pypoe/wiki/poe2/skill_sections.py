"""Stat section rendering for PoE 2 skills."""

from typing import TYPE_CHECKING, Unpack

from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2 import parser
from pypoe.wiki.poe2.skill_model import (
    CONTEXT_SUFFIX,
    DURATION,
    ActionIndexes,
    ActionSkill,
    GrantedRule,
    SectionContext,
    SectionOptions,
    StatSectionRequest,
    display_sections,
)
from pypoe.wiki.poe2.skill_properties import section_attack_damage, section_critical_chance
from pypoe.wiki.poe2.skill_render_base import SkillRenderBase
from pypoe.wiki.poe2.skill_stats import (
    MAX_LEVEL,
    Row,
    bool_field,
    hidden_stat_set,
    int_field,
    level_values,
    lookup_rows,
    projected_level_keys,
    record_field,
    record_list_field,
    record_slots_field,
    section_values,
    text_field,
    value_list,
)
from pypoe.wiki.skill_progression import level_axis

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from pypoe.game.formats.translations import StatNumber, TranslationFile
    from pypoe.wiki.poe2.skill_model import SectionOptionKeys


class SkillSectionMixin(SkillRenderBase):
    """Build primary, granted-effect and action stat sections."""

    def stat_sections(
        self,
        effect: Row,
        gem_effect: Row | None,
        translation: TranslationFile,
        levels: Sequence[Row],
        primary_text: str,
        **options: Unpack[SectionOptionKeys],
    ) -> list[tuple[str, str, bool]]:
        ctx = SectionContext(
            effect,
            gem_effect,
            translation,
            levels,
            primary_text,
            SectionOptions(**options),
        )
        return self._stat_sections_run(ctx)

    def _stat_sections_run(self, ctx: SectionContext) -> list[tuple[str, str, bool]]:
        self._stat_initialize(ctx)
        if not self._stat_needs_sections(ctx):
            return self._stat_flat(ctx)
        if not self._stat_levels(ctx):
            return self._stat_flat(ctx)
        sections = self._stat_primary_sections(ctx)
        groups = [sections]
        groups.extend(self._stat_granted_group(ctx, granted) for granted in ctx.additional_effects)
        ordered = display_sections(groups, self._stat_display_order(ctx))
        self._stat_action_sections(ctx, ordered)
        return self._stat_finish(ctx, ordered)

    @staticmethod
    def _stat_initialize(ctx: SectionContext) -> None:
        ctx.additional_effects = (
            record_slots_field(ctx.gem_effect, "AdditionalGrantedEffects")
            if bool(ctx.gem_effect)
            else []
        )
        ctx.additional_stat_sets = record_slots_field(ctx.effect, "AdditionalStatSets")
        ctx.cleric_skill = (
            bool(ctx.options.gem_title) and game_id(ctx.effect) == "SummonSkeletalClericsPlayer"
        )

    @staticmethod
    def _stat_needs_sections(ctx: SectionContext) -> bool:
        return bool(
            ctx.additional_stat_sets
            or ctx.additional_effects
            or ctx.options.commands
            or ctx.cleric_skill
        )

    @staticmethod
    def _stat_flat(ctx: SectionContext) -> list[tuple[str, str, bool]]:
        return [("", ctx.primary_text, False)] if bool(ctx.primary_text) else []

    def _stat_levels(self, ctx: SectionContext) -> bool:
        ctx.index = self._index_for("GrantedEffectStatSetsPerLevel.dat64", "StatSet")
        evidence = ctx.options.evidence
        ctx.source_text = evidence.text if evidence is not None else None
        gem_levels: list[int] = []
        for row in ctx.levels:
            level = int_field(row, "GemLevel")
            if level is None:
                raise TypeError("Expected integer in 'GemLevel'")
            gem_levels.append(level)
        ctx.gem_levels = gem_levels
        return bool(gem_levels)

    @staticmethod
    def _stat_label(ctx: SectionContext, stat_set: Row, default: str) -> str:
        label = record_field(stat_set, "Label")
        text = text_field(label, "Text") if label is not None else ""
        if not bool(text):
            return default
        # A local label such as "Pulse" can belong to both the attack and
        # spell. Keep the client's context token for section_label to localize.
        if bool(
            bool(ctx.options.gem_title)
            and not bool(CONTEXT_SUFFIX.search(text))
            and (context := CONTEXT_SUFFIX.search(default))
        ):
            return f"{text} {context[0]}"
        return text

    @staticmethod
    def _stat_local_rows(
        ctx: SectionContext, stat_set: Row, axis: Sequence[int] | None = None
    ) -> list[Row | None]:
        target = ctx.gem_levels if axis is None else axis
        rows = level_axis(lookup_rows(ctx.index, stat_set), "GemLevel")
        evidence = ctx.options.evidence
        if evidence is not None:
            evidence.check(stat_set, rows, target)
        return [rows.get(level) for level in target]

    @staticmethod
    def _stat_section_tags(ctx: SectionContext, request: StatSectionRequest) -> None:
        tags, values = section_values(request.stat_set, request.rows, request.inherited)
        inherited_only_duration = DURATION in values and DURATION not in tags
        attack = bool_field(request.stat_set, "UseSetAttackMulti", default=False)
        if attack:
            # Unlike companion stats, inherited weapon damage and projectile
            # counts are visible properties of an independent attack hit.
            tags.extend(
                key
                for key in values
                if key not in tags
                and (
                    key.startswith(("main_hand_weapon_minimum_", "main_hand_weapon_maximum_"))
                    or key
                    in {
                        "base_number_of_projectiles",
                        "display_skill_hits_with_both_weapons_when_dual_wielding",
                        "active_skill_damage_+%_final_while_dual_wielding",
                        "active_skill_attack_speed_+%_final_while_dual_wielding",
                        "attack_speed_modifiers_apply_to_over_time_cost",
                    }
                )
            )
        # A second spell hit inherits damage and other visible effects
        # unless the child explicitly ignores them (filtered in section_values).
        if any(k.startswith("spell_minimum_base_") for k in request.inherited[0]):
            tags.extend(k for k in values if k not in tags)
        # Some effects store duration on the parent, but define its
        # meaning only in a numbered child dictionary (Vine Arrow).
        inherited_duration = (
            request.primary_child
            and request.tf is not ctx.translation
            and not ctx.translation.describes(DURATION)
            and request.tf.describes(DURATION)
            and inherited_only_duration
            and all(row.get(DURATION) == values[DURATION] for row in request.inherited)
        )
        if inherited_duration and DURATION not in tags:
            tags.append(DURATION)
        request.tags = tags
        request.values = values
        request.attack = attack
        request.inherited_duration = inherited_duration
        request.duration_translated = False

    def _stat_section_lines(self, request: StatSectionRequest) -> list[str]:
        translated = request.tf.get_translation(request.tags, request.values, lang=self.lang)
        lines = [
            line
            for _, line in sorted((m.translation.tf_index, m.text) for m in translated.matches)
            if bool(line)
        ]
        if (
            self.lang == "English"
            and "base_number_of_projectiles" in request.tags
            and request.values.get("base_number_of_projectiles") == 1
        ):
            lines.append("Fires 1 [Projectile]")
        request.duration_translated = request.inherited_duration and any(
            m.translation.ids == [DURATION] and bool(m.text) and bool(m.string) and m.string.slots
            for m in translated.matches
        )
        self._stat_prepend_hit_lines(request, lines)
        return lines

    def _stat_prepend_hit_lines(self, request: StatSectionRequest, lines: list[str]) -> None:
        if not bool(request.rows) or not (bool(request.attack or request.parent_rows)):
            return
        first_row, last_row = request.rows[0], request.rows[-1]
        if first_row is None or last_row is None:
            return
        try:
            strings = self._index_for("ClientStrings.dat64", "Id")
        except KeyError, FileNotFoundError:
            return
        # UseSetAttackMulti governs inheritance. Independent hits can
        # also carry an explicit BaseMultiplier without setting it.
        if bool(
            (
                bool(
                    request.attack
                    or bool(first_row.get("BaseMultiplier"))
                    or last_row.get("BaseMultiplier")
                )
            )
            and (damage := section_attack_damage(first_row, last_row, strings))
        ):
            lines.insert(0, damage)
        if bool(
            bool(request.parent_rows)
            and (crit := section_critical_chance(request.rows, request.parent_rows, strings))
        ):
            lines.insert(0, crit)

    def _stat_section(
        self, ctx: SectionContext, request: StatSectionRequest
    ) -> tuple[str, str] | None:
        self._stat_section_tags(ctx, request)
        lines = self._stat_section_lines(request)
        lines = [*request.lead, *lines]
        text = parser.process_keywords(self._format_lines(lines)) if bool(lines) else ""
        if (
            ctx.source_text is not None
            and bool(request.rows)
            and all(row is not None for row in request.rows)
        ):
            ctx.source_text[game_id(request.stat_set)] = text
        if not bool(text):
            return None
        if request.duration_translated:
            ctx.duration_sections.add(text)
        return self._stat_label(ctx, request.stat_set, request.default_label), text

    def _stat_primary_label(self, ctx: SectionContext, primary_set: Row) -> str:
        active = record_field(ctx.effect, "ActiveSkill") if ctx.options.meta_tooltip else None
        default = text_field(active, "DisplayedName") if bool(active) else ctx.options.gem_title
        if (
            bool(ctx.options.gem_title)
            and bool_field(ctx.effect, "IsSupport")
            and self.lang == "English"
        ):
            default = "Support"
        return self._stat_label(ctx, primary_set, default)

    def _stat_primary_sections(self, ctx: SectionContext) -> list[tuple[str, str, bool]]:
        primary_set = record_field(ctx.effect, "StatSet")
        if primary_set is None:
            raise ValueError(f"{game_id(ctx.effect)}: missing stat set")
        primary_label = self._stat_primary_label(ctx, primary_set)
        if ctx.source_text is not None:
            ctx.source_text[game_id(primary_set)] = ctx.primary_text
        sections = [(primary_label, ctx.primary_text, False)] if bool(ctx.primary_text) else []
        inherited = level_values(primary_set, ctx.levels)
        ctx.seen = {game_id(primary_set)}
        self._stat_child_sections(ctx, sections, inherited)
        return sections

    def _stat_child_sections(
        self,
        ctx: SectionContext,
        sections: list[tuple[str, str, bool]],
        inherited: Sequence[Mapping[str, StatNumber]],
    ) -> None:
        translation_path = ctx.options.translation_path
        for index_number, extra in enumerate(ctx.additional_stat_sets, 1):
            if extra is None or hidden_stat_set(extra) or game_id(extra) in ctx.seen:
                continue
            ctx.seen.add(game_id(extra))
            local_tf = self._section_translation(translation_path, index_number, ctx.translation)
            request = StatSectionRequest(
                extra,
                self._stat_local_rows(ctx, extra),
                inherited,
                local_tf,
                "",
                parent_rows=ctx.levels,
                primary_child=True,
            )
            result = self._stat_section(ctx, request)
            if result is None:
                continue
            # An unnamed child can repeat a shared property verbatim
            # (Forge of the Molten One). Keep every named or distinct hit.
            if (
                bool(ctx.options.gem_title)
                and not bool(result[0])
                and result[1] in ctx.primary_text.split("<br>")
            ):
                continue
            sections.append((*result, False))

    @staticmethod
    def _stat_granted_default(ctx: SectionContext, active: Row | None, *, is_support: bool) -> str:
        default_label = (
            "Support" if is_support else text_field(active, "DisplayedName") if bool(active) else ""
        )
        gem_title = ctx.options.gem_title
        # Frozen Vortex's secondary skill still carries an internal prefix.
        # Only reuse a name corroborated by the public gem variant itself.
        if bool(gem_title) and default_label == f"[DNT-UNUSED] {gem_title}":
            default_label = gem_title
        return default_label

    def _stat_granted_setup(self, ctx: SectionContext, granted: Row) -> GrantedRule | None:
        parent = record_field(granted, "StatSet")
        if parent is None:
            return None
        active = record_field(granted, "ActiveSkill")
        tf = self.tc[text_field(active, "StatDescription")] if bool(active) else ctx.translation
        is_support = ctx.options.meta_tooltip and bool_field(granted, "IsSupport")
        if is_support:
            tf = self.tc["meta_gem_stat_descriptions.csd"]
        default_label = self._stat_granted_default(ctx, active, is_support=is_support)
        return GrantedRule(parent, active, tf, is_support, default_label)

    @staticmethod
    def _stat_effect_axis(ctx: SectionContext, granted: Row, rule: GrantedRule) -> list[int]:
        axis = ctx.gem_levels
        # A support itself has one level, but its triggered active skill
        # may scale with the supported gem. Never extend fixed skills.
        if (
            bool(rule.active)
            and not bool_field(granted, "IsSupport")
            and bool_field(ctx.effect, "IsSupport")
        ):
            available = level_axis(lookup_rows(ctx.index, rule.parent), "GemLevel")
            own = projected_level_keys(available)
            evidence = ctx.options.evidence
            if bool(evidence is not None and own):
                # Check before a missing key truncates the copied progression.
                last = max(key for key in available if 1 <= key <= MAX_LEVEL)
                evidence.check(rule.parent, available, range(1, last + 1))
            if len(own) > 1:
                axis = own
        return axis

    def _stat_effect_lead(
        self,
        ctx: SectionContext,
        rule: GrantedRule,
        granted: Row,
        parent_rows: Sequence[Row | None],
        *,
        axis_changed: bool,
    ) -> list[str]:
        if rule.is_support:
            return self._additional_properties(granted, parent_rows, axis_changed)
        if (
            not bool(rule.active)
            or bool_field(granted, "IsSupport")
            or granted in (ctx.options.commands or {})
        ):
            return []
        main = record_field(ctx.effect, "ActiveSkill")
        lead = self._additional_properties(granted, parent_rows, axis_changed, main)
        description = text_field(rule.active, "Description")
        main_description = text_field(main, "Description") if bool(main) else ""
        if (
            bool(description)
            and (not bool(main) or description != main_description)
            and not description.startswith("[DNT")
        ):
            lead.append(description)
        return lead

    def _stat_granted_group(
        self, ctx: SectionContext, granted: Row | None
    ) -> list[tuple[str, str, bool]]:
        if granted is None:
            return []
        rule = self._stat_granted_setup(ctx, granted)
        if rule is None:
            return []
        axis = self._stat_effect_axis(ctx, granted, rule)
        parent_rows = self._stat_local_rows(ctx, rule.parent, axis)
        lead = self._stat_effect_lead(
            ctx, rule, granted, parent_rows, axis_changed=axis != ctx.gem_levels
        )
        extra_sets = record_slots_field(granted, "AdditionalStatSets")
        group: list[tuple[str, str, bool]] = []
        inherited: list[dict[str, StatNumber]] = []
        for index_number, stat_set in enumerate((rule.parent, *extra_sets)):
            if stat_set is None or hidden_stat_set(stat_set) or game_id(stat_set) in ctx.seen:
                continue
            ctx.seen.add(game_id(stat_set))
            primary = index_number == 0
            if not primary and not bool(inherited):
                inherited = level_values(rule.parent, parent_rows)
            path = (
                text_field(rule.active, "StatDescription")
                if (bool(rule.active) and not rule.is_support)
                else None
            )
            request = StatSectionRequest(
                stat_set,
                parent_rows if primary else self._stat_local_rows(ctx, stat_set, axis),
                [{} for _ in axis] if primary else inherited,
                self._section_translation(path, index_number, rule.tf),
                rule.default_label,
                lead if primary else (),
                () if primary else parent_rows,
            )
            result = self._stat_section(ctx, request)
            if bool(result):
                group.append((*result, rule.is_support))
        return group

    @staticmethod
    def _stat_display_order(ctx: SectionContext) -> list[int]:
        if not (bool(bool(ctx.options.gem_title) and ctx.gem_effect)):
            return []
        return [
            value
            for value in value_list(ctx.gem_effect, "GrantedEffectDisplayOrder")
            if isinstance(value, int) and not isinstance(value, bool)
        ]

    def _stat_actions(self, ctx: SectionContext) -> list[tuple[Row | None, Row]]:
        actions: list[tuple[Row | None, Row]] = list((ctx.options.commands or {}).items())
        # Skeletal Cleric acts autonomously. Its two skills belong to the
        # summoned monster, not to the player's command list.
        if ctx.cleric_skill:
            monsters = self._index_for("MonsterVarieties.dat64", "Id")
            cleric = monsters.get(
                "Metadata/Monsters/Skeletons/PlayerSummoned/SkeletonClericPlayerSummoned_"
            )
            if bool(cleric):
                abilities = {
                    str(game_id(e)): e
                    for e in record_list_field(cleric.only(), "GrantedEffects")
                    if bool(e)
                }
                actions.extend(
                    (None, abilities[name])
                    for name in ("ResurrectSkeletonClericMinion", "HealSkeletonClericMinion")
                    if name in abilities
                )
        return actions

    def _stat_action_sections(
        self, ctx: SectionContext, sections: list[tuple[str, str, bool]]
    ) -> None:
        actions = self._stat_actions(ctx)
        if not bool(actions):
            return
        indexes = ActionIndexes(
            self._index_for("ClientStrings.dat64", "Id"),
            self._index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect"),
        )
        for command, action in actions:
            self._stat_action_cost(ctx, sections, command, indexes)
            self._stat_action_skill(
                ctx, sections, action, indexes, standalone=command == ctx.effect
            )

    def _stat_action_cost(
        self,
        ctx: SectionContext,
        sections: list[tuple[str, str, bool]],
        command: Row | None,
        indexes: ActionIndexes,
    ) -> None:
        if not bool(command) or command == ctx.effect:
            return
        owner = record_field(command, "StatSet")
        if owner is None:
            return
        command_rows = [row for row in self._stat_local_rows(ctx, owner) if row is not None]
        cost = self._effect_properties(
            command,
            lookup_rows(indexes.timing, command),
            command_rows,
            indexes.strings,
            command=True,
        )
        if not bool(cost):
            return
        label = self._stat_label(ctx, owner, "")
        text = parser.process_keywords(self._format_lines(cost))
        if bool(sections) and bool(label) and sections[-1][0] == label:
            sections[-1] = (label, text + "<br>" + sections[-1][1], False)
        else:
            sections.append((label, text, False))

    def _stat_action_skill(
        self,
        ctx: SectionContext,
        sections: list[tuple[str, str, bool]],
        action: Row,
        indexes: ActionIndexes,
        *,
        standalone: bool,
    ) -> None:
        active = record_field(action, "ActiveSkill")
        if active is None:
            return
        path = text_field(active, "StatDescription")
        tf = self.tc[path]
        parent = record_field(action, "StatSet")
        if parent is None:
            return
        parent_axis = level_axis(lookup_rows(ctx.index, parent), "GemLevel")
        state = ActionSkill(action, active, parent, parent_axis, tf, path, indexes, standalone)
        self._stat_action_sets(ctx, sections, state)

    def _stat_action_sets(
        self,
        ctx: SectionContext,
        sections: list[tuple[str, str, bool]],
        state: ActionSkill,
    ) -> None:
        action_sets = record_slots_field(state.action, "AdditionalStatSets")
        for number, owner in enumerate((state.parent, *action_sets)):
            self._stat_action_owner(ctx, sections, state, owner, number)

    def _stat_action_owner(
        self,
        ctx: SectionContext,
        sections: list[tuple[str, str, bool]],
        state: ActionSkill,
        owner: Row | None,
        number: int,
    ) -> None:
        if owner is None or hidden_stat_set(owner):
            return
        axis = level_axis(lookup_rows(ctx.index, owner), "GemLevel")
        keys = sorted(key for key in axis if 1 <= key <= MAX_LEVEL)
        if not bool(keys):
            return
        if ctx.gem_levels[0] in keys:
            keys = [key for key in keys if key >= ctx.gem_levels[0]]
        evidence = ctx.options.evidence
        if evidence is not None:
            # A minion action can have its own fixed level. Only
            # infer missing keys between its visible endpoints.
            evidence.check(owner, axis, range(keys[0], keys[-1] + 1))
        rows = [axis[key] for key in keys]
        action_lead = self._stat_action_lead(state, number, rows)
        action_base: list[dict[str, StatNumber]] = (
            level_values(state.parent, [state.parent_axis.get(key) for key in keys])
            if bool(number)
            else [{} for _ in keys]
        )
        local_tf = self._section_translation(state.path, number, state.tf)
        result = self._stat_section(
            ctx,
            StatSectionRequest(
                owner,
                rows,
                action_base,
                local_tf,
                text_field(state.active, "DisplayedName"),
                action_lead,
            ),
        )
        if bool(result):
            sections.append((*result, False))

    def _stat_action_lead(
        self,
        state: ActionSkill,
        number: int,
        rows: Sequence[Row],
    ) -> list[str]:
        if bool(number):
            return []
        lead: list[str] = []
        if not state.standalone:
            description = text_field(state.active, "Description")
            if bool(description):
                lead.append(description)
        lead.extend(
            self._effect_properties(
                state.action,
                lookup_rows(state.indexes.timing, state.action),
                rows,
                state.indexes.strings,
            )
        )
        if bool(self.lang == "English" and (speed := self.projectile_speed(state.action))):
            lead.append(f"Projectile Speed: {speed} metres per second")
        return lead

    @staticmethod
    def _stat_finish(
        ctx: SectionContext, sections: list[tuple[str, str, bool]]
    ) -> list[tuple[str, str, bool]]:
        evidence = ctx.options.evidence
        if evidence is not None and any(text in ctx.duration_sections for _, text, _ in sections):
            evidence.untranslated.discard(DURATION)
        if (
            bool(ctx.options.gem_title)
            and len(sections) > 1
            and not any(label for label, _, _ in sections)
        ):
            # Some effects (e.g. Void Illusion) are unnamed pieces of one skill.
            return [
                (
                    ctx.options.gem_title,
                    "<br>".join(text for _, text, _ in sections),
                    False,
                )
            ]
        if len(sections) == 1 and sections[0][1] == ctx.primary_text:
            return [("", ctx.primary_text, False)]
        return sections
