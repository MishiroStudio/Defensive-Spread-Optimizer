"""Cordy's Lab learnset importer — version 5 (step 3e).

One snapshot, one current Champions movepool per Pokémon in any supported
Champions regulation. Regulation membership itself remains independent.
Preview by default; apply only explicitly. Other games keep their established
source priority using the corresponding Dex of the same upstream commit.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

PROJECT_DIRECTORY = Path(__file__).resolve().parent.parent
DATA_DIRECTORY = PROJECT_DIRECTORY / "data"
POKEMON_FILE = DATA_DIRECTORY / "pokemon_v2.json"
MOVES_FILE = DATA_DIRECTORY / "moves.json"
REGULATIONS_FILE = DATA_DIRECTORY / "regulations.json"
OUTPUT_FILE = DATA_DIRECTORY / "learnsets.json"

NO_CURRENT_LEARNSET_NOTE = "No set is currently available."

# Pokémon in any supported Champions regulation MUST use the latest
# Champions movepool and may never fall back to another game.
CHAMPIONS_SOURCE = {
    "key": "champions",
    "showdown_mod": "champions",
    "label": "Pokémon Champions",
    "generation": 9,
    "is_fallback": False,
}

FALLBACK_LEARNSET_SOURCES = (
    {
        "key": "scarlet-violet",
        "showdown_mod": "gen9",
        "label": "Scarlet/Violet",
        "generation": 9,
        "is_fallback": True,
    },
    {
        "key": "sword-shield",
        "showdown_mod": "gen8",
        "label": "Sword/Shield",
        "generation": 8,
        "is_fallback": True,
    },
    {
        "key": "bdsp",
        "showdown_mod": "gen8bdsp",
        "label": "Brilliant Diamond/Shining Pearl",
        "generation": 8,
        "is_fallback": True,
    },
)

LEARNSET_SOURCES = (CHAMPIONS_SOURCE, *FALLBACK_LEARNSET_SOURCES)
SOURCE_BY_KEY = {source["key"]: source for source in LEARNSET_SOURCES}


# Most PokéAPI names become Showdown IDs simply by removing punctuation.
# These are the exceptional names for mechanically distinct forms retained by
# pokemon_v2.json. Multiple candidates are ordered from most specific to most
# general and are checked only when that species really exists in the selected
# Showdown source.
SHOWDOWN_ID_ALIASES: dict[str, tuple[str, ...]] = {
    "aegislash-shield": ("aegislash",),
    "basculin-red-striped": ("basculin",),
    "basculegion-female": ("basculegionf",),
    "basculegion-male": ("basculegion",),
    "darmanitan-galar-standard": ("darmanitangalar",),
    "darmanitan-standard": ("darmanitan",),
    "deoxys-normal": ("deoxys",),
    "dudunsparce-three-segment": ("dudunsparcethreesegment",),
    "dudunsparce-two-segment": ("dudunsparce",),
    "eiscue-ice": ("eiscue",),
    "enamorus-incarnate": ("enamorus",),
    "giratina-altered": ("giratina",),
    "gourgeist-average": ("gourgeist",),
    "frillish-male": ("frillish",),
    "indeedee-female": ("indeedeef",),
    "indeedee-male": ("indeedee",),
    "keldeo-ordinary": ("keldeo",),
    "koraidon-limited-build": ("koraidon",),
    "landorus-incarnate": ("landorus",),
    "lycanroc-midday": ("lycanroc",),
    "maushold-family-of-four": ("maushold", "mausholdfour"),
    "maushold-family-of-three": ("mausholdthree",),
    "meloetta-aria": ("meloetta",),
    "meowstic-female": ("meowsticf",),
    "meowstic-female-mega": ("meowsticfmega",),
    "meowstic-male": ("meowstic",),
    "meowstic-male-mega": ("meowsticmmega",),
    "mimikyu-disguised": ("mimikyu",),
    "minior-red": ("minior", "miniorred"),
    "minior-red-meteor": ("miniormeteor", "minior"),
    "miraidon-low-power-mode": ("miraidon",),
    "morpeko-full-belly": ("morpeko",),
    "oinkologne-female": ("oinkolognef",),
    "oinkologne-male": ("oinkologne",),
    "oricorio-baile": ("oricorio",),
    "palafin-zero": ("palafin",),
    "poltchageist-counterfeit": ("poltchageist",),
    "pumpkaboo-average": ("pumpkaboo",),
    "pyroar-male": ("pyroar",),
    "rockruff-own-tempo": ("rockruffdusk",),
    "shaymin-land": ("shaymin",),
    "sinistcha-unremarkable": ("sinistcha",),
    "squawkabilly-blue-plumage": ("squawkabillyblue",),
    "squawkabilly-green-plumage": ("squawkabilly",),
    "squawkabilly-white-plumage": ("squawkabillywhite",),
    "squawkabilly-yellow-plumage": ("squawkabillyyellow",),
    "tatsugiri-curly": ("tatsugiri",),
    "tauros-paldea-aqua-breed": ("taurospaldeaaqua",),
    "tauros-paldea-blaze-breed": ("taurospaldeablaze",),
    "tauros-paldea-combat-breed": ("taurospaldeacombat",),
    "terapagos-normal": ("terapagos",),
    "thundurus-incarnate": ("thundurus",),
    "tornadus-incarnate": ("tornadus",),
    "toxtricity-amped": ("toxtricity",),
    "urshifu-single-strike": ("urshifu",),
    "wishiwashi-solo": ("wishiwashi",),
    "wormadam-plant": ("wormadam",),
    "zacian-hero": ("zacian",),
    "zamazenta-hero": ("zamazenta",),
    "zygarde-50": ("zygarde",),
    "zygarde-50-power-construct": ("zygarde",),
    "zygarde-10-power-construct": ("zygarde10",),
    "jellicent-male": ("jellicent",),
    "necrozma-dawn": ("necrozmadawnwings",),
    "necrozma-dusk": ("necrozmaduskmane",),
}


def normalize_showdown_id(value: str) -> str:
    """Convert a PokéAPI-style name to Showdown's identifier format."""
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _append_candidate(candidates: list[str], value: str) -> None:
    """Append one normalized Showdown ID while preserving candidate order."""
    normalized = normalize_showdown_id(value)
    if normalized and normalized not in candidates:
        candidates.append(normalized)


def _family_showdown_id_candidates(api_name: str) -> list[str]:
    """Return robust candidates for retained cosmetic form families."""
    candidates: list[str] = []
    tokens = set(api_name.split("-"))

    if api_name.startswith("squawkabilly-"):
        showdown_by_plumage = {
            "green": "squawkabilly",
            "blue": "squawkabillyblue",
            "yellow": "squawkabillyyellow",
            "white": "squawkabillywhite",
        }
        for plumage, showdown_id in showdown_by_plumage.items():
            if plumage in tokens:
                _append_candidate(candidates, showdown_id)
                _append_candidate(candidates, "squawkabilly")
                break

    if api_name.startswith("tatsugiri-"):
        form_token = next(
            (
                token
                for token in ("curly", "droopy", "stretchy")
                if token in tokens
            ),
            None,
        )
        if form_token is not None:
            if "mega" in tokens:
                _append_candidate(
                    candidates,
                    f"tatsugiri{form_token}mega",
                )
                _append_candidate(candidates, "tatsugiricurlymega")
            else:
                if form_token == "curly":
                    _append_candidate(candidates, "tatsugiri")
                else:
                    _append_candidate(
                        candidates,
                        f"tatsugiri{form_token}",
                    )
                _append_candidate(candidates, "tatsugiri")

    return candidates


def get_showdown_id_candidates(api_name: str) -> list[str]:
    """Return explicit, family-aware, then normalized Showdown IDs."""
    candidates: list[str] = []

    for candidate in SHOWDOWN_ID_ALIASES.get(api_name, ()):
        _append_candidate(candidates, candidate)
    for candidate in _family_showdown_id_candidates(api_name):
        _append_candidate(candidates, candidate)
    _append_candidate(candidates, api_name)

    return candidates


def inherits_base_form_learnset(form: dict[str, Any]) -> bool:
    """Return whether this battle form can inherit a selectable base learnset."""
    api_name = str(form["api_name"])
    return "-mega" in api_name or api_name.endswith("-primal")


def _matching_base_form_for_battle_form(
    form: dict[str, Any],
    forms_by_api_name: dict[str, dict[str, Any]],
    default_forms_by_dex: dict[int, dict[str, Any]],
) -> dict[str, Any] | None:
    """Choose the correct local base appearance for a battle-only form."""
    api_name = str(form["api_name"])
    tokens = set(api_name.split("-"))

    if api_name.startswith("tatsugiri-") and "mega" in tokens:
        form_token = next(
            (
                token
                for token in ("curly", "droopy", "stretchy")
                if token in tokens
            ),
            None,
        )
        if form_token is not None:
            base_form = forms_by_api_name.get(
                f"tatsugiri-{form_token}"
            )
            if base_form is not None:
                return base_form

    return default_forms_by_dex.get(int(form["national_dex"]))


def load_pokemon_forms(
    pokemon_file: Path = POKEMON_FILE,
) -> list[dict[str, Any]]:
    """Flatten and validate the nested form records in pokemon_v2.json."""
    if not pokemon_file.exists():
        raise FileNotFoundError(
            f"Missing {pokemon_file}. Run tools/import_pokemon_v2.py first."
        )

    try:
        species_list = json.loads(pokemon_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON in {pokemon_file}: {error}") from error

    if not isinstance(species_list, list) or not species_list:
        raise ValueError(f"{pokemon_file} does not contain a species list.")

    forms: list[dict[str, Any]] = []
    pokemon_ids: set[int] = set()
    api_names: set[str] = set()

    for species in species_list:
        national_dex = species.get("dex")
        species_forms = species.get("forms")

        if not isinstance(national_dex, int) or national_dex < 1:
            raise ValueError("pokemon_v2.json contains an invalid Dex number.")
        if not isinstance(species_forms, list) or not species_forms:
            raise ValueError(
                f"Dex #{national_dex} has no forms in pokemon_v2.json."
            )

        for form in species_forms:
            pokemon_id = form.get("pokemon_id")
            api_name = form.get("api_name")

            if not isinstance(pokemon_id, int) or pokemon_id < 1:
                raise ValueError(
                    f"Dex #{national_dex} has an invalid Pokémon ID."
                )
            if not isinstance(api_name, str) or not api_name:
                raise ValueError(
                    f"Dex #{national_dex} has a form without an API name."
                )
            if pokemon_id in pokemon_ids:
                raise ValueError(f"Duplicate Pokémon ID: {pokemon_id}")
            if api_name in api_names:
                raise ValueError(f"Duplicate Pokémon API name: {api_name}")

            forms.append(
                {
                    "pokemon_id": pokemon_id,
                    "api_name": api_name,
                    "name_en": form.get("name_en") or api_name,
                    "name_de": (
                        form.get("name_de")
                        or form.get("name_en")
                        or api_name
                    ),
                    "national_dex": national_dex,
                    "is_default": bool(form.get("is_default")),
                    "types": form.get("types", []),
                    "base_stats": form.get("base_stats", {}),
                    "abilities": [
                        ability.get("api_name")
                        for ability in form.get("abilities", [])
                        if (
                            isinstance(ability, dict)
                            and ability.get("api_name")
                        )
                    ],
                }
            )
            pokemon_ids.add(pokemon_id)
            api_names.add(api_name)

    forms.sort(
        key=lambda form: (
            form["national_dex"],
            not form["is_default"],
            form["pokemon_id"],
        )
    )
    return forms


def build_source_indexes(
    entries: list[dict[str, Any]],
) -> tuple[
    dict[str, dict[str, Any]],
    dict[int, list[dict[str, Any]]],
]:
    """Index one Showdown source by ID and National Dex number."""
    by_id: dict[str, dict[str, Any]] = {}
    by_dex: dict[int, list[dict[str, Any]]] = {}

    for entry in entries:
        showdown_id = entry.get("showdown_id")
        national_dex = entry.get("national_dex")

        if not isinstance(showdown_id, str) or not showdown_id:
            raise ValueError("Showdown returned a learnset without an ID.")
        if not isinstance(national_dex, int) or national_dex < 1:
            raise ValueError(
                f"Invalid National Dex number for {showdown_id}."
            )
        if showdown_id in by_id:
            raise ValueError(f"Duplicate Showdown ID: {showdown_id}")

        by_id[showdown_id] = entry
        by_dex.setdefault(national_dex, []).append(entry)

    return by_id, by_dex


def normalize_abilities(abilities: list[str]) -> tuple[str, ...]:
    """Normalize an ability collection for cross-source matching."""
    return tuple(
        sorted(normalize_showdown_id(value) for value in abilities)
    )


def matches_types_and_stats(
    form: dict[str, Any],
    candidate: dict[str, Any],
) -> bool:
    """Return whether stable mechanical fields identify the same form."""
    return (
        form["types"] == candidate.get("types")
        and form["base_stats"] == candidate.get("base_stats")
    )


def find_source_match(
    form: dict[str, Any],
    by_id: dict[str, dict[str, Any]],
    by_dex: dict[int, list[dict[str, Any]]],
    *,
    allow_stats_only_match: bool,
) -> tuple[dict[str, Any] | None, str | None]:
    """Match one PokéAPI form to a Showdown source conservatively."""
    for candidate_id in get_showdown_id_candidates(
        str(form["api_name"])
    ):
        candidate = by_id.get(candidate_id)
        if candidate is not None and candidate["national_dex"] == form["national_dex"]:
            return candidate, "id"

    dex_candidates = by_dex.get(int(form["national_dex"]), [])
    mechanical_candidates = [
        candidate
        for candidate in dex_candidates
        if matches_types_and_stats(form, candidate)
    ]

    form_abilities = normalize_abilities(list(form["abilities"]))
    exact_candidates = [
        candidate
        for candidate in mechanical_candidates
        if normalize_abilities(
            list(candidate.get("abilities", []))
        ) == form_abilities
    ]

    if exact_candidates:
        move_sets = {
            tuple(
                move["move_id"]
                for move in candidate.get("moves", [])
            )
            for candidate in exact_candidates
        }
        if len(move_sets) == 1:
            return exact_candidates[0], "mechanical"

    if allow_stats_only_match and len(mechanical_candidates) == 1:
        return mechanical_candidates[0], "mechanical"

    return None, None


def validate_move_links(
    entry: dict[str, Any],
    move_index: dict[int, str],
) -> list[int]:
    """Validate temporary Showdown move objects and return sorted IDs."""
    showdown_id = str(entry["showdown_id"])
    moves = entry.get("moves", [])
    move_ids: list[int] = []

    for move in moves:
        move_id = move.get("move_id")
        api_name = move.get("api_name")
        stored_api_name = move_index.get(move_id)

        if stored_api_name is None:
            raise ValueError(
                f"Unknown move ID {move_id} in {showdown_id}'s learnset."
            )
        if stored_api_name != api_name:
            raise ValueError(
                f"Move ID {move_id} is {api_name} in Showdown but "
                f"{stored_api_name} in moves.json."
            )
        move_ids.append(int(move_id))

    if not move_ids:
        raise ValueError(f"Empty selected learnset: {showdown_id}")
    if move_ids != sorted(move_ids):
        raise ValueError(f"Unsorted move IDs for {showdown_id}")
    if len(move_ids) != len(set(move_ids)):
        raise ValueError(f"Duplicate move IDs for {showdown_id}")
    return move_ids


def build_learnsets(
    forms: list[dict[str, Any]],
    source_entries: dict[str, list[dict[str, Any]]],
    move_index: dict[int, str],
    showdown_version: str,
    champions_legal_ids: set[int],
) -> tuple[list[dict[str, Any]], Counter[str], int, int]:
    """Select one correct movepool for every Pokédex form."""
    indexes = {
        source_key: build_source_indexes(entries)
        for source_key, entries in source_entries.items()
    }

    default_forms_by_dex = {
        int(form["national_dex"]): form
        for form in forms
        if form["is_default"]
    }
    forms_by_api_name = {
        str(form["api_name"]): form
        for form in forms
    }

    learnsets: list[dict[str, Any]] = []
    source_counts: Counter[str] = Counter()
    inherited_count = 0
    mechanical_match_count = 0

    for form in forms:
        pokemon_id = int(form["pokemon_id"])
        available_in_champions = pokemon_id in champions_legal_ids

        selected_source: dict[str, Any] | None = None
        selected_entry: dict[str, Any] | None = None
        match_method: str | None = None

        # Critical rule:
        # - legal in any supported Champions regulation -> current Champions ONLY
        # - not in any -> main-series fallbacks ONLY
        candidate_sources = (
            (CHAMPIONS_SOURCE,)
            if available_in_champions
            else FALLBACK_LEARNSET_SOURCES
        )

        for source in candidate_sources:
            source_key = str(source["key"])
            by_id, by_dex = indexes[source_key]

            selected_entry, match_method = find_source_match(
                form,
                by_id,
                by_dex,
                allow_stats_only_match=source_key != "champions",
            )

            if (
                selected_entry is None
                and source_key != "champions"
                and inherits_base_form_learnset(form)
            ):
                base_form = _matching_base_form_for_battle_form(
                    form,
                    forms_by_api_name,
                    default_forms_by_dex,
                )
                if base_form is not None:
                    base_entry, _ = find_source_match(
                        base_form,
                        by_id,
                        by_dex,
                        allow_stats_only_match=(
                            source_key != "champions"
                        ),
                    )
                    if base_entry is not None:
                        selected_entry = {
                            **base_entry,
                            "showdown_id": normalize_showdown_id(
                                str(form["api_name"])
                            ),
                            "learnset_source_id": (
                                base_entry["showdown_id"]
                            ),
                        }
                        match_method = "base-form"

            if selected_entry is not None:
                selected_source = source
                break

        base_record: dict[str, Any] = {
            "pokemon_id": form["pokemon_id"],
            "api_name": form["api_name"],
            "name_en": form["name_en"],
            "name_de": form["name_de"],
            "national_dex": form["national_dex"],
            "is_default": form["is_default"],
        }

        if available_in_champions and (
            selected_source is None or selected_entry is None
        ):
            raise ValueError(
                f"{form['api_name']} (pokemon_id={pokemon_id}) is legal "
                "in a supported Champions regulation but no current Champions "
                "learnset could be matched. No fallback was used."
            )

        if selected_source is None or selected_entry is None:
            base_record.update(
                {
                    "showdown_id": normalize_showdown_id(
                        str(form["api_name"])
                    ),
                    "learnset_source_id": None,
                    "available_in_champions": False,
                    "learnset_source": None,
                    "source_generation": None,
                    "is_fallback": False,
                    "move_ids": [],
                    "note": NO_CURRENT_LEARNSET_NOTE,
                    "source": None,
                }
            )
            source_counts["none"] += 1
        else:
            move_ids = validate_move_links(
                selected_entry,
                move_index,
            )
            source_key = str(selected_source["key"])

            base_record.update(
                {
                    "showdown_id": selected_entry["showdown_id"],
                    "learnset_source_id": (
                        selected_entry["learnset_source_id"]
                    ),
                    "available_in_champions": (
                        available_in_champions
                    ),
                    "learnset_source": source_key,
                    "source_generation": (
                        selected_source["generation"]
                    ),
                    "is_fallback": (
                        selected_source["is_fallback"]
                    ),
                    "move_ids": move_ids,
                    "note": None,
                    "source": {
                        "database": "pokemon-showdown",
                        "version": showdown_version,
                        "commit": showdown_version.removeprefix("git-"),
                        "mod": selected_source["showdown_mod"],
                        "resolver": ("Dex.species.getMovePool" if source_key == "champions"
                                     else "generation-filtered learnset"),
                    },
                }
            )
            source_counts[source_key] += 1
            inherited_count += (
                selected_entry["showdown_id"]
                != selected_entry["learnset_source_id"]
            )
            mechanical_match_count += (
                match_method == "mechanical"
            )

        learnsets.append(base_record)

    validate_complete_learnsets(
        learnsets,
        forms,
        champions_legal_ids,
    )

    return (
        learnsets,
        source_counts,
        inherited_count,
        mechanical_match_count,
    )


def validate_complete_learnsets(
    learnsets: list[dict[str, Any]],
    forms: list[dict[str, Any]],
    champions_legal_ids: set[int],
) -> None:
    """Verify one-to-one form coverage and source invariants."""
    if len(learnsets) != len(forms):
        raise ValueError(
            "Not every pokemon_v2.json form has one learnset."
        )

    expected_ids = {form["pokemon_id"] for form in forms}
    actual_ids = [entry["pokemon_id"] for entry in learnsets]

    if len(actual_ids) != len(set(actual_ids)):
        raise ValueError(
            "learnsets.json contains duplicate Pokémon IDs."
        )
    if set(actual_ids) != expected_ids:
        raise ValueError(
            "learnsets.json does not match pokemon_v2.json."
        )

    for entry in learnsets:
        pokemon_id = int(entry["pokemon_id"])
        source_key = entry["learnset_source"]
        move_ids = entry["move_ids"]
        expected_champions = pokemon_id in champions_legal_ids

        if (
            bool(entry["available_in_champions"])
            != expected_champions
        ):
            raise ValueError(
                f"Wrong Champions availability for "
                f"{entry['api_name']}."
            )

        if source_key is None:
            if expected_champions:
                raise ValueError(
                    f"Champions-legal Pokémon has no learnset: "
                    f"{entry['api_name']}"
                )
            if move_ids or entry["source"] is not None:
                raise ValueError(
                    f"Source-less entry contains data: "
                    f"{entry['api_name']}"
                )
            if entry["note"] != NO_CURRENT_LEARNSET_NOTE:
                raise ValueError(
                    f"Missing no-learnset note: "
                    f"{entry['api_name']}"
                )
            continue

        source = SOURCE_BY_KEY.get(source_key)
        if source is None:
            raise ValueError(
                f"Unknown learnset source for "
                f"{entry['api_name']}: {source_key}"
            )
        if not move_ids or entry["source"] is None:
            raise ValueError(
                f"Incomplete learnset entry: "
                f"{entry['api_name']}"
            )
        if entry["source"]["mod"] != source["showdown_mod"]:
            raise ValueError(
                f"Wrong source mod for {entry['api_name']}."
            )

        if expected_champions:
            if source_key != "champions":
                raise ValueError(
                    f"Champions-legal Pokémon fell back to "
                    f"{source_key}: {entry['api_name']}"
                )
        elif source_key == "champions":
            raise ValueError(
                f"Pokémon outside all supported regulations incorrectly uses Champions "
                f"learnset: {entry['api_name']}"
            )

        if entry["is_fallback"] != source["is_fallback"]:
            raise ValueError(
                f"Wrong fallback flag for {entry['api_name']}."
            )


def import_learnsets(snapshot: dict[str, Any], *, apply: bool = False,
                     data_directory: Path = DATA_DIRECTORY, cache_directory: Path | None = None):
    if __package__:
        from .import_learnset_showdown import import_learnsets as migrate, CACHE
    else:
        from import_learnset_showdown import import_learnsets as migrate, CACHE
    return migrate(snapshot, apply=apply, data_directory=data_directory,
                   cache_directory=cache_directory if cache_directory is not None else CACHE)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--snapshot", type=Path, help="Local snapshot including resolved learnset_sources")
    source.add_argument("--ref", help="Download/cache Showdown Git ref via shared snapshot importer")
    parser.add_argument("--apply", action="store_true", help="Write validated offline learnset catalog")
    return parser.parse_args()


def main() -> None:
    args = parse_arguments()
    if __package__:
        from .showdown_data import load_snapshot
        from .import_learnset_showdown import CACHE
    else:
        from showdown_data import load_snapshot
        from import_learnset_showdown import CACHE
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8")) if args.snapshot else load_snapshot(args.ref)
    try:
        _, report = import_learnsets(snapshot, apply=args.apply)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    print("Cordy's Lab learnset importer — v5 (step 3e)")
    print(json.dumps({key: value for key, value in report.items()
                      if key not in {"changes", "forms_without_learnsets"}}, ensure_ascii=False, indent=2))
    print("Applied validated catalog." if args.apply else "Preview validated; production files unchanged.")
    print(f"Report: {CACHE / 'learnsets_import_report.json'}")


if __name__ == "__main__":
    main()
