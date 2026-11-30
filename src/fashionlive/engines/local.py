"""Motores locais (ffmpeg). Funcionam sem chaves de API.

- `local-silence`: TTS de desenvolvimento — gera um trecho de silêncio com a
  duração estimada da fala, para revisar ritmo e plano antes de pagar por voz.
- `local-file`: usa narração JÁ GRAVADA (um arquivo por fala: 000.wav, 001.mp3…).
- `local-room-tone`: ambiente de loja discreto (ruído rosa filtrado, muito baixo),
  ou um arquivo de ambiente real gravado na loja, se informado.
"""

from __future__ import annotations

from pathlib import Path

from ..media import probe, run
from ..script.binding import WORDS_PER_SECOND
from .base import AudioResult, EngineUnavailable, register


class LocalSilenceTTS:
    name = "local-silence"

    def synthesize(self, text: str, out: Path, *, voice: str = "") -> AudioResult:
        dur = max(1.5, len(text.split()) / WORDS_PER_SECOND)
        run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             "anullsrc=r=48000:cl=mono", "-t", f"{dur:.3f}", "-c:a", "pcm_s16le", str(out)])
        return AudioResult(out, dur)


class LocalFileTTS:
    """Narração gravada por uma pessoa: `<pasta>/<índice com 3 dígitos>.<ext>`."""

    name = "local-file"

    def __init__(self, folder: str):
        self.folder = Path(folder)
        self._counter = 0

    def synthesize(self, text: str, out: Path, *, voice: str = "", index: int | None = None) -> AudioResult:
        idx = self._counter if index is None else index
        self._counter = idx + 1
        matches = sorted(self.folder.glob(f"{idx:03d}.*"))
        if not matches:
            raise EngineUnavailable(f"Narração gravada não encontrada: {self.folder}/{idx:03d}.*")
        run(["ffmpeg", "-y", "-v", "error", "-i", str(matches[0]),
             "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(out)])
        return AudioResult(out, probe(out).duration)


class LocalRoomTone:
    name = "local-room-tone"

    def __init__(self, recording: str | None = None, level_db: float = -38.0):
        self.recording = Path(recording) if recording else None
        self.level_db = level_db

    def ambience(self, duration: float, out: Path) -> AudioResult:
        if self.recording:
            # Ambiente real gravado na loja: repetido com emendas suaves e nível ajustado.
            run(["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", str(self.recording),
                 "-t", f"{duration:.3f}", "-af", f"loudnorm=I={self.level_db + 2:.0f},afade=t=in:d=1",
                 "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", str(out)])
        else:
            # Room tone sintético: ruído rosa com banda de sala (sem "ruídos falsos").
            run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                 f"anoisesrc=color=pink:sample_rate=48000:amplitude=1:seed=7:duration={duration:.3f}",
                 "-af", f"highpass=f=90,lowpass=f=3200,volume={self.level_db}dB,aformat=channel_layouts=stereo",
                 "-c:a", "pcm_s16le", str(out)])
        return AudioResult(out, duration)


register("local-silence", LocalSilenceTTS)
register("local-file", LocalFileTTS)
register("local-room-tone", LocalRoomTone)
