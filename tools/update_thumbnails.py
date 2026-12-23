"""Generate only missing list sprites in an update stage, never in production."""
from pathlib import Path

HOME = Path("assets/sprites/home/normal")
LIST = Path("assets/sprites/list/normal")


def prepare_thumbnails(root: Path, stage: Path) -> list[str]:
    """Every available normal HOME sprite gets a compact local counterpart."""
    local = {p.name: p for p in (root / HOME).glob("*.png")}
    staged = {p.name: p for p in (stage / HOME).glob("*.png")}
    sources = local | staged
    created = []
    for name, source in sorted(sources.items()):
        destination = stage / LIST / name
        if (root / LIST / name).is_file() or destination.is_file():
            continue
        if not source.resolve().is_relative_to((stage if name in staged else root).resolve()):
            raise ValueError(f"Unsafe HOME sprite source: {source}")
        # Lazy import: ordinary no-op previews don't need Pillow.
        try:
            from PIL import Image
        except ImportError as error:
            raise RuntimeError("Missing Pillow. Run python3 -m pip install -r tools/requirements-data.txt") from error
        destination.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(source) as image:
            if image.format != "PNG":
                raise ValueError(f"HOME sprite is not a PNG: {source}")
            image = image.convert("RGBA")
            image.thumbnail((64, 64), Image.Resampling.LANCZOS)
            image.save(destination, format="PNG")
        created.append(destination.relative_to(stage).as_posix())
    return created
