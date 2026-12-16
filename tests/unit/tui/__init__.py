"""Terminal interface tests."""


def highlighted(actions):
    option = actions.highlighted_option
    assert option is not None
    return option


def action_label(actions, key=None):
    option = actions.get_option(key) if key else highlighted(actions)
    return option.prompt.label
