"""Utilitários de mídia (ffprobe/ffmpeg) sem dependências além de numpy e Pillow."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


class MediaError(RuntimeError):
    pass


def require_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise MediaError(f"{tool} não encontrado no PATH. Instale o ffmpeg.")


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        tail = proc.stderr.decode(errors="replace")[-1500:]
        raise MediaError(f"Falha ao executar {cmd[0]}:\n{tail}")
    return proc


@dataclass
class ProbeResult:
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool
    has_video: bool


def probe(path: str | Path) -> ProbeResult:
    path = Path(path)
    if path.suffix.lower() in IMAGE_EXT:
        with Image.open(path) as im:
            return ProbeResult(0.0, im.width, im.height, 0.0, False, True)
    out = run([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_streams", "-show_format", str(path),
    ]).stdout
    info = json.loads(out)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info.get("format", {}).get("duration") or (v or a or {}).get("duration") or 0)
    fps = 0.0
    if v and v.get("avg_frame_rate", "0/0") != "0/0":
        num, den = v["avg_frame_rate"].split("/")
        fps = float(num) / float(den) if float(den) else 0.0
    return ProbeResult(
        duration=dur,
        width=int(v["width"]) if v else 0,
        height=int(v["height"]) if v else 0,
        fps=fps,
        has_audio=a is not None,
        has_video=v is not None,
    )


def read_frame(path: str | Path, t: float = 0.0, size: tuple[int, int] = (160, 284)) -> np.ndarray:
    """Lê um quadro como array RGB float32 [0,1] redimensionado para `size` (w, h)."""
    path = Path(path)
    w, h = size
    if path.suffix.lower() in IMAGE_EXT:
        with Image.open(path) as im:
            return np.asarray(im.convert("RGB").resize((w, h)), dtype=np.float32) / 255.0
    proc = run([
        "ffmpeg", "-v", "error", "-ss", f"{max(t, 0):.3f}", "-i", str(path),
        "-frames:v", "1", "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ])
    buf = proc.stdout
    if len(buf) < w * h * 3:
        raise MediaError(f"Não foi possível ler quadro em t={t:.2f}s de {path}")
    return np.frombuffer(buf[: w * h * 3], dtype=np.uint8).reshape(h, w, 3).astype(np.float32) / 255.0


def sample_frames(path: str | Path, n: int, duration: float | None = None,
                  size: tuple[int, int] = (160, 284)) -> list[tuple[float, np.ndarray]]:
    if duration is None:
        duration = probe(path).duration
    if duration <= 0:
        return [(0.0, read_frame(path, 0, size))]
    times = [duration * (i + 0.5) / n for i in range(n)]
    return [(t, read_frame(path, t, size)) for t in times]


def audio_stats(path: str | Path) -> dict:
    """Loudness integrada (LUFS), pico verdadeiro e trechos de silêncio."""
    proc = subprocess.run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
        "-af", "silencedetect=noise=-60dB:d=0.5,ebur128=peak=true", "-f", "null", "-",
    ], capture_output=True)
    err = proc.stderr.decode(errors="replace")
    stats = {"lufs": None, "true_peak": None, "silences": []}
    start = None
    for line in err.splitlines():
        line = line.strip()
        if "silence_start:" in line:
            start = float(line.split("silence_start:")[1].split()[0])
        elif "silence_end:" in line and start is not None:
            end = float(line.split("silence_end:")[1].split()[0])
            stats["silences"].append((start, end))
            start = None
        elif line.startswith("I:") and "LUFS" in line:
            stats["lufs"] = float(line.split()[1])
        elif line.startswith("Peak:") and "dBFS" in line:
            try:
                stats["true_peak"] = float(line.split()[1])
            except ValueError:
                pass
    return stats
