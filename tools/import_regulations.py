"""Cordy's Lab regulation importer — version 5 (step 4).

Import VGC formats and individual Pokémon/item legality from the shared,
commit-pinned Showdown snapshot. Preserve historical lists when their own
format is no longer available. Preview by default, apply explicitly.
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_NAME = "regulations.json"

# A few Showdown IDs abbreviate gender/form names compared with PokéAPI.
# Candidate generation handles most forms automatically; these aliases cover
# the common cases where the canonical Showdown ID is intentionally shorter.
SHOWDOWN_ID_ALIASES: dict[str, tuple[str, ...]] = {
    "urshifusinglestrike": ("urshifu",),
    "basculegionfemale": ("basculegionf",),
    "basculegionmale": ("basculegionm",),
    "indeedeefemale": ("indeedeef",),
    "indeedeemale": ("indeedee",),
    # Female Meowstic is a separate Showdown species ID, but its formats-data
    # entry inherits from the base Meowstic entry and is therefore often not
    # written explicitly in formats-data.ts.
    "meowsticfemale": ("meowsticf", "meowstic"),
    "meowsticmale": ("meowstic",),
    # Champions has separate male/female Mega Meowstic IDs in Showdown. The
    # local Pokédex may expose a single generic Mega Meowstic form.
    "meowsticmega": ("meowsticmmega", "meowsticfmega"),
    "meowsticmegameowstic": ("meowsticmmega", "meowsticfmega"),
    "oinkolognefemale": ("oinkolognef",),
    "oinkolognemale": ("oinkologne",),
    "unfezantfemale": ("unfezantf",),
    "unfezantmale": ("unfezant",),
    "frillishfemale": ("frillishf",),
    "frillishmale": ("frillish",),
    "jellicentfemale": ("jellicentf",),
    "jellicentmale": ("jellicent",),
    # PokéAPI/local display names are more verbose than Showdown's IDs.
    "taurospaldeanformcombatbreed": ("taurospaldeacombat",),
    "taurospaldeanformblazebreed": ("taurospaldeablaze",),
    "taurospaldeanformaquabreed": ("taurospaldeaaqua",),
    "taurospaldeacombatbreed": ("taurospaldeacombat",),
    "taurospaldeablazebreed": ("taurospaldeablaze",),
    "taurospaldeaaquabreed": ("taurospaldeaaqua",),
    # Battle-state forms are not always separate entries in formats-data.ts.
    # They should follow the legality of the selectable base form.
    "meloettapirouette": ("meloetta",),
    "meloettapirouetteforme": ("meloetta",),
    "miniormeteor": ("minior",),
    "miniormeteorform": ("minior",),
    "eiscuenoice": ("eiscue",),
    "eiscuenoiceface": ("eiscue",),
    "palafinhero": ("palafin",),
    "terapagosterastal": ("terapagos",),
    "terapagosterastalform": ("terapagos",),

    # Local/PokéAPI form labels that use longer names than Showdown.
    "darmanitangalarstandard": ("darmanitangalar",),
    "greninjabattlebond": ("greninjabond",),
    "miniorredcore": ("minior",),
    "necrozmadusk": ("necrozmaduskmane",),
    "ogerponcornerstonemask": ("ogerponcornerstone",),
    "ogerponhearthflamemask": ("ogerponhearthflame",),
    "ogerponwellspringmask": ("ogerponwellspring",),
    "rockruffowntempo": ("rockruffdusk",),
    "zygarde50forme": ("zygarde",),
}


def load_json(path: Path) -> Any:
    if not path.is_file():
        raise FileNotFoundError(f"Missing data file: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON in {path}: {error}") from error


def write_json_atomically(data: dict[str, Any], output_file: Path) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_file.with_name(
        f"{output_file.stem}.tmp{output_file.suffix}"
    )
    with temporary.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=4)
        file.write("\n")
    temporary.replace(output_file)


def to_showdown_id(value: str) -> str:
    """Approximate Showdown's toID() for Pokémon/form labels."""
    normalized = unicodedata.normalize("NFKD", value).casefold()
    normalized = "".join(
        char for char in normalized if not unicodedata.combining(char)
    )
    return re.sub(r"[^a-z0-9]", "", normalized)


def flatten_forms(pokemon_data: Any) -> list[dict[str, Any]]:
    if not isinstance(pokemon_data, list):
        raise ValueError("pokemon_v2.json must contain a JSON list.")

    forms: list[dict[str, Any]] = []
    for species in pokemon_data:
        if not isinstance(species, dict):
            continue
        dex = species.get("dex")
        species_forms = species.get("forms")
        if not isinstance(dex, int) or not isinstance(species_forms, list):
            raise ValueError("pokemon_v2.json contains an invalid species record.")
        for form in species_forms:
            if not isinstance(form, dict):
                raise ValueError("pokemon_v2.json contains an invalid form record.")
            pokemon_id = form.get("pokemon_id")
            if not isinstance(pokemon_id, int):
                raise ValueError("pokemon_v2.json contains an invalid pokemon_id.")
            forms.append({**form, "national_dex": dex})
    return forms


def _showdown_candidate_variants(showdown_id: str) -> list[str]:
    """Return conservative naming variants used by PokéAPI/local form labels."""
    variants = [showdown_id]

    def add(value: str) -> None:
        if value and value not in variants:
            variants.append(value)

    # PokéAPI/local labels sometimes contain descriptive words Showdown omits.
    for value in tuple(variants):
        add(value.replace("paldean", "paldea"))
        add(value.replace("forme", ""))
        add(value.replace("form", ""))
        add(value.replace("breed", ""))

    # Run the same reductions again on the newly generated strings so a label
    # such as "Paldean Form (Combat Breed)" can become "paldeacombat".
    for value in tuple(variants):
        add(value.replace("paldean", "paldea"))
        add(value.replace("forme", ""))
        add(value.replace("form", ""))
        add(value.replace("breed", ""))

    return variants


def form_showdown_candidates(form: dict[str, Any]) -> list[str]:
    candidates: list[str] = []

    def add(value: str) -> None:
        showdown_id = to_showdown_id(value)
        if not showdown_id:
            return
        for variant in _showdown_candidate_variants(showdown_id):
            if variant not in candidates:
                candidates.append(variant)
            for alias in SHOWDOWN_ID_ALIASES.get(variant, ()):
                if alias not in candidates:
                    candidates.append(alias)

    api_name = str(form.get("api_name", ""))
    add(api_name)

    # The Pokémon importer deliberately retains all four Squawkabilly
    # plumages. Showdown normally has specific IDs for the non-green forms,
    # but some format files collapse cosmetic forms to the base species. Keep
    # the specific candidate first and the family representative last.
    api_tokens = set(api_name.split("-"))
    if api_name.startswith("squawkabilly-"):
        showdown_by_plumage = {
            "green": "squawkabilly",
            "blue": "squawkabillyblue",
            "yellow": "squawkabillyyellow",
            "white": "squawkabillywhite",
        }
        for plumage, showdown_id in showdown_by_plumage.items():
            if plumage in api_tokens:
                add(showdown_id)
                add("squawkabilly")
                break

    # Likewise retain all three Tatsugiri appearances and all three Mega
    # appearances. The upstream API may place the ``mega`` token before or
    # after the form token, whereas Showdown uses compact IDs such as
    # tatsugiridroopymega. The generic Mega alias resolves to Curly-Mega, so
    # that is used only as a final legality fallback for the cosmetic family.
    if api_name.startswith("tatsugiri-"):
        form_token = next(
            (
                token
                for token in ("curly", "droopy", "stretchy")
                if token in api_tokens
            ),
            None,
        )
        if form_token is not None:
            if "mega" in api_tokens:
                add(f"tatsugiri{form_token}mega")
                add("tatsugiricurlymega")
            else:
                add("tatsugiri" if form_token == "curly" else f"tatsugiri{form_token}")
                add("tatsugiri")

    english_name = str(form.get("name_en", ""))
    add(english_name)

    # The displayed name of the default form may include a form suffix even
    # though Showdown uses the bare species ID (Deoxys, Oricorio, Lycanroc…).
    if bool(form.get("is_default")) and " (" in english_name:
        add(english_name.split(" (", 1)[0])

    # Generic gender abbreviation used by several Showdown form IDs.
    for candidate in tuple(candidates):
        if candidate.endswith("female"):
            shortened = candidate[: -len("female")] + "f"
            if shortened not in candidates:
                candidates.append(shortened)
        if candidate.endswith("male"):
            shortened = candidate[: -len("male")] + "m"
            if shortened not in candidates:
                candidates.append(shortened)

    return candidates


def resolve_form_showdown_id(
    form: dict[str, Any],
    known_ids: set[str],
) -> str | None:
    for candidate in form_showdown_candidates(form):
        if candidate in known_ids:
            return candidate
    return None


def import_regulations(snapshot: dict[str, Any], *, apply: bool = False,
                       data_directory: Path = DEFAULT_DATA_DIR, cache_directory: Path | None = None):
    if __package__:
        from .import_regulations_showdown import import_regulations as migrate, CACHE
    else:
        from import_regulations_showdown import import_regulations as migrate, CACHE
    return migrate(snapshot, apply=apply, data_directory=data_directory,
                   cache_directory=cache_directory if cache_directory is not None else CACHE)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--snapshot", type=Path, help="Local snapshot including regulation_sources")
    source.add_argument("--ref", help="Download/cache Showdown Git ref via shared snapshot importer")
    parser.add_argument("--apply", action="store_true", help="Write regulations and item legality together")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    return parser.parse_args()


def main() -> None:
    args = parse_arguments()
    if __package__:
        from .showdown_data import load_snapshot
        from .import_regulations_showdown import CACHE
    else:
        from showdown_data import load_snapshot
        from import_regulations_showdown import CACHE
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8")) if args.snapshot else load_snapshot(args.ref)
    try:
        _, _, report = import_regulations(snapshot, apply=args.apply, data_directory=args.data_dir)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    print("Cordy's Lab regulation importer — v5 (step 4)")
    print(json.dumps({key: value for key, value in report.items()
                      if key not in {"changes", "represented_variants"}}, ensure_ascii=False, indent=2))
    print("Applied validated regulations and item legality." if args.apply else "Preview validated; production files unchanged.")
    print(f"Report: {CACHE / 'regulations_import_report.json'}")


if __name__ == "__main__":
    main()
