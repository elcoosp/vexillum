#!/usr/bin/env python3
"""Generate the icondata asset files from the upstream `icondata` crates.

Outputs:
- crates/icons/assets/icondata.json — compact catalog embedded by vexillum-icons
- apps/web/src/lib/icon-data/<set>.ts — per-set lazy chunks
- apps/web/src/lib/icon-data/index.ts — set metadata + dynamic import loaders
- apps/web/src/lib/icon-data/slugs.ts — slug -> set index for the picker search

Source: crates.io crates `icondata_<set>` at the versions re-exported by
`icondata` 0.7.0 (pinned below). The tarballs are cached under
`target/icondata-src/`, which is gitignored.
"""

from __future__ import annotations

import io
import json
import re
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "target" / "icondata-src"

# (set id, display label, crate prefix, crate version) in catalog order.
SETS = [
    ("ai", "Ant Design Icons", "Ai", "0.1.0"),
    ("bi", "BoxIcons", "Bi", "0.1.0"),
    ("bs", "Bootstrap Icons", "Bs", "0.1.0"),
    ("cg", "css.gg", "Cg", "0.1.0"),
    ("ch", "Charm", "Ch", "0.1.0"),
    ("fa", "Font Awesome", "Fa", "0.1.0"),
    ("fi", "Feather", "Fi", "0.1.0"),
    ("hi", "Heroicons", "Hi", "0.2.0"),
    ("im", "IcoMoon Free", "Im", "0.1.0"),
    ("io", "Ionicons", "Io", "0.1.0"),
    ("lu", "Lucide", "Lu", "0.1.0"),
    ("mdi", "Material Design Icons", "Mdi", "0.1.0"),
    ("oc", "Octicons", "Oc", "0.1.0"),
    ("ri", "Remix Icon", "Ri", "0.1.0"),
    ("si", "Simple Icons", "Si", "0.1.0"),
    ("tb", "Tabler", "Tb", "0.1.0"),
    ("ti", "Typicons", "Ti", "0.1.0"),
    ("vs", "VS Code Icons", "Vs", "0.1.0"),
    ("wi", "Weather Icons", "Wi", "0.1.0"),
]

ICON_RE = re.compile(
    r"pub static (\w+): &icondata_core::IconData = &icondata_core::IconData \{(.*?)\n\};",
    re.S,
)

HEADER = (
    "// Generated from icondata 0.7.0 (cargo registry sources) by "
    "scripts/gen-icondata-catalog.py — do not edit.\n\n"
)


def fetch_source(set_id: str, version: str) -> str:
    crate = f"icondata_{set_id}"
    dest = CACHE / crate
    lib = dest / "src" / "lib.rs"
    if not lib.is_file():
        url = f"https://crates.io/api/v1/crates/{crate}/{version}/download"
        req = urllib.request.Request(url, headers={"User-Agent": "vexillum-icon-catalog-generator"})
        archive = urllib.request.urlopen(req, timeout=120).read()
        dest.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
            for member in tar.getmembers():
                parts = member.name.split("/", 1)
                if len(parts) < 2 or not parts[1]:
                    continue
                member.name = parts[1]
                tar.extract(member, dest)
    return lib.read_text(encoding="utf-8")


def kebab(name: str) -> str:
    out = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", name)
    out = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1-\2", out)
    out = re.sub(r"([A-Za-z])([0-9])", r"\1-\2", out)
    return out.lower()


def parse_icons(src: str, prefix: str):
    entries = []
    for match in ICON_RE.finditer(src):
        name, body = match.group(1), match.group(2)

        def field(key: str):
            found = re.search(rf'\b{key}: Some\("((?:[^"\\]|\\.)*)"\)', body)
            if not found:
                return None
            return found.group(1).encode().decode("unicode_escape")

        data_match = re.search(r'\bdata: r(#*)"(.*?)"\1', body, re.S)
        if not data_match:
            continue
        data = data_match.group(2)
        view_box = field("view_box")
        if not view_box or not data:
            continue
        entry = {
            "name": name[len(prefix):],
            "v": view_box,
            "d": data,
        }
        for key, short in (
            ("fill", "f"),
            ("stroke", "st"),
            ("stroke_width", "sw"),
            ("stroke_linecap", "slc"),
            ("stroke_linejoin", "slj"),
        ):
            value = field(key)
            if value is not None:
                entry[short] = value
        entries.append(entry)
    return entries


def main() -> int:
    catalog = []
    chunks = {}
    for set_id, label, prefix, version in SETS:
        icons = parse_icons(fetch_source(set_id, version), prefix)
        chunks[set_id] = (label, icons)
        for icon in icons:
            full_slug = f"{set_id}-{kebab(icon['name'])}"
            record = {"i": full_slug, "s": set_id, "v": icon["v"]}
            for short in ("f", "st", "sw", "slc", "slj"):
                if short in icon:
                    record[short] = icon[short]
            record["d"] = icon["d"]
            catalog.append(record)

    assets = ROOT / "crates" / "icons" / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    (assets / "icondata.json").write_text(
        json.dumps(catalog, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    web = ROOT / "apps" / "web" / "src" / "lib" / "icon-data"
    web.mkdir(parents=True, exist_ok=True)
    for set_id, (_, icons) in chunks.items():
        lines = [
            HEADER,
            "// eslint-disable-next-line\n",
            "export const DATA: Record<string, { v: string; d: string; f?: string; "
            "st?: string; sw?: string; slc?: string; slj?: string }> = {\n",
        ]
        for icon in icons:
            record = {"v": icon["v"], "d": icon["d"]}
            for short in ("f", "st", "sw", "slc", "slj"):
                if short in icon:
                    record[short] = icon[short]
            fields = ", ".join(
                f"{json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}"
                for key, value in record.items()
            )
            lines.append(
                f" {json.dumps(kebab(icon['name']), ensure_ascii=False)}: {{ {fields} }},\n"
            )
        lines.append("};\n")
        (web / f"{set_id}.ts").write_text("".join(lines), encoding="utf-8")

    index_lines = [
        HEADER,
        'import type { IconEntry } from "@/lib/icon-library";\n\n',
        "export interface IconSetMeta { id: string; label: string; count: number; }\n\n",
        "export const SET_META: IconSetMeta[] = [\n",
    ]
    for set_id, (label, icons) in chunks.items():
        index_lines.append(
            f'  {{ id: "{set_id}", label: "{label}", count: {len(icons)} }},\n'
        )
    index_lines.append("];\n\n")
    index_lines.append(
        "export const LOADERS: Record<string, () => Promise<{ DATA: Record<string, IconEntry> }>> = {\n"
    )
    for set_id in chunks:
        index_lines.append(f'  {set_id}: () => import("./{set_id}"),\n')
    index_lines.append("};\n")
    (web / "index.ts").write_text("".join(index_lines), encoding="utf-8")

    slug_lines = [
        HEADER,
        '/** slug -> set id, for the "All sets" search scope. */\n',
        "export const SLUG_SETS: Record<string, string> = {\n",
    ]
    for record in catalog:
        slug_lines.append(f' "{record["i"]}": "{record["s"]}",\n')
    slug_lines.append("};\n")
    (web / "slugs.ts").write_text("".join(slug_lines), encoding="utf-8")

    print(
        f"wrote icondata.json ({len(catalog)} icons across {len(chunks)} sets) + web icon-data chunks"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
