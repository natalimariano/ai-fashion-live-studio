from fashionlive.models import Asset, AssetKind, View
from fashionlive.script.binding import detect_topics, score_asset, split_script


def test_detect_topics_ptbr_without_accents():
    assert "manga" in detect_topics("As mangas são bufantes")
    assert "caimento" in detect_topics("Reparem no caimento, é fluido")
    assert "tecido" in detect_topics("O tecido é uma viscose macia")
    assert "costas" in detect_topics("Olha o decote nas costas")
    assert "preco" in detect_topics("Custa R$ 189,90 em 3x")
    assert detect_topics("Boa noite, gente!") == ["geral"]


def test_split_script_tracks_product_and_estimates_duration():
    beats = split_script("[produto: saia]\nPrimeira fala.\n\nSegunda fala com mais palavras aqui?")
    assert [b.product_id for b in beats] == ["saia", "saia"]
    assert beats[1].pause_after > beats[0].pause_after  # pergunta pede pausa maior
    assert all(b.est_duration >= 1.5 for b in beats)


def test_back_topic_never_matches_front_asset():
    front = Asset("f", "f.mp4", AssetKind.VIDEO, View.FRONT, ["drape_visible", "full_body"], 10)
    back = Asset("b", "b.mp4", AssetKind.VIDEO, View.BACK, ["full_body"], 10)
    assert score_asset(front, ["costas"]).score < 0.5
    assert score_asset(back, ["costas"]).score > 0.8


def test_drape_requires_motion():
    photo = Asset("p", "p.png", AssetKind.IMAGE, View.FRONT, ["drape_visible"])
    assert "caimento" in score_asset(photo, ["caimento"]).missing


def test_other_product_is_not_used():
    a = Asset("x", "x.mp4", AssetKind.VIDEO, View.FRONT, [], 10, product_id="saia")
    assert score_asset(a, ["geral"], product_id="vestido").score == 0
