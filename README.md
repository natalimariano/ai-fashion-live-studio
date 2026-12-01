# AI Fashion Live Studio

Produz vídeos de apresentação de moda com aparência de live real de loja — cenário físico persistente, câmera de estúdio, modelo com movimentos naturais e voz natural — a partir do material da loja e de motores de IA intercambiáveis.

O sistema **não** é um gerador de loops. Ele planeja a apresentação fala a fala, escolhe para cada fala o plano que mostra o que está sendo dito, gera o que falta a partir de referências reais, monta com cortes discretos e verifica a qualidade antes de entregar.

O conteúdo final é marcado nos metadados como produzido com IA. O objetivo é aparência realista, não enganar o público sobre a natureza do conteúdo.

## Documentação

| Documento | Conteúdo |
|---|---|
| [docs/ARQUITETURA.md](docs/ARQUITETURA.md) | Pipeline, módulos, perfil REALISMO PRIORITÁRIO, motores plugáveis, roteiro ↔ visual, QA |
| [docs/PESQUISA_TECNOLOGIAS.md](docs/PESQUISA_TECNOLOGIAS.md) | Comparação de motores de vídeo, avatar, lip sync e voz (capacidades, limites, custos), com fontes |
| [docs/LIMITACOES.md](docs/LIMITACOES.md) | O que ainda não é possível, alternativas e próximos passos |

## Instalação

Requer Python 3.11+ e ffmpeg.

```bash
pip install -e ".[dev]"
```

## Uso rápido (exemplo sintético, sem chaves de API)

```bash
python examples/gerar_exemplo.py /tmp/exemplo       # cria mídia sintética + projeto.toml
fashionlive analyze /tmp/exemplo/projeto.toml        # avalia o material e a estratégia
fashionlive render  /tmp/exemplo/projeto.toml --profile rascunho
fashionlive regenerate /tmp/exemplo/projeto.toml     # refaz só os segmentos reprovados no QA
```

A mídia do exemplo são formas geométricas: serve para testar o pipeline, não representa a qualidade visual do produto.

Saída em `<projeto>/saida/`: `live.mp4`, `plano.json` (linha do tempo revisável), `qa.json` (relatório de qualidade), `voz/`, `segments/`.

## Projeto de uma live

`projeto.toml`:

```toml
[live]
title = "Live Vestido Azul"
script_file = "roteiro.txt"      # parágrafos = falas; "[produto: id]" troca o produto
target_minutes = 60

[[products]]
id = "vestido-azul"
colors = ["azul petróleo"]
reference_image = "midia/foto_frente.jpg"   # foto fiel de cor e modelagem

[[assets]]
id = "cenario"
path = "midia/cenario_vazio.jpg"
kind = "background"              # referência de consistência do cenário

[[assets]]
id = "girando"
path = "midia/girando.mp4"
view = "profile"                 # front | profile | back | detail
tags = ["drape_visible", "sleeve_visible", "full_body", "color_accurate"]
product = "vestido-azul"
```

Tags reconhecidas: `sleeve_visible`, `drape_visible`, `fabric_closeup`, `color_accurate`, `full_body`, `face_visible`, `pointing_detail`, `talking`, `neckline_visible`, `length_visible`.

## Modo gratuito (padrão recomendado)

O sistema funciona **sem nenhum custo e sem chaves de API**. Tudo roda no seu computador:

| Parte | Como fica no modo gratuito |
|---|---|
| Imagem | Só material real da loja, com câmera virtual sutil e planejamento sem repetição |
| Voz | Narração gravada por uma pessoa (`local-file`, mais natural) ou voz sintética offline Piper (`piper`) |
| Ambiente | Som real da loja gravado no celular, ou *room tone* discreto gerado localmente |
| Qualidade | Todas as verificações de QA, iguais ao modo pago |

```bash
fashionlive render projeto.toml --config config.gratuito.toml
```

Como o realismo vem do material real, o modo gratuito pede mais gravação. Para uma hora de live:

- **~8 minutos de vídeo variado** da modelo com a peça: frente, perfil, girando, caminhando, mostrando detalhes (manga, tecido, decote, costas). Vários vídeos curtos de 10–30 s são melhores que um longo.
- **Closes do tecido e dos detalhes**, com luz natural.
- **5 segundos do cenário vazio**, no mesmo enquadramento (referência de consistência).
- **Narração**: um arquivo por fala do roteiro (`narracao/000.wav`, `001.wav`…), gravada no celular em lugar silencioso.
- **1–2 minutos do som ambiente** da loja (opcional, deixa o áudio mais real).

O comando `fashionlive analyze` diz exatamente o que falta gravar.

Voz Piper (opcional, gratuita):

```bash
pip install piper-tts
python -m piper.download_voices pt_BR-faber-medium
```

## Modo pago (opcional)

`config.pago.toml` liga motores de IA por API (Kling, OmniHuman, Sync, ElevenLabs) para gravar menos e gerar o resto. Custa algo como US$ 150–250 por hora de live (ver `docs/PESQUISA_TECNOLOGIAS.md`). Exige `FAL_KEY` e `ELEVENLABS_API_KEY`.

| Papel | Gratuito | Pago |
|---|---|---|
| Voz | `local-file`, `piper`, `local-silence` (rascunho) | `elevenlabs` |
| Vídeo (image-to-video) | — | `fal-video` (Kling 3.0/O3, Veo 3.1, Seedance…) |
| Apresentadora falando | — | `fal-talking` (OmniHuman) |
| Lip sync | — | `fal-lipsync` (Sync) |
| Ambiente | `local-room-tone` | — |

Novos motores entram implementando uma interface de `engines/base.py` e registrando com `register()` — inclusive modelos de código aberto rodando num servidor próprio com placa de vídeo.

## Testes

```bash
python -m pytest
```

Os testes usam mídia sintética e motores falsos (offline) para cobrir os caminhos local, híbrido e de regeneração.
