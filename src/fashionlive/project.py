"""Carrega o projeto de uma live a partir de um manifesto TOML.

Exemplo em `examples/projeto_exemplo/projeto.toml`.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .media import IMAGE_EXT, probe
from .models import Asset, AssetKind, Product, View


@dataclass
class Project:
    root: Path
    title: str
    script_text: str
    target_duration: float
    assets: list[Asset] = field(default_factory=list)
    products: list[Product] = field(default_factory=list)
    voice: str = ""
    landscape: bool = False

    def asset(self, asset_id: str) -> Asset:
        for a in self.assets:
            if a.id == asset_id:
                return a
        raise KeyError(asset_id)

    def product(self, product_id: str | None) -> Product | None:
        return next((p for p in self.products if p.id == product_id), None)

    @property
    def background(self) -> Asset | None:
        return next((a for a in self.assets if a.kind == AssetKind.BACKGROUND), None)


def load_project(manifest: str | Path, *, probe_media: bool = True) -> Project:
    manifest = Path(manifest).resolve()
    root = manifest.parent
    data = tomllib.loads(manifest.read_text(encoding="utf-8"))
    live = data.get("live", {})

    script_text = live.get("script", "")
    if live.get("script_file"):
        script_text = (root / live["script_file"]).read_text(encoding="utf-8")

    products = [
        Product(
            id=p["id"], name=p.get("name", p["id"]), colors=p.get("colors", []),
            reference_image=str(root / p["reference_image"]) if p.get("reference_image") else None,
            details=p.get("details", []),
        )
        for p in data.get("products", [])
    ]

    assets = []
    for a in data.get("assets", []):
        path = (root / a["path"]).resolve()
        kind = AssetKind(a.get("kind") or ("image" if path.suffix.lower() in IMAGE_EXT else "video"))
        asset = Asset(
            id=a["id"], path=str(path), kind=kind,
            view=View(a.get("view", "unknown")), tags=list(a.get("tags", [])),
            product_id=a.get("product"), notes=a.get("notes", ""),
        )
        if probe_media:
            if not path.exists():
                raise FileNotFoundError(f"Recurso '{a['id']}' não encontrado: {path}")
            info = probe(path)
            asset.duration, asset.width, asset.height = info.duration, info.width, info.height
            asset.fps, asset.has_audio = info.fps, info.has_audio
        assets.append(asset)

    return Project(
        root=root,
        title=live.get("title", "Live"),
        script_text=script_text,
        target_duration=float(live.get("target_minutes", 60)) * 60.0,
        assets=assets,
        products=products,
        voice=live.get("voice", ""),
        landscape=bool(live.get("landscape", False)),
    )
