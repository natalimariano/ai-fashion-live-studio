"""Gera um projeto de exemplo com mídia SINTÉTICA (formas geométricas) para testar
o pipeline sem material real. Não representa a qualidade visual do produto final.

Uso: python examples/gerar_exemplo.py <pasta_destino> [--curto]
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

W, H = 360, 640
BG = "0xD9CBB8"       # parede bege
GARMENT = "0x2F5D8C"  # vestido azul


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)


def store_boxes(extra: str = "") -> str:
    # araras, prateleiras, espelho e planta — os mesmos em todos os planos (cenário persistente)
    boxes = [
        "drawbox=x=0:y=0:w=iw:h=ih*0.12:color=0xBFAE96:t=fill",           # sanca/teto
        "drawbox=x=10:y=120:w=70:h=8:color=0x5A4632:t=fill",              # arara esquerda
        "drawbox=x=14:y=128:w=10:h=120:color=0x8E3B46:t=fill",            # roupa pendurada
        "drawbox=x=30:y=128:w=10:h=110:color=0xE8E2D0:t=fill",
        "drawbox=x=46:y=128:w=10:h=125:color=0x3C5A3C:t=fill",
        "drawbox=x=280:y=100:w=70:h=200:color=0xC8D4D8:t=fill",           # espelho
        "drawbox=x=290:y=430:w=50:h=140:color=0x4F6B3A:t=fill",           # planta
        "drawbox=x=0:y=560:w=iw:h=80:color=0x9C8B76:t=fill",              # piso
    ]
    return ",".join(boxes + ([extra] if extra else []))


def model_boxes(x_expr: str, color: str = GARMENT, back: bool = False) -> str:
    face = "0x8A6248" if back else "0xC99A7C"
    return ",".join([
        f"drawbox=x='{x_expr}':y=150:w=60:h=60:color={face}:t=fill",        # cabeça
        f"drawbox=x='{x_expr}-30':y=215:w=120:h=300:color={color}:t=fill",  # vestido
    ])


def video(path: Path, seconds: float, x_expr: str, back: bool = False) -> None:
    vf = store_boxes() + "," + model_boxes(x_expr, back=back)
    ff("-f", "lavfi", "-i", f"color=c={BG}:s={W}x{H}:r=30:d={seconds}",
       "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path))


def image(path: Path, vf: str, color: str = BG) -> None:
    ff("-f", "lavfi", "-i", f"color=c={color}:s={W}x{H}:d=1", "-vf", vf, "-frames:v", "1", str(path))


SCRIPT = """[produto: vestido-azul]
Oi gente, boa noite! Sejam muito bem-vindas à nossa live. Hoje eu trouxe uma peça que está fazendo muito sucesso aqui na loja.

Olha esse vestido azul. A cor é um azul petróleo lindo, bem fechado, que valoriza muito a pele.

Reparem no caimento. Ele é soltinho, fluido, acompanha o movimento do corpo sem marcar.

O tecido é uma viscose com toque macio, bem fresquinha, perfeita para o calor.

As mangas são bufantes, com um punho delicado que dá um charme a mais.

Vejam a lateral, a silhueta fica alongada e elegante.

E o comprimento é midi, na altura certa para usar no trabalho ou num jantar.

Temos do P ao GG. O valor é R$ 189,90 e vocês podem parcelar em 3x sem juros. O link está aqui embaixo!
"""


def main(dest: str, short: bool = False) -> Path:
    root = Path(dest)
    m = root / "midia"
    m.mkdir(parents=True, exist_ok=True)
    sway = "150+6*sin(2*PI*t/4)"
    video(m / "frente.mp4", 6 if short else 14, sway)
    if not short:
        video(m / "girando.mp4", 10, "150+40*sin(2*PI*t/10)")
        video(m / "caminhando.mp4", 12, "100+t*8")
    image(m / "cenario.png", store_boxes())
    image(m / "foto_frente.png", store_boxes() + "," + model_boxes("150"))
    image(m / "detalhe_tecido.png", "drawgrid=w=12:h=12:t=1:c=0x24486E", color=GARMENT)

    assets = [
        ("frente", "midia/frente.mp4", "front",
         ["face_visible", "full_body", "color_accurate", "drape_visible", "length_visible", "neckline_visible"]),
        ("cenario", "midia/cenario.png", None, []),
        ("foto-frente", "midia/foto_frente.png", "front", ["face_visible", "full_body", "color_accurate"]),
        ("tecido", "midia/detalhe_tecido.png", "detail", ["fabric_closeup", "color_accurate"]),
    ]
    if not short:
        assets += [
            ("girando", "midia/girando.mp4", "profile",
             ["drape_visible", "sleeve_visible", "full_body", "color_accurate"]),
            ("caminhando", "midia/caminhando.mp4", "front",
             ["drape_visible", "full_body", "length_visible", "sleeve_visible"]),
        ]

    lines = [
        "[live]",
        'title = "Live Vestido Azul (exemplo sintético)"',
        'script_file = "roteiro.txt"',
        "target_minutes = 2",
        "",
        "[[products]]",
        'id = "vestido-azul"',
        'name = "Vestido midi azul petróleo"',
        'colors = ["azul petróleo"]',
        'reference_image = "midia/foto_frente.png"',
        "",
    ]
    for aid, path, view, tags in assets:
        lines += ["[[assets]]", f'id = "{aid}"', f'path = "{path}"']
        if aid == "cenario":
            lines.append('kind = "background"')
        else:
            lines += [f'view = "{view}"', f"tags = {tags!r}".replace("'", '"'), 'product = "vestido-azul"']
        lines.append("")
    (root / "projeto.toml").write_text("\n".join(lines), encoding="utf-8")
    (root / "roteiro.txt").write_text(SCRIPT, encoding="utf-8")
    return root / "projeto.toml"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    print(main(sys.argv[1], short="--curto" in sys.argv))
