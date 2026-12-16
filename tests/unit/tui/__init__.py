"""Terminal interface tests."""


def highlighted(actions):
    option = actions.highlighted_option
    assert option is not None
    return option


def action_label(actions, key=None):
    option = actions.get_option(key) if key else highlighted(actions)
    return option.prompt.label


def rendered_color(screen, line_text, segment_text):
    line = next(line for line in screen._compositor.render_strips() if line_text in line.text)
    segment = next(item for item in line if segment_text in item.text)
    assert segment.style is not None and segment.style.color is not None
    return segment.style.color.get_truecolor().hex


async def toggle_setting(app, pilot, key, presses=1):
    from PyPoE.tui.manage import Manage

    await pilot.press("f2")
    menu = app.screen
    assert isinstance(menu, Manage) and menu.settings
    menu.actions.restore(key)
    for _ in range(presses):
        await pilot.press("enter")
    await pilot.press("end", "enter")
    await pilot.pause()
    assert app.screen is not menu
