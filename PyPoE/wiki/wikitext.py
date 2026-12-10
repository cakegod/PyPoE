"""Wikitext and field operations common to both wiki exporters."""

import re
from collections import OrderedDict
from functools import partial

from PyPoE.game.formats.dat import DatRecord, IndexResult


def find_template(wikitext, template_name):
    """
    Finds a template within wikitext and parses the arguments.

    Parameters
    ----------
    wikitext: string
        wiktext
    template_name: string
        Name of the template to find

    Returns
    -------
    dict[str, object]
        returns a dictionary containing 3 keys:

        texts: list[str]
            text not included in the template itself; each template call
            inbetween
        args: list[str]
            positional arguments passed to the template
        kwargs: OrderedDict[str, str]
            keyword arguments passed to the template in the order they
            appeared in the wikitext

    """

    def f(scanner, result, tid):
        return tid, scanner.match, result

    scanner = re.Scanner(
        [
            # Need to have this look ahead to avoid matching templates that start
            # with the same name.
            (r"{{%s(?=[^\w}\|]*\||}})" % template_name, partial(f, tid="template")),
            (r"{{", partial(f, tid="l_brace")),
            (r"}}", partial(f, tid="r_brace")),
            (r"\[\[", partial(f, tid="l_brackets")),
            (r"\]\]", partial(f, tid="r_brackets")),
            (r"\|", partial(f, tid="pipe")),
            (r"=", partial(f, tid="equals")),
            (r"[{}]{1}", partial(f, tid="single_brace")),
            (r"[\[\]]{1}", partial(f, tid="single_bracket")),
            (r"[^{}\|=\[\]]+", partial(f, tid="text")),
        ],
        re.UNICODE | re.MULTILINE,
    )

    # Returns
    texts = [
        [],
    ]
    kw_arguments = OrderedDict()
    arguments = []

    # Loop parameters
    in_template = False
    pre_equal = True
    brace_count = 0
    bracket_count = 0
    template_argument = ["", ""]

    for tid, match, text in scanner.scan(wikitext)[0]:
        if tid == "template":
            in_template = True
        elif in_template:
            # r_brace is needed to capture the last argument, as it's not
            # delimited by a pipe
            # It also prevents reaching the second condition in that case
            if tid in ("pipe", "r_brace") and brace_count == 0 and bracket_count == 0:
                pre_equal = True
                for i in range(0, 2):
                    template_argument[i] = template_argument[i].strip(" \n\t")

                if template_argument[1]:
                    kw_arguments[template_argument[0]] = template_argument[1]
                elif template_argument[0]:
                    arguments.append([template_argument[0]])
                template_argument = ["", ""]
            elif tid in (
                "text",
                "l_brace",
                "r_brace",
                "single_brace",
                "pipe",
                "l_brackets",
                "r_brackets",
                "single_bracket",
            ) or (tid == "equals" and brace_count >= 1):
                index = 0 if pre_equal else 1
                template_argument[index] += text
            elif tid == "equals" and brace_count == 0:
                pre_equal = False

            # Brace counting must be done after the text parsing because
            # the previous brace count is needed up there
            if tid == "l_brace":
                brace_count += 1
            elif tid == "r_brace":
                if brace_count == 0:
                    in_template = False
                    texts.append([])
                else:
                    brace_count -= 1
            elif tid == "l_brackets":
                bracket_count += 1
            elif tid == "r_brackets":
                bracket_count -= 1
        else:
            texts[-1].append(text)

    # Don't really need the list anymore
    texts = ["".join(t) for t in texts]

    return {"texts": texts, "args": arguments, "kwargs": kw_arguments}


def apply_simple_column_map(
    infobox, column_map: tuple[tuple[str, dict], ...], list_object: DatRecord | list[DatRecord]
):
    """
    Copy over simple fields from the .dat64

    Parameters
    ----------
    infobox: Dictionary in which values should be added
    column_map: Map to apply
    list_object: File to search for keys
    """
    if not isinstance(list_object, (DatRecord, IndexResult)):
        list_object = list_object[0]

    for k, data in column_map:
        value = list_object[k]

        if data.get("condition") and not data["condition"](value):
            continue

        if data.get("format"):
            value = data["format"](value)

        infobox[data["template"]] = value


def format_template(ordered_dict, template_name, indent):
    out = ["{{%s\n" % template_name]
    for k, v in ordered_dict.items():
        if v is not None:
            v = str(v)
            if "{{" not in v and "[[" not in v:
                v = v.replace("|", "{{!}}")
            out.append(("|{0: <%s}= {1}\n" % indent).format(k, v))
    out.append("}}")
    return "".join(out)


def compile_inter_wiki_rules(mapping, max_terms):
    out = {}
    for language, _inter_wiki_mapping in mapping.items():
        out[language] = []
        for i in range(0, (len(_inter_wiki_mapping) // max_terms) + 1):
            id = i * max_terms
            out[language].append(
                re.compile(
                    r"(?![^\[]*\]\])\b(?P<text>%s)\b"
                    % "|".join(
                        ["(%s)" % item[0] for item in _inter_wiki_mapping[id : id + max_terms]]
                    ),
                    re.UNICODE | re.IGNORECASE,
                )
            )
    return out
