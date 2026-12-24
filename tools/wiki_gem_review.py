"""Read public PoE 2 wiki revisions and compare them locally with Goose. Never edit."""

import argparse
import json
import re
import tempfile
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from tools.process import run

_MAX_TITLES = 20


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=Path(".cache/goose/pypoe"))
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument(
        "--snapshot", type=Path, help="Use a saved API response instead of the network"
    )
    parser.add_argument("titles", nargs="*")
    args = parser.parse_args()
    if args.snapshot:
        if args.titles:
            parser.error("pass titles or --snapshot, not both")
        data = json.loads(args.snapshot.read_bytes())
    else:
        if not 1 <= len(args.titles) <= _MAX_TITLES or any("|" in t for t in args.titles):
            parser.error("provide 1-20 individual wiki titles")
        query = urlencode(
            {
                "action": "query",
                "prop": "revisions",
                "rvprop": "ids|content",
                "rvslots": "main",
                "titles": "|".join(args.titles),
                "format": "json",
                "formatversion": 2,
                "redirects": 1,
            }
        )
        request = Request(
            "https://www.poe2wiki.net/api.php?" + query,
            headers={"User-Agent": "PyPoE-C/1.0 read-only draft comparison"},
        )
        with urlopen(request, timeout=30) as response:
            data = json.load(response)
    if "error" in data or "continue" in data:
        parser.error("incomplete wiki response; retry with fewer titles")
    cache = Path(".cache/goose")
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as work:
        article = Path(work) / "article.wiki"
        for page in data["query"]["pages"]:
            title = page["title"]
            if page.get("ns") != 0 or not page.get("revisions"):
                print(json.dumps({"title": title, "skipped": "no article revision"}))
                continue
            revision = page["revisions"][0]
            text = revision["slots"]["main"]["content"]
            ids = re.findall(
                r"^\|(?:metadata_id|base_item_id)[ \t]*=[ \t]*(Metadata/[\w/]+)[ \t]*$",
                text,
                re.MULTILINE,
            )
            result = {"title": title, "revision": revision["revid"]}
            if len(ids) != 1:
                print(json.dumps({**result, "skipped": "no unique metadata ID"}))
                continue
            article.write_text(text, encoding="utf-8")
            cmd = [
                str(args.binary.resolve()),
                "--offline",
                "--quiet",
                "gem",
                "inspect",
                "--data-dir",
                str(args.data_dir.resolve()),
                "--id",
                ids[0],
                "--article",
                str(article),
                "--base-revision",
                str(revision["revid"]),
            ]
            inspection = run(cmd, timeout=120)
            if inspection.returncode:
                print(
                    json.dumps(
                        {
                            **result,
                            "skipped": inspection.stderr.decode(errors="replace").strip()
                            or "inspection failed",
                        }
                    )
                )
                continue
            report = json.loads(inspection.stdout)
            print(
                json.dumps(
                    {
                        **result,
                        "patch": report["patch"],
                        "metadata_id": ids[0],
                        "differences": report["article"]["field_differences"],
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
