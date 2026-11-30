"""TTS ElevenLabs (pt-BR). Requer ELEVENLABS_API_KEY e o id de uma voz brasileira.

Teste antes de produzir: "R$", tamanhos (P, M, G, GG), números e parcelas.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path

from ..media import probe, run
from .base import AudioResult, EngineUnavailable, register

API = "https://api.elevenlabs.io/v1/text-to-speech"


def prepare_text_ptbr(text: str) -> str:
    """Normaliza trechos que TTS costuma ler mal em lives de moda."""
    text = re.sub(r"R\$\s*(\d+),(\d{2})", r"\1 reais e \2 centavos", text)
    text = re.sub(r"R\$\s*(\d+)", r"\1 reais", text)
    text = re.sub(r"\b(\d+)x\b", r"\1 vezes", text)
    sizes = {"PP": "pê pê", "P": "pê", "M": "ême", "G": "gê", "GG": "gê gê", "XG": "xis gê"}
    text = re.sub(r"\b(PP|GG|XG|P|M|G)\b(?=[\s,.;!?]|$)", lambda m: sizes[m.group(1)], text)
    return text


class ElevenLabsTTS:
    name = "elevenlabs"

    def __init__(self, voice_id: str = "", model_id: str = "eleven_v3", api_key: str | None = None,
                 stability: float = 0.45, similarity_boost: float = 0.8, style: float = 0.25,
                 language_code: str = "pt"):
        self.key = api_key or os.environ.get("ELEVENLABS_API_KEY")
        if not self.key:
            raise EngineUnavailable("ELEVENLABS_API_KEY não definida.")
        self.voice_id, self.model_id = voice_id, model_id
        self.settings = {"stability": stability, "similarity_boost": similarity_boost, "style": style}
        self.language_code = language_code

    def synthesize(self, text: str, out: Path, *, voice: str = "") -> AudioResult:
        voice_id = voice or self.voice_id
        if not voice_id:
            raise EngineUnavailable("Defina o voice_id de uma voz pt-BR do ElevenLabs.")
        body = {
            "text": prepare_text_ptbr(text), "model_id": self.model_id,
            "voice_settings": self.settings, "language_code": self.language_code,
        }
        req = urllib.request.Request(
            f"{API}/{voice_id}?output_format=mp3_44100_128", data=json.dumps(body).encode(),
            headers={"xi-api-key": self.key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
        )
        mp3 = out.with_suffix(".mp3")
        with urllib.request.urlopen(req, timeout=180) as r:
            mp3.write_bytes(r.read())
        run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-ac", "1", "-ar", "48000",
             "-c:a", "pcm_s16le", str(out)])
        return AudioResult(out, probe(out).duration)


register("elevenlabs", ElevenLabsTTS)
