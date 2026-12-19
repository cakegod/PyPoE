"""An admin-only merge for the installed PoE2Wiki Module:Mod display loop."""

from PyPoE.wiki.api import Snapshot

TITLE = "Module:Mod"
_SCRIBUNTO_NAMESPACE = 828

# The reader's Cargo columns and legacy domain table stay unchanged. New
# client domain IDs overlap old ones, so a global renumber would mislabel
# every article that has not yet been updated.
_DISPLAY = """        local text = tpl_args[key]
        if type(data.display) == 'function' then
            text = data.display(text)
        end"""
_PATCH = """        local text = tpl_args[key]
        if key == 'domain' and tpl_args.domain_name then
            text = string.format(i18n.data_sheet.domain_fmt, tpl_args.domain_name, text)
        elseif type(data.display) == 'function' then
            text = data.display(text)
        end
        if key == 'required_level' and tpl_args.max_level then
            text = string.format('%s (client maximum %s)', text, tpl_args.max_level)
        end"""


def reader_draft(page: Snapshot) -> str:
    """
    Patch one known block in place. Never replace the surrounding site code.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    if (
        page.title != TITLE
        or page.namespace != _SCRIBUNTO_NAMESPACE
        or page.model != "Scribunto"
        or page.redirect
    ):
        msg = f"{TITLE} needs a direct Scribunto revision."
        raise ValueError(msg)
    text = page.text.replace("\r\n", "\n")
    if _PATCH in text:
        return text
    if text.count(_DISPLAY) != 1 or "tpl_args.domain_name" in text or "tpl_args.max_level" in text:
        msg = f"{TITLE} has a different display loop. Merge the changes manually."
        raise ValueError(msg)
    return text.replace(_DISPLAY, _PATCH)
