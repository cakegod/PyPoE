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


async def pick_setting(app, pilot, key, value):
    from PyPoE.tui.manage import Manage

    menu = app.screen
    assert isinstance(menu, Manage) and menu.settings
    menu.actions.restore(key)
    await pilot.press("enter")
    await pilot.pause()
    picker = app.screen
    ids = [option.id for option in picker.actions.options]
    picker.actions.highlighted = ids.index(value)
    await pilot.press("enter")
    await pilot.pause()
    assert app.screen is menu
    return menu


async def toggle_setting(app, pilot, key, presses=1):
    from PyPoE.tui.manage import Manage

    await pilot.press("f2")
    await pilot.pause()
    menu = app.screen
    assert isinstance(menu, Manage) and menu.settings
    menu.actions.restore(key)
    await pilot.press("enter")
    await pilot.pause()
    picker = app.screen
    count = len(picker.actions.options)
    current = picker.actions.highlighted or 0
    picker.actions.highlighted = (current + presses) % count
    await pilot.press("enter")
    await pilot.pause()
    await pilot.press("end", "enter")
    await pilot.pause()
    assert app.screen is not menu


def review_metadata(root):
    from PyPoE.wiki.sites import POE2

    return {
        "site": POE2.api,
        "game": 2,
        "bundle_index_sha256": "a" * 64,
        "language": "English",
        "create": False,
        "data_dir": str(root),
    }


def approved_request(preview, **overrides):
    import json

    from PyPoE.cli.contract import release_publish
    from PyPoE.wiki.release.approval import approve
    from PyPoE.wiki.release.review import Review

    folder = preview.directory
    folder.mkdir(parents=True)
    metadata = {
        **review_metadata(preview.data_dir),
        "run_id": folder.name,
        "mode": "preview",
        "build": preview.patch,
        "topics": ["areas"],
        "counts": {},
        "completed": True,
    }
    preview.report.write_text(json.dumps(metadata))
    (folder / "todos.jsonl").touch()
    (folder / "plan.jsonl").write_text(
        json.dumps(
            {
                "topic": "areas",
                "title": "Town",
                "identity": "Town",
                "page_id": 42,
                "revision": 7,
                "before": "a",
                "after": "b",
                **overrides,
            }
        )
        + "\n"
    )
    review = Review.read(folder)
    approval = approve(review, review.changes)
    return release_publish(
        preview, approval=approval.path, digest=approval.digest, limit=approval.limit, create=False
    )
