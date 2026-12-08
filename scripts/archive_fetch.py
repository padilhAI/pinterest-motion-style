#!/usr/bin/env python3
"""
Zero-dependency Internet Archive (archive.org) asset search, inspection, and downloader.
Uses only Python stdlib + archive.org's free public APIs (zero API keys, zero cost).

Examples:
  python3 archive_fetch.py search -q "vintage computer desk" --mediatype image --rows 10
  python3 archive_fetch.py inspect <identifier>
  python3 archive_fetch.py download <identifier> -o ./assets/raw --ext jpg,png --max-files 3
"""

import argparse
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

USER_AGENT = "Antigravity-MotionStyle-Fetcher/1.0 (local-editorial-tool)"
SEARCH_URL = "https://archive.org/advancedsearch.php"
META_URL = "https://archive.org/metadata/{identifier}"
DL_URL = "https://archive.org/download/{identifier}/{filename}"
THUMB_URL = "https://archive.org/services/img/{identifier}"


def http_get_json(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def http_download(url: str, dest: Path, timeout: int = 60):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(dest, "wb") as f:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            f.write(chunk)


def cmd_search(args):
    q_parts = [f"({args.query})"]
    if args.mediatype and args.mediatype != "all":
        q_parts.append(f"mediatype:({args.mediatype})")
    if args.collection:
        q_parts.append(f"collection:({args.collection})")
    full_q = " AND ".join(q_parts)

    params = [
        ("q", full_q),
        ("rows", str(args.rows)),
        ("page", str(args.page)),
        ("output", "json"),
        ("sort[]", args.sort),
    ]
    for fl in ["identifier", "title", "mediatype", "year", "creator", "licenseurl", "downloads"]:
        params.append(("fl[]", fl))

    url = f"{SEARCH_URL}?{urllib.parse.urlencode(params)}"
    data = http_get_json(url)
    docs = data.get("response", {}).get("docs", [])
    total = data.get("response", {}).get("numFound", 0)

    if args.json:
        for d in docs:
            d["thumbnail"] = THUMB_URL.format(identifier=d.get("identifier", ""))
            d["item_url"] = f"https://archive.org/details/{d.get('identifier', '')}"
        print(json.dumps({"numFound": total, "items": docs}, indent=2, ensure_ascii=False))
        return

    print(f"Found {total} items on archive.org (showing {len(docs)}):\n")
    for i, d in enumerate(docs, 1):
        ident = d.get("identifier", "")
        title = d.get("title", "(untitled)")
        if isinstance(title, list):
            title = title[0]
        year = d.get("year", "?")
        mtype = d.get("mediatype", "?")
        dls = d.get("downloads", 0)
        lic = d.get("licenseurl", "")
        print(f"{i:2d}. [{ident}] ({mtype}, {year}, {dls} dls)")
        print(f"    Title: {title}")
        if lic:
            print(f"    License: {lic}")
        print(f"    Thumb: {THUMB_URL.format(identifier=ident)}")


def filter_files(files, exts, include_derivatives=False):
    exts_set = {e.lower().lstrip(".") for e in exts} if exts else None
    out = []
    for f in files:
        name = f.get("name", "")
        if not name or name.startswith("_") or "__ia_thumb" in name:
            continue
        if not include_derivatives and f.get("source") == "derivative" and exts_set and name.lower().endswith(".gif"):
            continue
        ext = Path(name).suffix.lower().lstrip(".")
        if exts_set and ext not in exts_set:
            continue
        size = int(f.get("size", 0) or 0)
        out.append({
            "name": name,
            "ext": ext,
            "source": f.get("source", ""),
            "format": f.get("format", ""),
            "size": size,
        })
    # Prefer originals first, then larger files (higher resolution)
    out.sort(key=lambda x: (0 if x["source"] == "original" else 1, -x["size"]))
    return out


def cmd_inspect(args):
    data = http_get_json(META_URL.format(identifier=args.identifier))
    meta = data.get("metadata", {})
    exts = args.ext.split(",") if args.ext else None
    files = filter_files(data.get("files", []), exts, include_derivatives=True)
    print(f"Item: {args.identifier}")
    print(f"Title: {meta.get('title', '')}")
    print(f"License: {meta.get('licenseurl', 'unspecified')}")
    print(f"Matching files ({len(files)}):")
    for f in files[: args.limit]:
        kb = f["size"] / 1024.0
        print(f"  - {f['name']} ({f['source']}, {f['format']}, {kb:.1f} KB)")


def cmd_download(args):
    data = http_get_json(META_URL.format(identifier=args.identifier))
    exts = args.ext.split(",") if args.ext else ["jpg", "jpeg", "png", "webp", "tif", "tiff"]
    files = filter_files(data.get("files", []), exts, include_derivatives=args.include_derivatives)
    if not files:
        print(f"No matching files ({exts}) found in {args.identifier}", file=sys.stderr)
        sys.exit(1)

    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    selected = files[: args.max_files]
    for f in selected:
        safe_name = f"{args.identifier}__{Path(f['name']).name}"
        dest = out_dir / safe_name
        quoted = urllib.parse.quote(f["name"])
        url = DL_URL.format(identifier=args.identifier, filename=quoted)
        print(f"Downloading {f['name']} ({f['size']/1024:.1f} KB) -> {dest}")
        http_download(url, dest)
    print(f"Done: {len(selected)} file(s) saved in {out_dir}")


def main():
    p = argparse.ArgumentParser(description="Search and download open media from archive.org")
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("search", help="Search archive.org items")
    ps.add_argument("-q", "--query", required=True, help="Search keywords")
    ps.add_argument("--mediatype", default="image", choices=["image", "movies", "texts", "audio", "all"])
    ps.add_argument("--collection", default=None, help="Optional archive.org collection filter")
    ps.add_argument("--rows", type=int, default=12)
    ps.add_argument("--page", type=int, default=1)
    ps.add_argument("--sort", default="downloads desc", help="Sort order (default: downloads desc)")
    ps.add_argument("--json", action="store_true", help="Output structured JSON")
    ps.set_defaults(func=cmd_search)

    pi = sub.add_parser("inspect", help="Inspect downloadable files inside an item")
    pi.add_argument("identifier", help="archive.org item identifier")
    pi.add_argument("--ext", default=None, help="Comma-separated extensions filter (e.g. jpg,png,mp4)")
    pi.add_argument("--limit", type=int, default=25)
    pi.set_defaults(func=cmd_inspect)

    pd = sub.add_parser("download", help="Download best original assets from an item")
    pd.add_argument("identifier", help="archive.org item identifier")
    pd.add_argument("-o", "--output", required=True, help="Output directory")
    pd.add_argument("--ext", default="jpg,jpeg,png,webp", help="Comma-separated extensions")
    pd.add_argument("--max-files", type=int, default=3)
    pd.add_argument("--include-derivatives", action="store_true")
    pd.set_defaults(func=cmd_download)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
