"""Cordy's Lab Pokémon importer — version 9.

Stage-aware HOME sprite downloads; Showdown-first migration for existing catalog identities; legacy PokéAPI helpers
retained for fallback and compatibility. Preview by default.

Previous implementation:

Version 7: curated form names, explicit cosmetic-form retention, Champions-
specific ability fallbacks, and resilient weight imports from PokéAPI with a
Pokémon Showdown fallback.

This importer writes the shared nested Pokémon dataset used by all
Cordy's Lab applications.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


API_BASE_URL = "https://pokeapi.co/api/v2"
SHOWDOWN_POKEDEX_URL = (
    "https://play.pokemonshowdown.com/data/pokedex.json"
)
PROJECT_DIRECTORY = Path(__file__).resolve().parent.parent
DATA_DIRECTORY = PROJECT_DIRECTORY / "data"
OUTPUT_FILE = DATA_DIRECTORY / "pokemon_v2.json"
PREVIEW_OUTPUT_FILE = DATA_DIRECTORY / "pokemon_v2_preview.json"

SPRITE_DIRECTORY = PROJECT_DIRECTORY / "assets" / "sprites" / "home"
NORMAL_SPRITE_DIRECTORY = SPRITE_DIRECTORY / "normal"
SHINY_SPRITE_DIRECTORY = SPRITE_DIRECTORY / "shiny"

REQUEST_TIMEOUT_SECONDS = 30

STAT_NAMES = {
    "hp": "hp",
    "attack": "atk",
    "defense": "def",
    "special-attack": "spa",
    "special-defense": "spd",
    "speed": "spe",
}

STAT_KEY_ORDER = ("hp", "atk", "def", "spa", "spd", "spe")


# Full display-name overrides for forms whose upstream labels are incomplete,
# misleading, or redundant. Values are: (English name, German name).
FORM_DISPLAY_NAME_OVERRIDES = {
    "calyrex-ice": (
        "Calyrex (Ice Rider)",
        "Coronospa (Schimmelreiter)",
    ),
    "calyrex-shadow": (
        "Calyrex (Shadow Rider)",
        "Coronospa (Rappenreiter)",
    ),
    "tauros-paldea-combat-breed": (
        "Tauros (Paldean Form (Combat Breed))",
        "Paldea-Tauros",
    ),
    "tauros-paldea-blaze-breed": (
        "Tauros (Paldean Form (Blaze Breed))",
        "Paldea-Tauros (Flammenvariante)",
    ),
    "tauros-paldea-aqua-breed": (
        "Tauros (Paldean Form (Aqua Breed))",
        "Paldea-Tauros (Flutenvariante)",
    ),
    "absol-mega-z": (
        "Absol (Mega Z)",
        "Absol (Mega Z)",
    ),
    "garchomp-mega-z": (
        "Garchomp (Mega Z)",
        "Knakrack (Mega Z)",
    ),
    "lucario-mega-z": (
        "Lucario (Mega Z)",
        "Lucario (Mega Z)",
    ),

    # Meowstic / Psiaugon.
    "meowstic-male": (
        "Meowstic (Male)",
        "Psiaugon (Männlich)",
    ),
    "meowstic-female": (
        "Meowstic (Female)",
        "Psiaugon (Weiblich)",
    ),

    # Hoopa.
    "hoopa-unbound": (
        "Hoopa (Unbound)",
        "Hoopa (Entfesselt)",
    ),

    # Eiscue / Kubuin.
    "eiscue-ice": (
        "Eiscue (Ice Face)",
        "Kubuin (Tiefkühlkopf)",
    ),
    "eiscue-noice": (
        "Eiscue (Noice Face)",
        "Kubuin (Wohlfühlkopf)",
    ),
}


# PokéAPI currently exposes some new Champions forms without abilities.
# These overrides keep the generated Pokémon catalog complete even before
# PokéAPI adds the corresponding form data.
FORM_ABILITY_OVERRIDES: dict[str, tuple[dict[str, Any], ...]] = {
    "baxcalibur-mega": (
        {
            "api_name": "thermal-exchange",
            "name_en": "Thermal Exchange",
            "name_de": "Thermowandel",
            "is_hidden": False,
            "slot": 1,
        },
    ),
    "lucario-mega-z": (
        {
            "api_name": "aura-guard",
            "name_en": "Aura Guard",
            "name_de": "Auraschutz",
            "is_hidden": False,
            "slot": 1,
        },
    ),
}


# Use the numeric PokéAPI ID as a second key in case a form name is normalized
# differently by the API.
FORM_ABILITY_OVERRIDES_BY_ID: dict[int, tuple[dict[str, Any], ...]] = {
    10325: FORM_ABILITY_OVERRIDES["baxcalibur-mega"],
    10310: FORM_ABILITY_OVERRIDES["lucario-mega-z"],
}


# Let's Go partner forms are intentionally omitted from the shared Pokédex.
EXCLUDED_VARIETY_API_NAMES = {
    "pikachu-partner",
    "eevee-partner",
}


# Keep these visually distinct form families as separate Pokédex entries even
# when two forms are mechanically identical.
FORCE_KEEP_VARIETY_PREFIXES = (
    "squawkabilly-",
    "tatsugiri-",
)


# Consistent labels for common form suffixes used by PokéAPI.
# Order: English, German.
FORM_LABELS = {
    "male": ("Male", "Männlich"),
    "female": ("Female", "Weiblich"),
    "small": ("Small", "Klein"),
    "average": ("Average", "Normal"),
    "large": ("Large", "Groß"),
    "super": ("Super", "Extragroß"),
    "normal": ("Normal", "Normal"),
    "attack": ("Attack", "Angriff"),
    "defense": ("Defense", "Verteidigung"),
    "speed": ("Speed", "Initiative"),
    "mega": ("Mega", "Mega"),
    "mega-x": ("Mega X", "Mega X"),
    "mega-y": ("Mega Y", "Mega Y"),
    "primal": ("Primal", "Proto"),
    "alola": ("Alola", "Alola"),
    "galar": ("Galar", "Galar"),
    "hisui": ("Hisui", "Hisui"),
    "paldea": ("Paldea", "Paldea"),
    "altered": ("Altered", "Wandel"),
    "origin": ("Origin", "Urform"),
    "land": ("Land", "Land"),
    "sky": ("Sky", "Zenit"),
    "standard": ("Standard", "Standard"),
    "zen": ("Zen", "Trance"),
    "galar-standard": ("Galar Standard", "Galar-Standard"),
    "galar-zen": ("Galar Zen", "Galar-Trance"),
    "incarnate": ("Incarnate", "Inkarnation"),
    "therian": ("Therian", "Tiergeist"),
    "black": ("Black", "Schwarz"),
    "white": ("White", "Weiß"),
    "shield": ("Shield", "Schild"),
    "blade": ("Blade", "Klinge"),
    "midday": ("Midday", "Tag"),
    "midnight": ("Midnight", "Nacht"),
    "dusk": ("Dusk", "Zwielicht"),
    "solo": ("Solo", "Einzel"),
    "school": ("School", "Schwarm"),
    "meteor": ("Meteor", "Meteor"),
    "core": ("Core", "Kern"),
    "ice": ("Ice Face", "Eisgesicht"),
    "noice": ("Noice Face", "Noice-Gesicht"),
    "zero": ("Zero", "Alltag"),
    "hero": ("Hero", "Held"),
    "amped": ("Amped", "Hoch"),
    "low-key": ("Low Key", "Tief"),
    "full-belly": ("Full Belly", "Vollmagen"),
    "hangry": ("Hangry", "Kohldampf"),
    "single-strike": ("Single Strike", "Fokussierter Stil"),
    "rapid-strike": ("Rapid Strike", "Fließender Stil"),
    "chest": ("Chest", "Truhe"),
    "roaming": ("Roaming", "Wander"),
    "bloodmoon": ("Bloodmoon", "Blutmond"),
    "terastal": ("Terastal", "Terakristall"),
    "stellar": ("Stellar", "Stellar"),
}


def create_session() -> requests.Session:
    """Create a session that retries temporary PokéAPI errors."""
    retry = Retry(
        total=5,
        connect=5,
        read=5,
        backoff_factor=0.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
    )
    adapter = HTTPAdapter(max_retries=retry)

    api_session = requests.Session()
    api_session.headers.update(
        {"User-Agent": "Cordys-Lab-Pokedex/0.1"}
    )
    api_session.mount("https://", adapter)
    return api_session


session = create_session()


@lru_cache(maxsize=None)
def get_json(url: str) -> dict[str, Any]:
    """Load and cache one JSON resource."""
    response = session.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


@dataclass(slots=True)
class WeightImportReport:
    """Track the source and completeness of imported Pokémon weights."""

    pokeapi_count: int = 0
    showdown_count: int = 0
    missing: list[str] = field(default_factory=list)

    def record(self, api_name: str, source: str | None) -> None:
        if source == "PokeAPI":
            self.pokeapi_count += 1
        elif source == "Showdown":
            self.showdown_count += 1
        elif api_name not in self.missing:
            self.missing.append(api_name)


_showdown_warning_printed = False


@lru_cache(maxsize=1)
def get_showdown_pokedex() -> dict[str, Any] | None:
    """Load Showdown's structured Pokédex data for weight fallbacks."""
    global _showdown_warning_printed

    try:
        return get_json(SHOWDOWN_POKEDEX_URL)
    except (requests.RequestException, ValueError) as error:
        if not _showdown_warning_printed:
            print(
                "  Warning: could not load Pokémon Showdown weight fallback: "
                f"{error}"
            )
            _showdown_warning_printed = True
        return None


def get_showdown_id(api_name: str) -> str:
    """Convert a PokéAPI form identifier to Showdown's compact ID."""
    return re.sub(r"[^a-z0-9]", "", api_name.casefold())


def get_showdown_weight_kg(api_name: str) -> float | None:
    """Return a form's Showdown weight, if Showdown has one."""
    pokedex = get_showdown_pokedex()
    if pokedex is None:
        return None

    entry = pokedex.get(get_showdown_id(api_name))
    if not isinstance(entry, dict):
        return None

    value = entry.get("weightkg")
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or value <= 0
    ):
        return None

    return round(float(value), 1)


def get_resource_id(resource: dict[str, Any] | None) -> int | None:
    """Extract the numeric PokéAPI ID from a named API resource."""
    if not isinstance(resource, dict):
        return None

    url = resource.get("url")
    if not isinstance(url, str) or not url:
        return None

    try:
        return int(url.rstrip("/").rsplit("/", 1)[-1])
    except ValueError as error:
        raise ValueError(f"Invalid PokéAPI resource URL: {url}") from error


def get_localized_name(
    entries: list[dict[str, Any]],
    language: str,
) -> str:
    """Return a localized name from a PokéAPI names list."""
    for entry in entries:
        if entry.get("language", {}).get("name") == language:
            return entry.get("name", "")
    return ""


def format_api_name(api_name: str) -> str:
    """Turn a PokéAPI identifier into a readable fallback label."""
    return " ".join(
        part.upper() if part in {"x", "y"} else part.capitalize()
        for part in api_name.split("-")
    )


def get_species_names(
    species_data: dict[str, Any],
) -> tuple[str, str]:
    """Return the English and German species names."""
    name_en = (
        get_localized_name(species_data.get("names", []), "en")
        or format_api_name(species_data["name"])
    )
    name_de = (
        get_localized_name(species_data.get("names", []), "de")
        or name_en
    )
    return name_en, name_de


def get_api_form_suffix(
    species_api_name: str,
    pokemon_api_name: str,
) -> str:
    """Extract the form suffix from a Pokémon API name."""
    prefix = f"{species_api_name}-"
    if pokemon_api_name.startswith(prefix):
        return pokemon_api_name[len(prefix):]
    return ""


def load_form_data(
    pokemon_data: dict[str, Any],
) -> dict[str, Any]:
    """Load the first PokemonForm resource for localized form names."""
    forms = pokemon_data.get("forms", [])
    if not forms:
        return {}

    form_url = forms[0].get("url")
    if not form_url:
        return {}

    try:
        return get_json(form_url)
    except requests.RequestException as error:
        # Form labels are optional. The API suffix remains a safe fallback.
        print(
            "  Warning: could not load localized form name for "
            f"{pokemon_data['name']}: {error}"
        )
        return {}


def get_form_labels(
    species_data: dict[str, Any],
    pokemon_data: dict[str, Any],
) -> tuple[str, str]:
    """Return short English and German labels for one form."""
    suffix = get_api_form_suffix(
        species_data["name"],
        pokemon_data["name"],
    )
    if not suffix:
        return "", ""

    predefined_labels = FORM_LABELS.get(suffix)
    if predefined_labels:
        return predefined_labels

    form_data = load_form_data(pokemon_data)
    form_names = form_data.get("form_names", [])

    fallback = format_api_name(suffix)
    name_en = get_localized_name(form_names, "en") or fallback
    name_de = get_localized_name(form_names, "de") or name_en
    return name_en, name_de


def get_dynamic_form_display_name_override(
    api_name: str,
) -> tuple[str, str] | None:
    """Return curated names for form families with variable API suffixes."""
    tokens = set(api_name.split("-"))

    # Mega Meowstic has one shared Mega form.
    if api_name.startswith("meowstic-") and "mega" in tokens:
        return (
            "Meowstic (Mega)",
            "Psiaugon (Mega)",
        )

    # Squawkabilly / Krawalloro: retain and name all four plumages.
    if api_name.startswith("squawkabilly-"):
        plumage_names = {
            "green": ("Green Plumage", "Grüngefiedert"),
            "blue": ("Blue Plumage", "Blaugefiedert"),
            "yellow": ("Yellow Plumage", "Gelbgefiedert"),
            "white": ("White Plumage", "Weißgefiedert"),
        }
        for token, (name_en, name_de) in plumage_names.items():
            if token in tokens:
                return (
                    f"Squawkabilly ({name_en})",
                    f"Krawalloro ({name_de})",
                )

    # Tatsugiri / Nigiragi: retain all three base forms and all three Mega
    # forms. Token order is ignored so this also tolerates upstream renames.
    if api_name.startswith("tatsugiri-"):
        form_names = {
            "curly": ("Curly Form", "Gebogene Form"),
            "droopy": ("Droopy Form", "Hängende Form"),
            "stretchy": ("Stretchy Form", "Gestreckte Form"),
        }
        for token, (name_en, name_de) in form_names.items():
            if token not in tokens:
                continue

            if "mega" in tokens:
                return (
                    f"Tatsugiri (Mega {name_en})",
                    f"Nigiragi (Mega {name_de})",
                )

            return (
                f"Tatsugiri ({name_en})",
                f"Nigiragi ({name_de})",
            )

    return None


def get_form_display_names(
    species_data: dict[str, Any],
    pokemon_data: dict[str, Any],
    distinguish_form: bool,
) -> tuple[str, str]:
    """Build full English and German display names for one variety."""
    api_name = str(pokemon_data.get("name", ""))
    override = FORM_DISPLAY_NAME_OVERRIDES.get(api_name)
    if override is not None:
        return override

    dynamic_override = get_dynamic_form_display_name_override(api_name)
    if dynamic_override is not None:
        return dynamic_override

    species_name_en, species_name_de = get_species_names(species_data)
    if not distinguish_form:
        return species_name_en, species_name_de

    form_name_en, form_name_de = get_form_labels(
        species_data,
        pokemon_data,
    )
    if not form_name_en:
        return species_name_en, species_name_de

    return (
        f"{species_name_en} ({form_name_en})",
        f"{species_name_de} ({form_name_de})",
    )


def get_base_stats(pokemon_data: dict[str, Any]) -> dict[str, int]:
    """Convert PokéAPI stat names to the six project stat keys."""
    base_stats = {
        STAT_NAMES[stat["stat"]["name"]]: stat["base_stat"]
        for stat in pokemon_data.get("stats", [])
        if stat.get("stat", {}).get("name") in STAT_NAMES
    }

    if set(base_stats) != set(STAT_NAMES.values()):
        raise ValueError(
            f"Incomplete base stats for {pokemon_data['name']}: "
            f"{sorted(base_stats)}"
        )
    return base_stats


def get_weight_kg(pokemon_data: dict[str, Any]) -> float | None:
    """Convert PokéAPI's hectogram weight to kilograms when available."""
    value = pokemon_data.get("weight")
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or value <= 0
    ):
        return None
    return round(float(value) / 10, 1)


def resolve_weight_kg(
    pokemon_data: dict[str, Any],
) -> tuple[float | None, str | None]:
    """Resolve a form's weight and identify the source used.

    PokéAPI is preferred. Pokémon Showdown is used only when PokéAPI does
    not provide a usable value, so the importer remains useful for new or
    incomplete upstream forms without silently inventing data.
    """
    api_name = str(pokemon_data.get("name", ""))
    pokeapi_weight = get_weight_kg(pokemon_data)
    if pokeapi_weight is not None:
        return pokeapi_weight, "PokeAPI"

    showdown_weight = get_showdown_weight_kg(api_name)
    if showdown_weight is not None:
        return showdown_weight, "Showdown"

    return None, None


def get_types(pokemon_data: dict[str, Any]) -> list[str]:
    """Return the form's type identifiers in slot order."""
    return [
        entry["type"]["name"]
        for entry in sorted(
            pokemon_data.get("types", []),
            key=lambda item: item["slot"],
        )
    ]


def get_abilities(
    pokemon_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Return abilities with DE/EN names and hidden-ability flags."""
    form_api_name = str(pokemon_data.get("name", "")).casefold()
    override = FORM_ABILITY_OVERRIDES.get(form_api_name)
    if override is None:
        pokemon_id = pokemon_data.get("id")
        if isinstance(pokemon_id, int):
            override = FORM_ABILITY_OVERRIDES_BY_ID.get(pokemon_id)
    if override is not None:
        return [dict(ability) for ability in override]

    abilities = []

    for entry in sorted(
        pokemon_data.get("abilities", []),
        key=lambda item: item["slot"],
    ):
        ability_resource = entry["ability"]

        try:
            ability_data = get_json(ability_resource["url"])
        except requests.exceptions.HTTPError as error:
            if error.response is None or error.response.status_code != 404:
                raise

            print(
                f"  Warning: Missing ability data for "
                f"{pokemon_data['name']}: "
                f"{ability_resource['name']}"
            )
            ability_data = {"names": []}

        api_name = ability_resource["name"]

        name_en = (
            get_localized_name(ability_data.get("names", []), "en")
            or format_api_name(api_name)
        )
        name_de = (
            get_localized_name(ability_data.get("names", []), "de")
            or name_en
        )

        abilities.append(
            {
                "api_name": api_name,
                "name_en": name_en,
                "name_de": name_de,
                "is_hidden": entry["is_hidden"],
                "slot": entry["slot"],
            }
        )

    return abilities


def get_mechanical_signature(
    pokemon_data: dict[str, Any],
) -> tuple[Any, ...]:
    """Return the fields that make a variety relevant to our battle tools.

    PokéAPI also exposes costume, Totem and other special varieties that are
    mechanically identical to another variety of the same species. They do
    not need separate records in the Champions Pokédex. Regional and other
    meaningful forms remain distinct when their types, stats or abilities
    differ.
    """
    base_stats = get_base_stats(pokemon_data)
    stats_signature = tuple(
        base_stats[stat_name]
        for stat_name in STAT_KEY_ORDER
    )
    types_signature = tuple(get_types(pokemon_data))
    abilities_signature = tuple(
        (
            entry["ability"]["name"],
            entry["is_hidden"],
            entry["slot"],
        )
        for entry in sorted(
            pokemon_data.get("abilities", []),
            key=lambda item: item["slot"],
        )
    )

    return (
        stats_signature,
        types_signature,
        abilities_signature,
    )


def select_distinct_varieties(
    species_data: dict[str, Any],
) -> tuple[
    list[tuple[dict[str, Any], dict[str, Any]]],
    list[tuple[str, str]],
]:
    """Keep one representative of each mechanical variety.

    The default variety is considered first. Remaining varieties are ordered
    by PokéAPI ID, so an ordinary form such as ``raticate-alola`` is retained
    before its later duplicate ``raticate-totem-alola``.
    """
    loaded_varieties = [
        (variety, get_json(variety["pokemon"]["url"]))
        for variety in species_data.get("varieties", [])
    ]
    loaded_varieties.sort(
        key=lambda item: (
            not item[0]["is_default"],
            item[1]["id"],
        )
    )

    retained_varieties = []
    for variety, pokemon_data in loaded_varieties:
        api_name = str(pokemon_data.get("name", ""))
        if api_name in EXCLUDED_VARIETY_API_NAMES:
            print(
                f"  Excluding {api_name}: partner form not used "
                "in the Cordy's Lab Pokédex"
            )
            continue
        retained_varieties.append((variety, pokemon_data))

    loaded_varieties = retained_varieties

    selected = []
    skipped = []
    representatives: dict[tuple[Any, ...], str] = {}

    for variety, pokemon_data in loaded_varieties:
        api_name = str(pokemon_data.get("name", ""))

        if api_name.startswith(FORCE_KEEP_VARIETY_PREFIXES):
            selected.append((variety, pokemon_data))
            continue

        signature = get_mechanical_signature(pokemon_data)
        representative_name = representatives.get(signature)

        if representative_name is not None:
            skipped.append(
                (pokemon_data["name"], representative_name)
            )
            continue

        representatives[signature] = pokemon_data["name"]
        selected.append((variety, pokemon_data))

    return selected, skipped


def get_home_sprite_urls(
    pokemon_data: dict[str, Any],
) -> tuple[str | None, str | None]:
    """Return normal and shiny HOME sprite URLs."""
    home_sprites = (
        pokemon_data.get("sprites", {})
        .get("other", {})
        .get("home", {})
    )
    return (
        home_sprites.get("front_default"),
        home_sprites.get("front_shiny"),
    )


def download_sprite(
    url: str | None,
    destination: Path,
    *,
    project_directory: Path = PROJECT_DIRECTORY,
) -> str | None:
    """Download an original HOME sprite and return its project path."""
    if not url:
        return None

    destination.parent.mkdir(parents=True, exist_ok=True)

    if not destination.exists():
        response = session.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        destination.write_bytes(response.content)

    return destination.relative_to(project_directory).as_posix()


def build_form(
    species_data: dict[str, Any],
    variety: dict[str, Any],
    pokemon_data: dict[str, Any],
    distinguish_form: bool,
    weight_report: WeightImportReport | None = None,
) -> dict[str, Any]:
    """Build one nested form entry."""
    name_en, name_de = get_form_display_names(
        species_data,
        pokemon_data,
        distinguish_form,
    )

    normal_url, shiny_url = get_home_sprite_urls(pokemon_data)
    filename = f"{pokemon_data['name']}.png"
    weight_kg, weight_source = resolve_weight_kg(pokemon_data)
    if weight_report is not None:
        weight_report.record(pokemon_data["name"], weight_source)

    return {
        "pokemon_id": pokemon_data["id"],
        "api_name": pokemon_data["name"],
        "name_en": name_en,
        "name_de": name_de,
        "is_default": variety["is_default"],
        "types": get_types(pokemon_data),
        "base_stats": get_base_stats(pokemon_data),
        "weight_kg": weight_kg,
        "abilities": get_abilities(pokemon_data),
        "sprites": {
            "home": download_sprite(
                normal_url,
                NORMAL_SPRITE_DIRECTORY / filename,
            ),
            "home_shiny": download_sprite(
                shiny_url,
                SHINY_SPRITE_DIRECTORY / filename,
            ),
        },
    }


def build_species(
    species_data: dict[str, Any],
    weight_report: WeightImportReport | None = None,
) -> tuple[dict[str, Any], int]:
    """Build one National Pokédex entry with all its varieties."""
    varieties = species_data.get("varieties", [])
    if not varieties:
        raise ValueError(
            f"Species {species_data['name']} has no varieties."
        )

    selected_varieties, skipped_varieties = select_distinct_varieties(
        species_data
    )

    for skipped_name, representative_name in skipped_varieties:
        print(
            f"  Skipping {skipped_name}: mechanically identical to "
            f"{representative_name}"
        )

    name_en, name_de = get_species_names(species_data)
    distinguish_form = len(selected_varieties) > 1

    forms = [
        build_form(
            species_data,
            variety,
            pokemon_data,
            distinguish_form,
            weight_report,
        )
        for variety, pokemon_data in selected_varieties
    ]
    forms.sort(
        key=lambda form: (
            not form["is_default"],
            form["pokemon_id"],
        )
    )

    return (
        {
            "dex": species_data["id"],
            "api_name": species_data["name"],
            "name_en": name_en,
            "name_de": name_de,
            "evolves_from_species_id": get_resource_id(
                species_data.get("evolves_from_species")
            ),
            "forms": forms,
        },
        len(skipped_varieties),
    )


def validate_pokemon_data(pokemon_list: list[dict[str, Any]]) -> None:
    """Reject duplicate or incomplete entries before writing the file."""
    dex_numbers: set[int] = set()
    pokemon_ids: set[int] = set()
    api_names: set[str] = set()

    for species in pokemon_list:
        dex_number = species["dex"]
        if dex_number in dex_numbers:
            raise ValueError(f"Duplicate National Dex number: {dex_number}")
        dex_numbers.add(dex_number)

        parent_species_id = species.get("evolves_from_species_id")
        if parent_species_id is not None and not isinstance(parent_species_id, int):
            raise ValueError(
                f"Invalid evolves_from_species_id for Dex #{dex_number}: "
                f"{parent_species_id!r}"
            )

        forms = species.get("forms", [])
        if not forms:
            raise ValueError(f"No forms stored for Dex #{dex_number}")

        default_count = sum(form["is_default"] for form in forms)
        if default_count != 1:
            raise ValueError(
                f"Dex #{dex_number} has {default_count} default forms."
            )

        for form in forms:
            pokemon_id = form["pokemon_id"]
            api_name = form["api_name"]

            if pokemon_id in pokemon_ids:
                raise ValueError(f"Duplicate Pokémon ID: {pokemon_id}")
            if api_name in api_names:
                raise ValueError(f"Duplicate API name: {api_name}")

            weight_kg = form.get("weight_kg")
            if (
                weight_kg is not None
                and (
                    not isinstance(weight_kg, (int, float))
                    or isinstance(weight_kg, bool)
                    or weight_kg <= 0
                )
            ):
                raise ValueError(
                    f"Invalid weight_kg for {api_name}: {weight_kg!r}"
                )

            pokemon_ids.add(pokemon_id)
            api_names.add(api_name)


def write_json_atomically(
    data: list[dict[str, Any]],
    output_file: Path,
) -> None:
    """Write complete JSON first, then replace the target in one step."""
    output_file.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = output_file.with_name(
        f"{output_file.stem}.tmp{output_file.suffix}"
    )

    with temporary_file.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=4)
        file.write("\n")

    temporary_file.replace(output_file)


def import_pokemon(
    limit: int | None = None,
) -> tuple[Path, int, int, int, WeightImportReport]:
    """Load the Pokédex and return output path plus import statistics."""
    species_index = get_json(
        f"{API_BASE_URL}/pokemon-species?limit=10000&offset=0"
    )
    species_resources = species_index["results"]

    if limit is not None:
        if limit < 1:
            raise ValueError("--limit must be at least 1.")
        species_resources = species_resources[:limit]

    pokemon_list = []
    skipped_form_count = 0
    weight_report = WeightImportReport()
    species_total = len(species_resources)

    for position, species_resource in enumerate(species_resources, start=1):
        print(
            f"Loading species {position}/{species_total}: "
            f"{species_resource['name']}"
        )
        species_data = get_json(species_resource["url"])
        species_entry, skipped_count = build_species(
            species_data,
            weight_report,
        )
        pokemon_list.append(species_entry)
        skipped_form_count += skipped_count

    pokemon_list.sort(key=lambda species: species["dex"])
    validate_pokemon_data(pokemon_list)

    output_file = PREVIEW_OUTPUT_FILE if limit is not None else OUTPUT_FILE
    write_json_atomically(pokemon_list, output_file)

    form_count = sum(len(species["forms"]) for species in pokemon_list)
    return (
        output_file,
        len(pokemon_list),
        form_count,
        skipped_form_count,
        weight_report,
    )


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Import nested Pokémon, evolution, form, type, stat, ability "
            "and sprite data from PokéAPI."
        )
    )
    parser.add_argument(
        "--limit",
        type=int,
        help=(
            "Import only the first N species and write "
            "pokemon_v2_preview.json."
        ),
    )
    return parser.parse_args()


def main() -> None:
    arguments = parse_arguments()
    (
        output_file,
        species_count,
        form_count,
        skipped_form_count,
        weight_report,
    ) = import_pokemon(limit=arguments.limit)

    print()
    print(
        f"Done! Imported {species_count} species "
        f"with {form_count} forms."
    )
    print(
        f"Skipped {skipped_form_count} mechanically identical forms."
    )
    print(
        "Weights: "
        f"{weight_report.pokeapi_count} from PokéAPI, "
        f"{weight_report.showdown_count} from Showdown, "
        f"{len(weight_report.missing)} missing."
    )
    if weight_report.missing:
        print("Forms without a resolved weight:")
        for api_name in weight_report.missing:
            print(f"  - {api_name}")
    print(f"Saved to: {output_file}")



# Version 8 migration: Showdown is authoritative for mechanical values. The
# existing catalog is an identity registry, not a source of competing stats.
SHOWDOWN_ALIASES = {
    'tauros-paldea-combat-breed':'taurospaldeacombat', 'tauros-paldea-blaze-breed':'taurospaldeablaze', 'tauros-paldea-aqua-breed':'taurospaldeaaqua',
    'deoxys-normal':'deoxys','wormadam-plant':'wormadam','giratina-altered':'giratina','shaymin-land':'shaymin','basculin-red-striped':'basculin','darmanitan-standard':'darmanitan','darmanitan-galar-standard':'darmanitangalar',
    'frillish-male':'frillish','jellicent-male':'jellicent','tornadus-incarnate':'tornadus','thundurus-incarnate':'thundurus','landorus-incarnate':'landorus','keldeo-ordinary':'keldeo','meloetta-aria':'meloetta','greninja-battle-bond':'greninjabond','pyroar-male':'pyroar',
    'meowstic-male':'meowstic','meowstic-female':'meowsticf','meowstic-male-mega':'meowsticmmega','meowstic-female-mega':'meowsticfmega','aegislash-shield':'aegislash','pumpkaboo-average':'pumpkaboo','gourgeist-average':'gourgeist',
    'zygarde-50':'zygarde','zygarde-10-power-construct':'zygarde10','zygarde-50-power-construct':'zygarde','oricorio-baile':'oricorio','rockruff-own-tempo':'rockruffdusk','lycanroc-midday':'lycanroc','wishiwashi-solo':'wishiwashi','minior-red-meteor':'miniormeteor','minior-red':'minior','mimikyu-disguised':'mimikyu',
    'necrozma-dusk':'necrozmaduskmane','necrozma-dawn':'necrozmadawnwings','toxtricity-amped':'toxtricity','eiscue-ice':'eiscue','indeedee-male':'indeedee','indeedee-female':'indeedeef','morpeko-full-belly':'morpeko','urshifu-single-strike':'urshifu','basculegion-male':'basculegion','basculegion-female':'basculegionf','enamorus-incarnate':'enamorus','oinkologne-male':'oinkologne','oinkologne-female':'oinkolognef',
    'maushold-family-of-four':'mausholdfour','maushold-family-of-three':'maushold','squawkabilly-green-plumage':'squawkabilly','squawkabilly-blue-plumage':'squawkabillyblue','squawkabilly-yellow-plumage':'squawkabillyyellow','squawkabilly-white-plumage':'squawkabillywhite','palafin-zero':'palafin','tatsugiri-curly':'tatsugiri','dudunsparce-two-segment':'dudunsparce','ogerpon-wellspring-mask':'ogerponwellspring','ogerpon-hearthflame-mask':'ogerponhearthflame','ogerpon-cornerstone-mask':'ogerponcornerstone',
}
# Showdown merges alternate abilities into S slots. Cordy's Lab stores the
# alternate forms separately. Do not duplicate those abilities on base forms.
SEPARATE_SPECIAL_ABILITIES = {'greninja','zygarde','zygarde-50','zygarde-10','rockruff'}

# Existing catalog omissions at the migration baseline. Do not silently add
# historical costume, duplicate or battle-only forms as part of this migration.
# Regulation import must flag any omitted form that becomes legal.
BASELINE_OMISSIONS = frozenset(
    "alcremiegmax appletungmax araquanidtotem arceusbug arceusdark arceusdragon arceuselectric arceusfairy arceusfighting arceusfire arceusflying arceusghost arceusgrass arceusground arceusice arceuspoison arceuspsychic arceusrock arceussteel arceuswater blastoisegmax butterfreegmax centiskorchgmax charizardgmax cherrimsunshine cinderacegmax coalossalgmax copperajahgmax corviknightgmax cramorantgorging cramorantgulping drednawgmax dudunsparcethreesegment duraludongmax eeveegmax flapplegmax garbodorgmax genesectburn genesectchill genesectdouse genesectshock gengargmax grimmsnarlgmax gumshoostotem hatterenegmax inteleongmax keldeoresolute kinglergmax kommoototem laprasgmax lurantistotem machampgmax magearnaoriginal magearnaoriginalmega marowakalolatotem maushold melmetalgmax meowsticfmega meowthgmax mimikyubusted mimikyubustedtotem mimikyutotem morpekohangry ogerponcornerstonetera ogerponhearthflametera ogerpontealtera ogerponwellspringtera orbeetlegmax pichuspikyeared pikachualola pikachubelle pikachucosplay pikachugmax pikachuhoenn pikachukalos pikachulibre pikachuoriginal pikachupartner pikachuphd pikachupopstar pikachurockstar pikachusinnoh pikachuunova pikachuworld poltchageistartisan polteageistantique raticatealolatotem ribombeetotem rillaboomgmax salazzletotem sandacondagmax silvallybug silvallydark silvallydragon silvallyelectric silvallyfairy silvallyfighting silvallyfire silvallyflying silvallyghost silvallygrass silvallyground silvallyice silvallypoison silvallypsychic silvallyrock silvallysteel silvallywater sinistchamasterpiece sinisteaantique snorlaxgmax togedemarutotem toxtricitygmax toxtricitylowkeygmax urshifugmax urshifurapidstrikegmax venusaurgmax vikavolttotem vivillonfancy vivillonpokeball xerneasneutral zarudedada".split()
)



def snapshot_id(api_name: str) -> str:
    if api_name.startswith('tatsugiri-'):
        tokens = set(api_name.split('-'))
        if 'mega' in tokens:
            for shape in ('curly','droopy','stretchy'):
                if shape in tokens:
                    return 'tatsugiri' + shape + 'mega'
    return SHOWDOWN_ALIASES.get(api_name, get_showdown_id(api_name))


def localized(entry: dict, language: str, field: str) -> str | None:
    text = entry.get('text', {})
    value = text.get(language, {}).get(field)
    if language == 'de' and text.get('de_status', {}).get(field) != 'showdown_de':
        return None
    return value if isinstance(value, str) and value.strip() else None


def ability_slug(name: str) -> str:
    return re.sub(r'[^a-z0-9]+','-',name.lower()).strip('-')


def snapshot_abilities(form: dict, entry: dict, ability_table: dict, fallback_names: dict, report: dict) -> list:
    source = entry['data'].get('abilities')
    if not isinstance(source, dict) or not source:
        report['fallbacks'].append({'form':form['api_name'],'field':'abilities','source':'existing_catalog'})
        return form['abilities']
    special = form['api_name'].endswith('-power-construct')
    if special:
        if source.get('S') != 'Power Construct':
            raise ValueError(f"Missing Power Construct on {form['api_name']}")
        source = {'0':source['S']}
    elif form['api_name'] in SEPARATE_SPECIAL_ABILITIES:
        source = {k:v for k,v in source.items() if k != 'S'}
    result = []
    slots = {'0':1,'1':2,'H':3,'S':4}
    for key, name in sorted(source.items(), key=lambda item:slots.get(item[0],99)):
        if key not in slots:
            raise ValueError(f'Unsupported Showdown ability slot: {key}')
        aid = get_showdown_id(name)
        old = fallback_names.get(aid,{})
        text = ability_table.get(aid,{})
        api_name = old.get('api_name') or ability_slug(name)
        de = localized(text,'de','name') or old.get('name_de')
        if not localized(text,'de','name'):
            report['fallbacks'].append({'form':form['api_name'],'field':'ability_name_de','ability':api_name,'source':'existing_catalog' if de else 'english'})
        result.append({'api_name':api_name,'name_en':localized(text,'en','name') or name,'name_de':de or name,'is_hidden':key=='H','slot':slots[key]})
    return result


def migrate_catalog(baseline: list, snapshot: dict) -> tuple[list,dict]:
    from copy import deepcopy
    import unicodedata
    catalog = deepcopy(baseline)
    tables = snapshot['tables']; pokemon = tables['Pokedex']; abilities = tables['Abilities']
    report = {'commit':snapshot['commit'],'mod':snapshot['mod'],'matched':0,'unmatched':[],'fallbacks':[],'changes':[],'mapping':{},'unrepresented_showdown_forms':[]}
    ability_names = {}
    baseline_by_dex = {x['dex']:x for x in baseline}
    bases = {v['data']['num']:v for v in pokemon.values() if isinstance(v['data'].get('num'),int) and not v['data'].get('baseSpecies')}
    for species in baseline:
        for form in species['forms']:
            for a in form['abilities']:
                k=get_showdown_id(a['api_name'])
                if k not in ability_names or (ability_names[k]['name_de']==ability_names[k]['name_en'] and a['name_de']!=a['name_en']):
                    ability_names[k]=a
    for species in catalog:
        dex=species['dex']
        base=bases.get(dex)
        if base:
            for lang in ('en','de'):
                new=localized(base,lang,'baseSpecies') or (localized(base,lang,'name') if not base['data'].get('baseForme') else None)
                # Preserve actual gender symbols in the existing UI.
                if new and dex not in (29,32): species['name_'+lang]=unicodedata.normalize('NFC',new)
            if 'prevo' in base['data']:
                pre=pokemon.get(get_showdown_id(base['data']['prevo']),{}).get('data',{}).get('num')
                if isinstance(pre,int) and pre>0: species['evolves_from_species_id']=pre
        for form in species['forms']:
            name=form['api_name']; key=snapshot_id(name); entry=pokemon.get(key)
            if not entry or entry['data'].get('num')!=dex:
                report['unmatched'].append({'form':name,'dex':dex,'candidate':key}); continue
            data=entry['data']; report['matched']+=1; report['mapping'][name]=key
            old=deepcopy(form)
            stats=data.get('baseStats')
            if isinstance(stats,dict) and set(stats)==set(STAT_KEY_ORDER) and all(type(v) is int and v>0 for v in stats.values()):
                form['base_stats']={k:stats[k] for k in STAT_KEY_ORDER}
            else: report['fallbacks'].append({'form':name,'field':'base_stats','source':'existing_catalog'})
            if isinstance(data.get('types'),list) and data['types']:
                form['types']=[t.lower() for t in data['types']]
            else: report['fallbacks'].append({'form':name,'field':'types','source':'existing_catalog'})
            weight=data.get('weightkg')
            if type(weight) in (float,int) and weight>0: form['weight_kg']=float(weight)
            else: report['fallbacks'].append({'form':name,'field':'weight_kg','source':'existing_catalog'})
            form['abilities']=snapshot_abilities(form,entry,abilities,ability_names,report)
            # Keep curated form presentation (e.g. gender, plumage, Mega labels).
            # Translate the species portion via Showdown, keeping form suffixes.
            # If Showdown has an explicit full German form name, use it for
            # ordinary non-curated forms, except existing parenthesized labels.
            for lang in ('en','de'):
                field='name_'+lang; old_name=old[field]
                base_name=localized(entry,lang,'baseSpecies')
                full=localized(entry,lang,'name')
                curated= name in FORM_DISPLAY_NAME_OVERRIDES or get_dynamic_form_display_name_override(name) is not None
                if dex in (29,32) or curated: continue
                if ' (' in old_name and base_name:
                    # Retain the application's consistent parenthesized style.
                    # Use a genuine translated form label when available.
                    label=localized(entry,lang,'forme')
                    if lang=='de' and label and base_name.casefold() not in label.casefold():
                        form[field]=base_name+' ('+label+')'
                    else:
                        form[field]=base_name+' ('+old_name.split(' (',1)[1]
                elif full and not data.get('forme') and not data.get('baseForme'):
                    form[field]=full
                elif base_name and old_name==baseline_by_dex[dex][field]:
                    form[field]=base_name
                form[field]=unicodedata.normalize('NFC',form[field])
                if lang=='de' and not full and not localized(entry,'de','forme'):
                    report['fallbacks'].append({'form':name,'field':'name_de','source':'existing_catalog_form_label'})
            # Special labels, IDs, paths and default selection remain intact.
            for field in ('name_en','name_de','base_stats','types','weight_kg','abilities'):
                if old[field]!=form[field]:
                    report['changes'].append({'form':name,'field':field,'before':old[field],'after':form[field]})
    used=set(report['mapping'].values())
    for key,entry in pokemon.items():
        d=entry['data']; num=d.get('num')
        if key not in used and isinstance(num,int) and num>0:
            report['unrepresented_showdown_forms'].append({'showdown_id':key,'dex':num,'name':d.get('name'),'forme':d.get('forme'),'placeholder':bool(d.get('placeholderFor')),'baseline_omission':key in BASELINE_OMISSIONS})
    validate_pokemon_data(catalog)
    return catalog,report


def discover_new_forms(catalog: list, snapshot: dict, report: dict, *,
                       output_root: Path = PROJECT_DIRECTORY) -> list:
    """Resolve new Showdown IDs to stable PokéAPI identities, never invent IDs.

    This is opt-in during migration because PokéAPI and Showdown releases can
    differ. The report lists unresolved candidates for explicit review.
    """
    from copy import deepcopy
    new_catalog=deepcopy(catalog)
    by_dex={x['dex']:x for x in new_catalog}
    used_ids={f['pokemon_id'] for x in new_catalog for f in x['forms']}
    used_names={f['api_name'] for x in new_catalog for f in x['forms']}
    normal_dir = output_root / NORMAL_SPRITE_DIRECTORY.relative_to(PROJECT_DIRECTORY)
    shiny_dir = output_root / SHINY_SPRITE_DIRECTORY.relative_to(PROJECT_DIRECTORY)
    report['new_forms_added']=[]
    report['new_forms_unresolved']=[]
    for candidate in report['unrepresented_showdown_forms']:
        key=candidate['showdown_id']; dex=candidate['dex']
        if candidate['baseline_omission'] or candidate['placeholder']:
            continue
        try:
            meta=get_json(f'{API_BASE_URL}/pokemon-species/{dex}')
            matches=[v for v in meta.get('varieties',[]) if snapshot_id(v['pokemon']['name'])==key]
            if len(matches)!=1:
                raise ValueError(f'Expected one PokéAPI identity, found {len(matches)}')
            variety=matches[0]; pdata=get_json(variety['pokemon']['url']); api_name=pdata['name']
            if api_name in used_names or pdata['id'] in used_ids:
                raise ValueError('Existing PokéAPI identity collision')
            if dex not in by_dex and not variety['is_default']:
                raise ValueError('New species must have its default form imported first')
            if dex in by_dex and variety['is_default']:
                raise ValueError('New form would replace an existing default form')
            if api_name in EXCLUDED_VARIETY_API_NAMES:
                raise ValueError('Excluded partner form')
            raw=snapshot['tables']['Pokedex'][key]
            data=raw['data']; text=raw['text']; form_name_en=localized(raw,'en','name'); form_name_de=localized(raw,'de','name')
            if not form_name_en or not form_name_de:
                fallback_en,fallback_de=get_form_display_names(meta,pdata,bool(data.get('forme')))
            else: fallback_en,fallback_de=form_name_en,form_name_de
            form_name_en=form_name_en or fallback_en; form_name_de=form_name_de or fallback_de
            normal,shiny=get_home_sprite_urls(pdata)
            stats=data.get('baseStats') or get_base_stats(pdata)
            weight=data.get('weightkg')
            if type(weight) not in (int,float) or weight<=0: weight=get_weight_kg(pdata)
            form={'pokemon_id':pdata['id'],'api_name':api_name,'name_en':form_name_en,'name_de':form_name_de,'is_default':variety['is_default'],'types':[t.lower() for t in data['types']] if data.get('types') else get_types(pdata),'base_stats':stats,'weight_kg':weight,'abilities':[],'sprites':{'home':download_sprite(normal,normal_dir/f'{api_name}.png',project_directory=output_root),'home_shiny':download_sprite(shiny,shiny_dir/f'{api_name}.png',project_directory=output_root)}}
            ability_names={get_showdown_id(a['api_name']):a for x in new_catalog for f in x['forms'] for a in f['abilities']}
            if not data.get('abilities'): form['abilities']=get_abilities(pdata)
            else:
                form['abilities']=snapshot_abilities(form,raw,snapshot['tables']['Abilities'],ability_names,report)
                for a in form['abilities']:
                    if a['name_en']==a['name_de'] and localized(snapshot['tables']['Abilities'].get(get_showdown_id(a['api_name']),{}),'de','name') is None:
                        try: a['name_de']=get_localized_name(get_json(f"{API_BASE_URL}/ability/{a['api_name']}").get('names',[]),'de') or a['name_de']
                        except requests.RequestException: pass
            if dex not in by_dex:
                base_en,base_de=get_species_names(meta) if not localized(raw,'de','baseSpecies') or not localized(raw,'en','baseSpecies') else ('','')
                species={'dex':dex,'api_name':meta['name'],'name_en':localized(raw,'en','baseSpecies') or base_en,'name_de':localized(raw,'de','baseSpecies') or base_de,'evolves_from_species_id':get_resource_id(meta.get('evolves_from_species')),'forms':[]}
                by_dex[dex]=species;new_catalog.append(species)
            by_dex[dex]['forms'].append(form);used_ids.add(pdata['id']);used_names.add(api_name)
            report['new_forms_added'].append({'showdown_id':key,'api_name':api_name,'pokemon_id':pdata['id']})
            report['mapping'][api_name]=key
        except (requests.RequestException,ValueError,KeyError,TypeError) as error:
            report['new_forms_unresolved'].append({'showdown_id':key,'dex':dex,'error':str(error)})
    for x in new_catalog: x['forms'].sort(key=lambda f:(not f['is_default'],f['pokemon_id']))
    new_catalog.sort(key=lambda x:x['dex'])
    validate_pokemon_data(new_catalog)
    return new_catalog


def refresh_missing_sprites(catalog: list, report: dict, *,
                            output_root: Path = PROJECT_DIRECTORY,
                            existing_root: Path = PROJECT_DIRECTORY) -> None:
    """Fetch only absent local HOME assets; leave existing sprite paths intact."""
    report['sprite_downloads']=[]; report['sprite_missing']=[]
    normal_dir = output_root / NORMAL_SPRITE_DIRECTORY.relative_to(PROJECT_DIRECTORY)
    shiny_dir = output_root / SHINY_SPRITE_DIRECTORY.relative_to(PROJECT_DIRECTORY)
    for species in catalog:
        for form in species['forms']:
            paths=form['sprites']; api_name=form['api_name']
            missing=[k for k in ('home','home_shiny') if not paths.get(k) or not ((existing_root/paths[k]).is_file() or (output_root/paths[k]).is_file())]
            if not missing: continue
            try:
                pdata=get_json(f"{API_BASE_URL}/pokemon/{form['pokemon_id']}")
                normal,shiny=get_home_sprite_urls(pdata)
                for key,url,directory in [('home',normal,normal_dir),('home_shiny',shiny,shiny_dir)]:
                    if key not in missing: continue
                    dest=output_root/paths[key] if paths.get(key) else directory/f'{api_name}.png'
                    if not dest.resolve().is_relative_to((output_root / "assets/sprites/home").resolve()): raise ValueError('Unsafe sprite path')
                    local=download_sprite(url,dest,project_directory=output_root)
                    if local:
                        paths[key]=local; report['sprite_downloads'].append({'form':api_name,'field':key,'path':local})
                    else: report['sprite_missing'].append({'form':api_name,'field':key,'reason':'No HOME sprite upstream'})
            except (requests.RequestException,ValueError,KeyError,TypeError) as error:
                report['sprite_missing'].append({'form':api_name,'fields':missing,'reason':str(error)})


def migration_main() -> None:
    parser=argparse.ArgumentParser(description='Cordys Lab Pokémon importer v9: Showdown-first migration, preview by default')
    parser.add_argument('--snapshot',type=Path,help='Use an existing step-1 snapshot without network access')
    parser.add_argument('--showdown-ref',default='master',help='Showdown ref when no snapshot is provided')
    parser.add_argument('--baseline',type=Path,default=OUTPUT_FILE)
    parser.add_argument('--limit',type=int)
    parser.add_argument('--refresh-missing-sprites',action='store_true',help='Use PokéAPI only to retrieve missing local HOME sprites')
    parser.add_argument('--discover-new',action='store_true',help='Resolve newly appearing Showdown forms through PokéAPI and download missing sprites')
    parser.add_argument('--apply',action='store_true',help='Replace production JSON only after reviewing a full preview')
    args=parser.parse_args()
    if args.limit is not None and (args.limit<1 or args.apply or args.discover_new): parser.error('--limit must be positive and cannot be combined with --apply or --discover-new')
    if __package__:
        from .showdown_data import load_snapshot,validate_snapshot
    else:
        from showdown_data import load_snapshot,validate_snapshot
    if args.snapshot:
        snapshot=json.loads(args.snapshot.read_text(encoding='utf-8'))
        validate_snapshot(snapshot,snapshot['commit'])
    else: snapshot=load_snapshot(args.showdown_ref)
    baseline=json.loads(args.baseline.read_text(encoding='utf-8'))
    if args.limit: baseline=baseline[:args.limit]
    catalog,report=migrate_catalog(baseline,snapshot)
    if args.discover_new: catalog=discover_new_forms(catalog,snapshot,report)
    else: report['new_forms_pending']=[c for c in report['unrepresented_showdown_forms'] if not c['baseline_omission'] and not c['placeholder']] if not args.limit else []
    if args.refresh_missing_sprites: refresh_missing_sprites(catalog,report)
    report['species']=len(catalog); report['forms']=sum(len(s['forms']) for s in catalog)
    report_path=DATA_DIRECTORY/'pokemon_v2_import_report.json'
    write_json_atomically(report,report_path)
    if args.apply and (report['unmatched'] or report.get('new_forms_unresolved') or report.get('new_forms_pending')):
        raise RuntimeError(f"Unmatched or unresolved new forms; review {report_path} before applying")
    output=OUTPUT_FILE if args.apply else PREVIEW_OUTPUT_FILE
    write_json_atomically(catalog,output)
    print(json.dumps({k:report[k] for k in ('commit','mod','species','forms','matched')},indent=2))
    print(f"Unmatched: {len(report['unmatched'])}; changed fields: {len(report['changes'])}; fallback fields: {len(report['fallbacks'])}; other Showdown forms to review: {len(report['unrepresented_showdown_forms'])}")
    print(f'Saved to: {output}\nReport: {report_path}')

if __name__ == '__main__':
    migration_main()
