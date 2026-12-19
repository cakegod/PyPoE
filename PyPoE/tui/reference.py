"""Read-only views of the same command tree that handles --help."""

from typing import final

from textual.content import Content
from typing_extensions import override

from PyPoE.cli.commands import command_tree
from PyPoE.tui.apptypes import app_of
from PyPoE.tui.calls import require_scheduled
from PyPoE.tui.choices import Choices
from PyPoE.tui.chrome import NavigationLabel, command_kind, navigation_label
from PyPoE.tui.readout import Readout


@final
class CLIReference(Choices):
    route_filter: str
    heading = "CLI reference"
    kind = "reference"
    prompt = "Filter by command or purpose"
    help_text = "Choose a command to read its terminal help. Nothing here runs a command. Global options apply to all commands."

    def __init__(self) -> None:
        super().__init__()
        root = command_tree(color=False)
        self.commands = {"pypoe": root}
        self.rows = [("pypoe", "Global options", "Options shared by all commands")]
        for command, summary in root.command_index():
            route = command.prog.removeprefix("pypoe ")
            self.commands[route] = command
            self.rows.append((route, route, summary))
        self.summaries = {key: summary for key, _, summary in self.rows}
        self.column = max(len(label) for _, label, _ in self.rows) + 2
        self.route_filter = ""

    @override
    def choice_label(self, key: str, label: str) -> NavigationLabel:
        kind = command_kind(key.split(maxsplit=1)[0])
        title = navigation_label(kind, label.ljust(self.column))
        return NavigationLabel(
            Content.assemble(title.badge, " ", title.text),
            Content.styled(self.summaries[key], app_of(self).current_theme.secondary or ""),
        )

    @override
    def matches(self, label: str, aliases: str) -> bool:
        if self.route_filter in self.commands:
            return label == self.route_filter
        return all(word in f"{label} {aliases}".casefold() for word in self.route_filter.split())

    @override
    def refresh_choices(self) -> None:
        # Accept a pasted help route without interpreting any arguments.
        words = self.search.value.casefold().split()
        if words[:1] == ["pypoe"]:
            words = words[1:]
        if words[:1] == ["help"]:
            words = words[1:]
        if words[-1:] in (["--help"], ["-h"]):
            words = words[:-1]
        self.route_filter = " ".join(words)
        self.render_choices(self.rows)

    @override
    def enter_verb(self, key: str) -> str:
        return "View help"

    @override
    def choose(self, key: str) -> None:
        command = self.commands[key]
        require_scheduled(
            app_of(self).push_screen(
                Readout(self.heading, command.format_help().rstrip(), kind=self.kind)
            ),
            "screen change",
        )
