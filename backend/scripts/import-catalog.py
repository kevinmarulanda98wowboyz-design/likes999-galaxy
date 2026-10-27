#!/usr/bin/env python3
"""Build the normalized item catalog from a public, openly licensed source.

Usage
-----
    python backend/scripts/import-catalog.py --input /path/to/itemData.json \\
        --source "jinix6/ItemID@<commit>" --out backend/catalog/catalog.json

What it does
------------
Reads a raw catalog in the documented ``ItemID`` shape, validates every record,
derives a slot for each item, and writes a normalized JSON file plus a manifest
with the version, per-source counts, and a SHA-256 of the *content*. Items that
fail validation are counted and reported, never silently dropped.

What it deliberately does NOT do
--------------------------------
It does not download images, does not rehost anyone's assets, and does not
embed a third-party database in the repository. Icon images stay with their
host and are referenced by URL. This is what keeps the image licence with the
image owner and our distribution to metadata we can attribute.

Licensing note
--------------
The reference source (``jinix6/ItemID``) is MIT with added conditions:
non-commercial use, watermark intact, attribution required. The importer writes
``source`` and ``license`` into the manifest so any redistribution can carry
the attribution. Read the source licence before publishing a catalog built
from it.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.catalog import ItemCatalog  # noqa: E402

#: Default output location, matching ``LIKES999_CATALOG_PATH``.
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "catalog" / "catalog.json"


def build(
    input_path: Path,
    *,
    source: str,
    license_note: str,
    out_path: Path,
    version: str,
) -> dict:
    """Read, validate and normalize a raw catalog. Returns the manifest."""
    raw = input_path.read_bytes()
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise SystemExit(f"ERROR: {input_path} no es JSON valido: {exc}")

    entries = payload if isinstance(payload, list) else payload.get("items", [])
    if not isinstance(entries, list):
        raise SystemExit("ERROR: el catalogo no es una lista ni tiene 'items'.")

    # Tag every record with its origin before normalization so the provenance
    # survives into the output file.
    tagged = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        tagged.append({**entry, "source": source})

    catalog = ItemCatalog.from_payload({"items": tagged, "version": version})
    stats = catalog.stats()

    out_entries = []
    for item in sorted(catalog._items.values(), key=lambda i: int(i.item_id)):
        out_entries.append(
            {
                "item_id": item.item_id,
                "name": item.name,
                "category": item.category,
                "collection_type": item.collection_type,
                "rarity": item.rarity,
                "icon": item.icon,
                "slot": item.slot,
                "description": item.description,
                "source": item.source,
            }
        )

    out_payload = {"version": version, "items": out_entries}
    out_bytes = json.dumps(out_payload, ensure_ascii=False, separators=(",", ":")).encode()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(out_bytes)

    content_sha = hashlib.sha256(out_bytes).hexdigest()
    manifest = {
        "version": version,
        "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "item_count": len(out_entries),
        "content_sha256": content_sha,
        "source": source,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "license": license_note,
        "problems": stats.problems,
        "slots": stats.slots,
        "categories": stats.categories,
        "notes": (
            "Solo metadatos. Las imagenes se referencian por URL documentada y no "
            "se redistribuyen."
        ),
    }
    manifest_path = out_path.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))

    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--source", required=True, help="p.ej. jinix6/ItemID@<commit>")
    parser.add_argument(
        "--license",
        default="MIT con condiciones (no comercial, sin quitar marca, atribucion)",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--version",
        default=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    )
    args = parser.parse_args(argv)

    if not args.input.is_file():
        raise SystemExit(f"ERROR: no existe {args.input}")

    manifest = build(
        args.input,
        source=args.source,
        license_note=args.license,
        out_path=args.out,
        version=args.version,
    )
    print(f"Catalogo escrito en {args.out}")
    print(f"  version:      {manifest['version']}")
    print(f"  objetos:      {manifest['item_count']}")
    print(f"  sha256:       {manifest['content_sha256']}")
    print(f"  fuente:       {manifest['source']}")
    for problem in manifest["problems"]:
        print(f"  aviso: {problem}")
    print(f"  ranuras: {json.dumps(manifest['slots'], ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
