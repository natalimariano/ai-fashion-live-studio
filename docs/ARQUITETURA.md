# Arquitetura — AI Fashion Live Studio

O realismo é um critério central desta arquitetura, não um acabamento. O sistema **não** é um gerador de loops: é um pipeline que planeja uma apresentação, escolhe para cada fala o recurso visual mais coerente, gera o que falta com motores intercambiáveis, monta tudo com uma câmera virtual sutil e verifica a qualidade antes de entregar.

## Visão geral do pipeline

```
 material do usuário          roteiro (texto)
 (vídeos, fotos, cenário)           │
          │                         ▼
          ▼                 ┌──────────────────┐
 ┌──────────────────┐       │ ScriptBinder     │  fala → tópicos (manga, caimento,
 │ AssetAnalyzer    │       │ (script/)        │  cor, tecido, costas…) → requisitos
 │ metadados, tags, │       └────────┬─────────┘  visuais
 │ fundo de ref.    │                │
 └────────┬─────────┘                │
          ▼                          │
 ┌──────────────────┐                │
 │ StrategyAdvisor  │ avalia se o material basta; escolhe estratégia
 │ (strategy.py)    │ e recomenda gravações/gerações complementares
 └────────┬─────────┘                │
          ▼                          ▼
 ┌─────────────────────────────────────────┐
 │ TimelinePlanner (planner.py)            │ segmentos com recurso visual,
 │ anti-repetição, continuidade, câmera    │ movimento de câmera e origem
 └────────┬────────────────────────────────┘ (original / gerar / falar)
          ▼
 ┌─────────────────────────────────────────┐
 │ Motores plugáveis (engines/)            │ TTS · Video · Talking · LipSync ·
 │ motores plugáveis por perfil            │ Ambience  (local, fal, ElevenLabs…)
 └────────┬────────────────────────────────┘
          ▼
 ┌─────────────────────────────────────────┐
 │ Assembler (render/)                     │ câmera virtual sutil, cortes
 │ ffmpeg                                  │ discretos, áudio + ambiente, metadados
 └────────┬────────────────────────────────┘
          ▼
 ┌─────────────────────────────────────────┐
 │ QualityInspector (qa/)                  │ continuidade, cenário, produto,
 │ marca segmentos com falha               │ repetição, cortes, áudio, sincronia
 └────────┬────────────────────────────────┘
          ▼
   vídeo final + relatório de QA + lista de segmentos para regenerar
```

Cada etapa lê e grava estruturas serializáveis (`models.py`), então o plano pode ser salvo em JSON, revisado por uma pessoa, e só depois renderizado. Um segmento reprovado é regenerado sozinho, sem refazer a live inteira.

## Módulos

| Módulo | Responsabilidade |
|---|---|
| `models.py` | Tipos de dados: `Asset`, `ShotTags`, `ScriptBeat`, `Segment`, `LivePlan`, `QAReport`. |
| `profiles.py` | Perfis de renderização. **`REALISMO_PRIORITARIO` é o padrão.** |
| `project.py` / `media.py` | Lê o manifesto TOML do projeto, o material (ffprobe) e extrai quadros. |
| `strategy.py` | Avalia suficiência do material e define a estratégia (seção "vídeos curtos"). |
| `script/binding.py` | Detecta tópicos da fala e pontua os recursos visuais compatíveis. |
| `planner.py` | Monta a linha do tempo: recurso por fala, anti-repetição, câmera, origem do segmento. |
| `camera.py` | Câmera virtual: deriva lenta, micro-tremor de câmera de mão, zoom discreto, limitados pelo perfil. |
| `engines/` | Interfaces + registro + motores (`local`, `fal`, `elevenlabs`). |
| `render/assembler.py` | Renderiza segmentos e concatena; mixa voz + ambiente; grava metadados de divulgação de IA. |
| `qa/inspector.py` | Verificações automáticas e marcação para regeneração. |
| `pipeline.py` / `cli.py` | Orquestração e linha de comando. |

## Perfil REALISMO PRIORITÁRIO (padrão)

Definido em `profiles.py`. Cada prioridade do requisito vira um parâmetro verificável:

| Prioridade | Como o perfil aplica |
|---|---|
| Reduzir efeitos artificiais | Sem filtros nem LUTs; só uma granulação mínima para casar planos de origens diferentes. |
| Reduzir transições | Só cortes secos, como uma live real trocando de plano; nada de crossfades longos, wipes, zooms de transição ou flashes. |
| Câmera | Zoom máx. 6%, deriva máx. 1,5% do quadro, micro-tremor de 0,15%; movimento nunca contínuo (pausas entre movimentos). |
| Consistência de identidade/cenário/roupa | Limiares rígidos de QA; segmento gerado só é aceito se passar nos três. |
| Fidelidade ao produto | Motores generativos recebem a foto real do produto como referência; `allow_invented_views=False` impede pedir vista de costas sem foto de costas. |
| Movimentos naturais | O montador nunca toca um trecho em loop "ping-pong" nem espelha a imagem (inverteria logo/estampa); o mesmo trecho de vídeo só reaparece depois de 8 min. |
| Sincronização audiovisual | Cada fala é posicionada no início do seu primeiro segmento; tolerância de 80 ms por segmento; vídeo original em que a pessoa já fala recebe lip sync (ou é evitado, se não houver motor de lip sync). |
| Qualidade de imagem | Saída 1080×1920 (vertical de live) ou 1920×1080, CRF 18, 30 fps constantes. |
| Continuidade | Planejador evita dois planos seguidos do mesmo recurso e planos curtos demais (< 3 s) que deixariam a edição picotada. |

## Motores plugáveis

```python
class TTSEngine(Protocol):        synthesize(text, voice, out) -> AudioResult
class VideoEngine(Protocol):      generate(request: VideoRequest, out) -> VideoResult
class TalkingEngine(Protocol):    animate(image, audio, out) -> VideoResult
class LipSyncEngine(Protocol):    sync(video, audio, out) -> VideoResult
class AmbienceEngine(Protocol):   ambience(duration, out) -> AudioResult
```

`build_engines()` instancia os motores a partir de uma configuração (`config.gratuito.toml` ou `config.pago.toml`). Motor remoto sem credencial não derruba o sistema: cai para o local e a estratégia se ajusta, com aviso. Trocar Kling por Veo é trocar o `model_id`; trocar fal por um servidor próprio com InfiniteTalk é escrever um adaptador novo de ~50 linhas. Nada no planejador, montador ou QA muda.

Motores incluídos:

| Motor | Arquivo | Estado |
|---|---|---|
| `local-source` (vídeo original + câmera virtual) | `engines/local.py` | Funcional, sem chaves |
| `local-silence` / `local-file` (TTS de desenvolvimento / áudio já gravado) | `engines/local.py` | Funcional |
| `local-room-tone` (ambiente de loja discreto) | `engines/local.py` | Funcional |
| `fal-video` (Kling 3.0/O3, Veo 3.1, Seedance…) | `engines/fal.py` | Implementado sobre a fila do fal; requer `FAL_KEY` e validação do `model_id` e dos campos de entrada |
| `fal-talking` (OmniHuman) | `engines/fal.py` | Idem |
| `fal-lipsync` (Sync) | `engines/fal.py` | Idem |
| `elevenlabs` (TTS pt-BR) | `engines/elevenlabs.py` | Implementado; requer `ELEVENLABS_API_KEY` |

## Associação roteiro ↔ visual

1. O roteiro é dividido em falas (`ScriptBeat`).
2. Cada fala é classificada em tópicos por um dicionário pt-BR (`manga`, `caimento`, `cor`, `tecido`, `costas`, `detalhe`, `frente`, `perfil`, `tamanho`, `preço`, `geral`).
3. Cada tópico exige tags visuais (ex.: `manga` → `sleeve_visible`; `costas` → vista `back`).
4. Cada recurso tem tags (do manifesto do usuário; a interface permite futuramente classificação automática por modelo de visão).
5. O planejador escolhe o recurso com maior pontuação; se nenhum satisfaz, marca o segmento como `needs_generation` (com a foto de referência certa) ou, se não há referência real, como `missing_material` — **nunca inventa a vista**.

## Estratégia para vídeos curtos

`StrategyAdvisor` calcula a cobertura do material (segundos de vídeo, vistas disponíveis, fotos de detalhe, fundo limpo) e escolhe:

| Estratégia | Quando |
|---|---|
| `SOURCE_ONLY` | Material real ≥ 10 min, com variedade de vistas. |
| `HYBRID_GENERATIVE` (preferida com motores remotos) | Material curto, mas com fotos de referência de frente + (perfil ou costas) + detalhe. |
| `SOURCE_WITH_CAMERA` | Material curto e sem motores generativos: usa o original com câmera virtual, mas o relatório avisa que o resultado terá repetição perceptível. |
| `INSUFFICIENT` | Falta referência essencial. O sistema lista exatamente o que gravar (ex.: "15 s mostrando as costas", "close do tecido com luz natural"). |

Para 5–15 s de vídeo, o sistema **nunca** cai em loop simples: o máximo de reutilização é limitado pelo perfil, e o excedente vira geração ou recomendação de gravação.

## Controle de qualidade

`QualityInspector` roda sobre cada segmento renderizado e sobre as emendas:

| Verificação | Método |
|---|---|
| Consistência do cenário | Histograma de cor das bordas do quadro + correlação estrutural da faixa superior, comparados ao plano de cenário vazio. |
| Consistência do produto | Distância de cor (ΔE em Lab) da região central com a foto de referência do produto, e variação de cor dentro do próprio segmento (roupa mudando de cor). |
| Repetição perceptível | Hash perceptual (dHash 16×16) da região central, onde está a modelo; mesma pose/trecho a menos de 8 min é marcado. |
| Cortes abruptos | Salto de luminância na emenda entre dois planos do mesmo ambiente acima do limite do perfil. |
| Áudio | Silêncio absoluto, pico verdadeiro, loudness integrada (alvo −16 LUFS para live). |
| Sincronia | Diferença entre a duração do áudio da fala e do vídeo do segmento. |
| Instabilidade temporal | Picos de diferença entre quadros dentro do segmento (cintilação, deformação súbita). |
| Distorções / identidade | Interface `IdentityChecker` preparada; requer modelo de embeddings facial (ex.: InsightFace/ArcFace) — ver LIMITACOES.md. |

Falhas viram `QAIssue(segment_id, kind, severity, detail)`. Em segmentos gerados por IA, cenário e cor fora do limite reprovam (`fail`); em material real, viram alerta (`warning`). `fashionlive regenerate` re-renderiza só os segmentos reprovados. Segmentos `missing_material` continuam reprovados até chegar material real — regenerar não resolve falta de referência.

## Transparência

O arquivo final recebe metadados (`comment`/`description`) informando que o conteúdo foi produzido ou montado com IA, e o relatório de QA também. O sistema nunca escreve "ao vivo" nem "filmado" nas legendas ou metadados de conteúdo sintetizado. O objetivo é aparência realista, não enganar sobre a natureza do conteúdo.

## Evolução prevista

1. Classificação automática de tags por modelo de visão (substitui o manifesto manual).
2. Verificação de identidade facial e de mãos (InsightFace + detector de pose).
3. Motor auto-hospedado (InfiniteTalk / Wan-S2V) para reduzir custo por minuto.
4. Biblioteca persistente de segmentos aprovados, reaproveitados entre lives.
5. Transmissão contínua (RTMP) a partir da linha do tempo, com segmentos pré-renderizados.
