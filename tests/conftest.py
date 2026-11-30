import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fashionlive.engines.base import VideoResult, register  # noqa: E402
from fashionlive.media import probe, run  # noqa: E402

_spec = importlib.util.spec_from_file_location("gerar_exemplo", ROOT / "examples" / "gerar_exemplo.py")
gerar_exemplo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gerar_exemplo)


@pytest.fixture
def example(tmp_path):
    return gerar_exemplo.main(str(tmp_path / "ex"))


@pytest.fixture
def short_example(tmp_path):
    return gerar_exemplo.main(str(tmp_path / "curto"), short=True)


# ----------------------------------------------------- motores falsos (offline)
def _still_to_video(image: Path, seconds: float, out: Path) -> Path:
    run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(image), "-t", f"{seconds:.3f}",
         "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", str(out)])
    return out


class FakeVideo:
    name = "fake-video"
    calls: list = []

    def generate(self, request, out):
        FakeVideo.calls.append(request)
        dur = 10.0 if request.duration > 5 else 5.0
        _still_to_video(request.reference_image, dur, out)
        return VideoResult(out, probe(out).duration, self.name)


class FakeTalking:
    name = "fake-talking"
    calls: list = []

    def animate(self, image, audio, out, *, prompt=""):
        FakeTalking.calls.append((image, audio))
        _still_to_video(image, probe(audio).duration, out)
        return VideoResult(out, probe(out).duration, self.name)


class FakeLipSync:
    name = "fake-lipsync"
    calls: list = []

    def sync(self, video, audio, out):
        FakeLipSync.calls.append((video, audio))
        run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-c", "copy", str(out)])
        return VideoResult(out, probe(out).duration, self.name)


register("fake-video", FakeVideo)
register("fake-talking", FakeTalking)
register("fake-lipsync", FakeLipSync)

FAKE_ENGINES_TOML = """
profile = "rascunho"
[engines.video]
name = "fake-video"
[engines.talking]
name = "fake-talking"
[engines.lipsync]
name = "fake-lipsync"
"""


@pytest.fixture
def fake_config(tmp_path):
    p = tmp_path / "motores.toml"
    p.write_text(FAKE_ENGINES_TOML)
    return p
