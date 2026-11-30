"""Associação roteiro ↔ recursos visuais.

Cada fala é classificada em tópicos; cada tópico exige tags/vistas. O planejador
usa `score_asset` para escolher o recurso cuja imagem corresponde ao que está
sendo dito. Se nada corresponde, a fala não recebe um visual incompatível.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from ..models import Asset, AssetKind, ScriptBeat, View


@dataclass(frozen=True)
class TopicRule:
    name: str
    keywords: tuple[str, ...]
    required_tags: frozenset[str] = frozenset()
    views: frozenset[View] = frozenset()   # vistas aceitas (vazio = qualquer)
    prefer_still: bool = False             # foto de detalhe serve bem
    needs_motion: bool = False             # só movimento mostra (ex.: caimento)


TOPICS: tuple[TopicRule, ...] = (
    TopicRule("manga", ("manga", "mangas", "punho", "bufante", "ombro"),
              frozenset({"sleeve_visible"})),
    TopicRule("caimento", ("caimento", "cai ", "cai.", "fluido", "fluida", "movimento",
                           "balanca", "solto", "soltinho", "veste", "modelagem", "acinturad"),
              frozenset({"drape_visible"}), needs_motion=True),
    TopicRule("tecido", ("tecido", "textura", "toque", "malha", "linho", "seda", "algodao",
                         "viscose", "crepe", "trama", "macio", "macia"),
              frozenset({"fabric_closeup"}), prefer_still=True),
    TopicRule("cor", ("cor ", "cores", "tom ", "tons", "colorido", "estampa", "azul", "verde",
                      "vermelh", "rosa", "preto", "preta", "branco", "branca", "bege", "nude",
                      "off white", "off-white", "amarel", "lilas", "marrom", "terracota"),
              frozenset({"color_accurate"})),
    TopicRule("costas", ("costas", "atras", "parte de tras", "decote nas costas"),
              views=frozenset({View.BACK})),
    TopicRule("perfil", ("lateral", "de lado", "perfil", "silhueta"),
              views=frozenset({View.PROFILE})),
    TopicRule("detalhe", ("detalhe", "botao", "botoes", "costura", "bordado", "ziper",
                          "acabamento", "renda", "fivela", "bolso", "gola"),
              views=frozenset({View.DETAIL}), prefer_still=True),
    TopicRule("decote", ("decote", "gola", "colarinho"), frozenset({"neckline_visible"})),
    TopicRule("comprimento", ("comprimento", "midi", "longo", "curto", "barra", "altura do joelho"),
              frozenset({"length_visible"})),
    TopicRule("tamanho", ("tamanho", "tamanhos", "veste do", "grade", " p ", " m ", " g ", " gg ",
                          "numeracao"), frozenset({"full_body"})),
    TopicRule("preco", ("preco", "r$", "reais", "parcel", "desconto", "cupom", "frete", "link"),
              frozenset({"face_visible"})),
)
TOPIC_BY_NAME = {t.name: t for t in TOPICS}
GENERAL = "geral"


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return f" {re.sub(r'\s+', ' ', text)} "


def detect_topics(text: str) -> list[str]:
    norm = normalize(text)
    found = [t.name for t in TOPICS if any(k in norm for k in t.keywords)]
    return found or [GENERAL]


# ~2,6 palavras/s é um ritmo natural de apresentadora de live em pt-BR.
WORDS_PER_SECOND = 2.6


def split_script(text: str, product_id: str | None = None) -> list[ScriptBeat]:
    """Divide o roteiro em falas (parágrafos; parágrafos longos por frase)."""
    beats: list[ScriptBeat] = []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    for para in paragraphs:
        current_product = product_id
        m = re.match(r"^\[produto:\s*([\w-]+)\]\s*", para, flags=re.I)
        if m:
            current_product = m.group(1)
            para = para[m.end():].strip()
            product_id = current_product
            if not para:
                continue
        sentences = re.split(r"(?<=[.!?…])\s+", para)
        chunk: list[str] = []
        for s in sentences:
            chunk.append(s)
            if len(" ".join(chunk).split()) >= 28:
                beats.append(_beat(len(beats), " ".join(chunk), current_product))
                chunk = []
        if chunk:
            beats.append(_beat(len(beats), " ".join(chunk), current_product))
    return beats


def _beat(index: int, text: str, product_id: str | None) -> ScriptBeat:
    words = len(text.split())
    pause = 0.9 if text.rstrip().endswith(("?", "!")) else 0.6
    return ScriptBeat(
        index=index, text=text.strip(), topics=detect_topics(text), product_id=product_id,
        est_duration=max(1.5, words / WORDS_PER_SECOND), pause_after=pause,
    )


@dataclass
class Match:
    score: float          # 0..1
    satisfied: list[str]  # tópicos atendidos
    missing: list[str]    # tópicos que este recurso NÃO pode mostrar


def score_asset(asset: Asset, topics: list[str], product_id: str | None = None) -> Match:
    """Pontua quão bem um recurso mostra o que a fala descreve.

    Um recurso incompatível com um tópico explícito (ex.: fala sobre as costas e o
    recurso só mostra a frente) recebe pontuação baixa para não ser usado.
    """
    if asset.kind in (AssetKind.BACKGROUND, AssetKind.AUDIO):
        return Match(0.0, [], topics)
    if product_id and asset.product_id and asset.product_id != product_id:
        return Match(0.0, [], topics)

    satisfied, missing = [], []
    for name in topics:
        if name == GENERAL:
            satisfied.append(name)
            continue
        rule = TOPIC_BY_NAME[name]
        ok = asset.has_tags(set(rule.required_tags))
        if rule.views:
            in_view = asset.view in rule.views
            # Um vídeo em que a apresentadora aponta o detalhe também mostra o detalhe.
            if name == "detalhe" and "pointing_detail" in asset.tags:
                in_view = True
            ok = ok and in_view
        if rule.needs_motion and not asset.is_motion:
            ok = False
        (satisfied if ok else missing).append(name)

    if not topics:
        return Match(0.5, [], [])
    base = len(satisfied) / len(topics)
    # Preferências leves: movimento é mais vivo; rosto visível ajuda em falas gerais.
    bonus = 0.0
    if asset.is_motion:
        bonus += 0.08
    if GENERAL in topics and "face_visible" in asset.tags:
        bonus += 0.07
    if any(TOPIC_BY_NAME[t].prefer_still for t in satisfied if t != GENERAL) and not asset.is_motion:
        bonus += 0.05
    return Match(min(1.0, base * 0.9 + bonus), satisfied, missing)
