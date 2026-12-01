"""Voz gratuita e offline com Piper (código aberto, roda em CPU).

Instalação: `pip install piper-tts` e baixe uma voz pt-BR (arquivos .onnx e
.onnx.json), por exemplo:

    python -m piper.download_voices pt_BR-faber-medium

A qualidade é boa para narração, mas menos expressiva que vozes comerciais.
Para o resultado mais natural sem pagar nada, grave a narração com uma pessoa
real e use o motor `local-file`.
"""

from __future__ import annotations

import wave
from pathlib import Path

from ..media import probe, run
from ..script.ptbr import prepare_text_ptbr
from .base import AudioResult, EngineUnavailable, register


class PiperTTS:
    name = "piper"

    def __init__(self, model: str = "", length_scale: float = 1.05, noise_scale: float = 0.667,
                 noise_w_scale: float = 0.8, speaker_id: int | None = None):
        try:
            from piper import PiperVoice, SynthesisConfig
        except ImportError as e:
            raise EngineUnavailable("Piper não instalado: pip install piper-tts") from e
        path = Path(model).expanduser()
        if not model or not path.exists():
            raise EngineUnavailable(
                f"Modelo de voz Piper não encontrado: '{model}'. "
                "Baixe com: python -m piper.download_voices pt_BR-faber-medium")
        self.voice = PiperVoice.load(path)
        # length_scale > 1 deixa a fala um pouco mais calma, como numa live.
        self.config = SynthesisConfig(speaker_id=speaker_id, length_scale=length_scale,
                                      noise_scale=noise_scale, noise_w_scale=noise_w_scale)

    def synthesize(self, text: str, out: Path, *, voice: str = "") -> AudioResult:
        raw = out.with_name(out.stem + "_piper.wav")
        with wave.open(str(raw), "wb") as wf:
            self.voice.synthesize_wav(prepare_text_ptbr(text), wf, syn_config=self.config)
        run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-ac", "1", "-ar", "48000",
             "-c:a", "pcm_s16le", str(out)])
        raw.unlink(missing_ok=True)
        return AudioResult(out, probe(out).duration)


register("piper", PiperTTS)
