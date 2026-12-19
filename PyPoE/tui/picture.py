"""Show one validated client PNG in a review detail."""

from __future__ import annotations

import asyncio
import io
from typing import TYPE_CHECKING, final

from PIL import Image
from rich.text import Text
from textual.widgets import Static
from typing_extensions import override

from PyPoE.tui.calls import require_scheduled
from PyPoE.tui.chrome import semantic_color
from PyPoE.tui.icons import icon_slot
from PyPoE.tui.runner import plain_text
from PyPoE.wiki.artwork import read_image

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from PyPoE.tui.shell import Shell


def _picture(
    folder: Path, row: Mapping[str, object], *, native: bool, height_limit: int
) -> tuple[int, int, io.BytesIO | Text]:
    data = read_image(folder, row)
    with Image.open(io.BytesIO(data)) as image:
        width, height = image.size
        if native:
            return width, height, io.BytesIO(data)
        # Half cells preserve the aspect ratio without a terminal graphics protocol.
        image.thumbnail((42, height_limit))
        rgb = Image.new("RGB", image.size, "#161b23")
        rgba = image.convert("RGBA")
        rgb.paste(rgba, mask=rgba.getchannel("A"))
        result = Text(no_wrap=True)
        for y in range(0, rgb.height, 2):
            if y:
                result = result.append("\n")
            for x in range(rgb.width):
                top_pixel = rgb.getpixel((x, y))
                bottom_pixel = rgb.getpixel((x, min(y + 1, rgb.height - 1)))
                if not isinstance(top_pixel, tuple) or not isinstance(bottom_pixel, tuple):
                    msg = "Pillow returned a non-tuple RGB pixel."
                    raise TypeError(msg)
                top = "#{:02x}{:02x}{:02x}".format(*top_pixel)
                bottom = "#{:02x}{:02x}{:02x}".format(*bottom_pixel)
                result = result.append("▀", f"{top} on {bottom}")
        return width, height, result


@final
class Picture(Static):
    if TYPE_CHECKING:

        @property
        @override
        def app(self) -> Shell: ...

    # Native graphics can clear cells in the last partial Sixel band below
    # the bitmap. Reserve a full row inside each column, also when paired.
    DEFAULT_CSS = """
    Picture { height: auto; padding-bottom: 1; }
    Picture > * { width: auto; height: auto; }
    """

    def __init__(self, folder: Path, row: Mapping[str, object]) -> None:
        super().__init__("Loading image…", markup=False)
        self.folder, self.row = folder, row

    def on_mount(self) -> None:
        require_scheduled(self.run_worker(self.render_png()), "image render")

    async def render_png(self) -> None:
        try:
            widget = self.app.image_widget
            width, height, image = await asyncio.to_thread(
                _picture, self.folder, self.row, native=bool(widget), height_limit=24
            )
            raw_name = self.row["name"]
            if not isinstance(raw_name, str):
                msg = f"Expected text name, got {type(raw_name).__name__}"
                raise TypeError(msg)
            name = plain_text(raw_name)
            wiki = self.row.get("original")
            source, symbol, tint = ("Wiki", "wiki", "run") if wiki else ("Client", "data", "active")
            label = Text.assemble(
                (icon_slot(symbol) + " " + source, f"bold {semantic_color(tint)}"),
                f" · {name}",
                (f" · {width} x {height}", semantic_color("secondary")),
            )
            if widget:
                if not isinstance(image, io.BytesIO):
                    msg = f"Expected native image, got {type(image).__name__}"
                    raise TypeError(msg)
                self.update("")
                picture = widget(image)
                # The worker may finish before the first layout pass. Reading
                # self.size then would fix the preview at one column forever.
                cell_height = self.app.sixel_height or self.app.cell_height
                columns = max(
                    1,
                    min(
                        42,
                        round(width / self.app.cell_pixels),
                        round(12 * cell_height * width / height / self.app.cell_pixels),
                    ),
                )
                picture.styles.width = columns
                picture.styles.max_width = "100%"
                picture.styles.height = max(
                    1, round(columns * self.app.cell_pixels * height / width / cell_height)
                )
                await self.mount(Static(label, markup=False), picture)
            else:
                if not isinstance(image, Text):
                    msg = f"Expected text image, got {type(image).__name__}"
                    raise TypeError(msg)
                self.update(Text.assemble(label, "\n", image))
        except (OSError, ValueError, KeyError, TypeError, Image.DecompressionBombError) as exc:
            self.update(plain_text(f"Preview unavailable · {exc}"))
