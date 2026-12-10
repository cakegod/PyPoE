"""Row selection shared by the same kinds of wiki builders across games."""

import re

from PyPoE.cli.console import console


class AreaSelection:
    def by_rowid(self, parsed_args):
        return self.export(
            parsed_args,
            self.rr[self._WORLDAREAS_FILE_NAME][parsed_args.start : parsed_args.end],
        )

    def by_id(self, parsed_args):
        return self.export(
            parsed_args,
            self._area_column_index_filter(column_id="Id", arg_list=parsed_args.id),
        )

    def by_name(self, parsed_args):
        return self.export(
            parsed_args,
            self._area_column_index_filter(column_id="Name", arg_list=parsed_args.name),
        )

    def by_filter(self, parsed_args):
        re_id = re.compile(parsed_args.re_id) if parsed_args.re_id else None

        areas = []
        for row in self.rr[self._WORLDAREAS_FILE_NAME]:
            if re_id:
                if not re_id.match(row["Id"]):
                    continue
            areas.append(row)

        return self.export(parsed_args, areas)


class MonsterSelection:
    def by_rowid(self, parsed_args):
        return self.export(
            parsed_args,
            self.rr["MonsterVarieties.dat64"][parsed_args.start : parsed_args.end],
        )

    def by_id(self, parsed_args):
        return self.export(
            parsed_args,
            self._area_column_index_filter(column_id="Id", arg_list=parsed_args.monster_id),
        )

    def by_name(self, parsed_args):
        return self.export(
            parsed_args,
            self._area_column_index_filter(column_id="Name", arg_list=parsed_args.monster_name),
        )

    def by_filter(self, parsed_args):
        re_id = re.compile(parsed_args.re_id) if parsed_args.re_id else None

        out = []
        for row in self.rr["MonsterVarieties.dat64"]:
            if re_id:
                if not re_id.match(row["Id"]):
                    continue
            out.append(row)

        return self.export(parsed_args, out)


def normalize(id):
    if id < 0 or id > 2**16:
        raise ValueError(f"id {id} not normal")
    return id


def index_passive_graph(file_system, psg_filename, graph_class):
    psg = graph_class()
    psg.read(
        file_path_or_raw=file_system.get_file(psg_filename),
    )
    node_index = {}
    for group in psg.groups:
        for node in group.nodes:
            node_index[normalize(node.passive_skill)] = node
    # Connections are one-way, make them two way
    for psg_id, node in node_index.items():
        for other_psg in node.connections:
            if other_psg in node_index:
                if psg_id not in node_index[other_psg].connections:
                    node_index[normalize(other_psg)].connections.append(psg_id)
            else:
                console(f"Missing connection {other_psg} for {psg_id}")
    return node_index


class PassiveSelection:
    def _apply_filter(self, parsed_args, passives):
        if parsed_args.re_id:
            parsed_args.re_id = re.compile(parsed_args.re_id, flags=re.UNICODE)
        else:
            return passives

        new = []

        for passive in passives:
            if parsed_args.re_id and not parsed_args.re_id.match(passive["Id"]):
                continue

            new.append(passive)

        return new

    def by_rowid(self, parsed_args):
        return self.export(
            parsed_args,
            self.rr[self._PASSIVES_FILE_NAME][parsed_args.start : parsed_args.end],
        )

    def by_id(self, parsed_args):
        return self.export(
            parsed_args,
            self._passive_column_index_filter(
                dat_file_name=self._PASSIVES_FILE_NAME, column_id="Id", arg_list=parsed_args.id
            ),
        )

    def by_name(self, parsed_args):
        return self.export(
            parsed_args,
            self._passive_column_index_filter(
                dat_file_name=self._PASSIVES_FILE_NAME, column_id="Name", arg_list=parsed_args.name
            ),
        )


class ItemSelection:
    def by_rowid(self, parsed_args):
        return self._export(
            parsed_args,
            self.rr["BaseItemTypes.dat64"][parsed_args.start : parsed_args.end],
        )

    def by_filter(self, parsed_args):
        if parsed_args.re_name:
            parsed_args.re_name = re.compile(parsed_args.re_name, flags=re.UNICODE)
        if parsed_args.re_id:
            parsed_args.re_id = re.compile(parsed_args.re_id, flags=re.UNICODE)

        items = []
        for item in self.rr["BaseItemTypes.dat64"]:
            if parsed_args.re_name and not parsed_args.re_name.match(item["Name"]):
                continue
            if parsed_args.re_id and not parsed_args.re_id.match(item["Id"]):
                continue
            items.append(item)

        class_ids = self._parse_class_filter(parsed_args)
        if class_ids:
            items = [item for item in items if item["ItemClassesKey"]["Id"] in class_ids]

        return self._export(parsed_args, items)

    def _parse_class_filter(self, parsed_args):
        if parsed_args.item_class_id:
            return [
                self.rr["ItemClasses.dat64"].index["Id"][cls]["Id"]
                for cls in parsed_args.item_class_id
            ]
        elif parsed_args.item_class:
            self.rr["ItemClasses.dat64"].build_index("Name")
            return [
                self.rr["ItemClasses.dat64"].index["Name"][cls][0]["Id"]
                for cls in parsed_args.item_class
            ]
        else:
            return []

    def _print_item_rowid(self, export_row_count, base_item_type):
        # If we're printing less than 100 rows, print every rowid
        if export_row_count <= 100:
            print_granularity = 1
        else:
            print_granularity = 500

        if (self.num_processed == 0) or self.num_processed % print_granularity == 0:
            console(f"Processing item with rowid {base_item_type.rowid}: {base_item_type['Name']}")
        self.num_processed = self.num_processed + 1
        return


def _simple_conflict_factory(data):
    def _conflict_handler(self, infobox, base_item_type):
        appendix = data.get(base_item_type["Id"])
        if appendix is None:
            return base_item_type["Name"]
        else:
            return base_item_type["Name"] + appendix

    return _conflict_handler


class ModSelection:
    def by_rowid(self, parsed_args):
        return self._export(
            parsed_args,
            self.rr[self._MODS_FILE_NAME][parsed_args.start : parsed_args.end],
        )

    def by_id(self, parsed_args):
        return self._export(
            parsed_args, self._mod_column_index_filter(column_id="Id", arg_list=parsed_args.id)
        )

    def by_name(self, parsed_args):
        return self._export(
            parsed_args, self._mod_column_index_filter(column_id="Name", arg_list=parsed_args.name)
        )


class SkillSelection:
    def by_id(self, parsed_args):
        return self.export(
            parsed_args,
            self._column_index_filter(
                dat_file_name="GrantedEffects.dat64",
                column_id="Id",
                arg_list=parsed_args.skill_id,
            ),
        )

    def by_rowid(self, parsed_args):
        return self.export(
            parsed_args,
            self.rr["GrantedEffects.dat64"][parsed_args.start : parsed_args.end],
        )

    def by_name(self, parsed_args):
        return self.export(
            parsed_args,
            self._effects_from_named_skills(
                self._column_index_filter(
                    dat_file_name="ActiveSkills.dat64",
                    column_id="DisplayedName",
                    arg_list=parsed_args.name,
                )
                if parsed_args.name
                else self.rr["ActiveSkills.dat64"]
            ),
        )
