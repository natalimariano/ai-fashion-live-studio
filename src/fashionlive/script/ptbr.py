"""Normalização de texto pt-BR para motores de voz."""

from __future__ import annotations

import re


def prepare_text_ptbr(text: str) -> str:
    """Normaliza trechos que TTS costuma ler mal em lives de moda."""
    text = re.sub(r"R\$\s*(\d+),(\d{2})", r"\1 reais e \2 centavos", text)
    text = re.sub(r"R\$\s*(\d+)", r"\1 reais", text)
    text = re.sub(r"\b(\d+)x\b", r"\1 vezes", text)
    sizes = {"PP": "pê pê", "P": "pê", "M": "ême", "G": "gê", "GG": "gê gê", "XG": "xis gê"}
    text = re.sub(r"\b(PP|GG|XG|P|M|G)\b(?=[\s,.;!?]|$)", lambda m: sizes[m.group(1)], text)
    return text
