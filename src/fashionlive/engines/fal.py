"""Motores remotos via fila do fal.ai (Kling, Veo, Seedance, OmniHuman, Sync…).

Um único cliente de fila serve a vários modelos. O `model_id` e o mapeamento
dos campos de entrada ficam na configuração, porque cada modelo usa nomes de
campo diferentes. **Valide o model_id e os campos na documentação do fal antes
de produzir** — eles mudam com frequência.

Fluxo da fila: POST https://queue.fal.run/<model_id> → status_url / response_url
→ consulta até COMPLETED → baixa o arquivo de saída.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import time
import urllib.request
from pathlib import Path

from ..media import probe
from .base import EngineUnavailable, VideoRequest, VideoResult, register

QUEUE = "https://queue.fal.run"


class FalClient:
    def __init__(self, api_key: str | None = None, poll_interval: float = 5.0, timeout: float = 1800.0):
        self.key = api_key or os.environ.get("FAL_KEY")
        if not self.key:
            raise EngineUnavailable("FAL_KEY não definida: motores fal indisponíveis.")
        self.poll_interval = poll_interval
        self.timeout = timeout

    def _req(self, url: str, payload: dict | None = None) -> dict:
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(url, data=data, method="POST" if data else "GET", headers={
            "Authorization": f"Key {self.key}", "Content-Type": "application/json",
        })
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())

    def run(self, model_id: str, arguments: dict) -> dict:
        sub = self._req(f"{QUEUE}/{model_id}", arguments)
        status_url, response_url = sub["status_url"], sub["response_url"]
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            st = self._req(status_url)
            if st.get("status") == "COMPLETED":
                return self._req(response_url)
            if st.get("status") in ("FAILED", "ERROR"):
                raise RuntimeError(f"fal {model_id} falhou: {st}")
            time.sleep(self.poll_interval)
        raise TimeoutError(f"fal {model_id}: tempo esgotado")


def to_data_uri(path: Path) -> str:
    """Envia o arquivo como data URI (adequado para imagens e áudios curtos).

    Para vídeos grandes, troque por upload no armazenamento do fal e passe a URL.
    """
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def download(url: str, out: Path) -> Path:
    with urllib.request.urlopen(url, timeout=600) as r:
        out.write_bytes(r.read())
    return out


def _find_video_url(result: dict) -> str:
    for key in ("video", "output", "result"):
        v = result.get(key)
        if isinstance(v, dict) and v.get("url"):
            return v["url"]
        if isinstance(v, str) and v.startswith("http"):
            return v
    raise RuntimeError(f"Resposta do fal sem URL de vídeo: {list(result)}")


class _FalBase:
    name = "fal"

    def __init__(self, model_id: str, fields: dict | None = None, extra: dict | None = None,
                 api_key: str | None = None, **client_opts):
        self.model_id = model_id
        self.fields = fields or {}
        self.extra = extra or {}
        self.client = FalClient(api_key, **client_opts)

    def _f(self, logical: str, default: str) -> str:
        return self.fields.get(logical, default)


class FalVideoEngine(_FalBase):
    """Image-to-video / reference-to-video (ex.: Kling 3.0 / O3, Veo 3.1, Seedance)."""

    name = "fal-video"

    def generate(self, request: VideoRequest, out: Path) -> VideoResult:
        args = dict(self.extra)
        args[self._f("image", "image_url")] = to_data_uri(request.reference_image)
        args[self._f("prompt", "prompt")] = request.prompt
        args[self._f("negative_prompt", "negative_prompt")] = request.negative_prompt
        # Muitos modelos aceitam só durações discretas (ex.: "5" ou "10").
        allowed = self.extra.get("_allowed_durations", [5, 10])
        # Menor duração permitida que cubra o segmento (a fala já tem tempo fixo).
        dur = min((d for d in allowed if d >= request.duration), default=max(allowed))
        args[self._f("duration", "duration")] = str(dur)
        args[self._f("aspect_ratio", "aspect_ratio")] = request.aspect_ratio
        if request.extra_references and "reference_images" in self.fields:
            args[self.fields["reference_images"]] = [to_data_uri(p) for p in request.extra_references]
        if request.seed is not None and "seed" in self.fields:
            args[self.fields["seed"]] = request.seed
        args.pop("_allowed_durations", None)
        result = self.client.run(self.model_id, args)
        download(_find_video_url(result), out)
        return VideoResult(out, probe(out).duration, f"{self.name}:{self.model_id}", {"args_keys": list(args)})


class FalTalkingEngine(_FalBase):
    """Imagem real + áudio → apresentadora falando (ex.: OmniHuman)."""

    name = "fal-talking"

    def animate(self, image: Path, audio: Path, out: Path, *, prompt: str = "") -> VideoResult:
        args = dict(self.extra)
        args[self._f("image", "image_url")] = to_data_uri(image)
        args[self._f("audio", "audio_url")] = to_data_uri(audio)
        if prompt and "prompt" in self.fields:
            args[self.fields["prompt"]] = prompt
        result = self.client.run(self.model_id, args)
        download(_find_video_url(result), out)
        return VideoResult(out, probe(out).duration, f"{self.name}:{self.model_id}")


class FalLipSyncEngine(_FalBase):
    """Vídeo + áudio → mesmo vídeo com boca sincronizada (ex.: Sync)."""

    name = "fal-lipsync"

    def sync(self, video: Path, audio: Path, out: Path) -> VideoResult:
        args = dict(self.extra)
        args[self._f("video", "video_url")] = to_data_uri(video)
        args[self._f("audio", "audio_url")] = to_data_uri(audio)
        result = self.client.run(self.model_id, args)
        download(_find_video_url(result), out)
        return VideoResult(out, probe(out).duration, f"{self.name}:{self.model_id}")


register("fal-video", FalVideoEngine)
register("fal-talking", FalTalkingEngine)
register("fal-lipsync", FalLipSyncEngine)
