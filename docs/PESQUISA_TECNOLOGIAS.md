# Pesquisa de tecnologias de geração audiovisual

Data da pesquisa: 30/11/2026.

Preços e limites vêm de páginas de fornecedores e de comparativos de terceiros, que muitas vezes discordam entre si. **Antes de orçar, confira a página oficial de preços de cada fornecedor.** As fontes estão no fim do documento.

## 1. O que o projeto precisa

| Capacidade | Para que serve no AI Fashion Live Studio |
|---|---|
| Image-to-video | Animar a modelo a partir de fotos de produto/modelo (frente, perfil, costas). |
| Video-to-video / extensão | Estender um vídeo curto (5–15 s) com movimentos novos e coerentes. |
| Consistência de personagem | Mesma modelo, mesmo rosto, mesma roupa em dezenas de segmentos. |
| Talking avatar / lip sync | A apresentadora fala o roteiro com a boca sincronizada. |
| Movimento corporal | Virar, mostrar caimento, apontar detalhes — não só cabeça falante. |
| Cenário | Loja/boutique persistente, sem objetos mudando entre segmentos. |
| Voz (TTS pt-BR) | Voz natural, pausas, entonação. |

Nenhum serviço isolado entrega tudo isso para uma hora de vídeo. A arquitetura precisa combinar motores, e trocar qualquer um sem refazer o resto.

## 2. Geração de vídeo (image-to-video / referência)

| Motor | Pontos fortes | Limitações | Custo indicativo |
|---|---|---|---|
| **Kling 3.0 / O3 (Omni)** | Citado com mais frequência como o melhor em consistência de personagem e cena. Aceita *elements* (imagem frontal + ângulos extras + vídeo de referência de movimento). Multi-shot. | Máx. ~15 s por geração; regras de multi-shot variam por provedor (fal, Magnific, WaveSpeed). | ~US$ 0,08–0,10/s |
| **Veo 3.1 (Google)** | Líder em qualidade cinematográfica e áudio nativo. | Os modelos Preview na Gemini API foram desligados em 22/10/2026; o acesso atual é via Vertex AI, Replicate ou Runway. Caro. | ~US$ 0,40/s com áudio |
| **Runway (Gen-4.x)** | Controle preciso de câmera, bom para planos de produto. | Créditos; menor foco em fala longa. | US$ 0,01/crédito |
| **Seedance 2.0 (ByteDance)** | Uma das fontes o coloca à frente em consistência de personagem. | Disponibilidade por provedor variável. | ver provedor |
| **Sora 2 (OpenAI)** | — | **Descontinuado:** fontes indicam que a Videos API e os modelos Sora 2 foram desligados em 24/09/2026. Não usar. | — |

**Recomendação:** Kling 3.0/O3 via fal.ai como motor principal de geração de segmentos de movimento (apresentar a peça, virar, mostrar caimento), porque reúne consistência de personagem, referências por imagem e vídeo, e preço viável para volume. Veo 3.1 como motor "premium" opcional para planos de abertura. O limite de ~15 s por geração confirma que a live precisa ser **montada em segmentos**, nunca gerada de uma vez.

## 3. Avatar falante e lip sync

| Motor | Tipo | Corpo inteiro? | Custo indicativo |
|---|---|---|---|
| **OmniHuman 1.5 / 2.0 (ByteDance)** | Imagem + áudio → vídeo | **Sim** — move corpo, ombros e mãos | US$ 4,20/min (BytePlus) – 9,60/min (fal, 1.5 720p) |
| **HeyGen Avatar IV** | Avatar de foto ou gêmeo digital | Principalmente busto | ~US$ 2,31–4,83/min; condições de acesso à API conflitantes entre fontes |
| **Hedra Character-3** | Imagem + áudio → vídeo | Busto | US$ 1,50 (540p) – 3,75/min (1080p) |
| **Sync (sync.so)** | Lip sync sobre vídeo existente | Preserva o vídeo original | ~US$ 2,40–3,00/min |

**Recomendação:**
- Planos em que a apresentadora fala olhando para a câmera → **OmniHuman** (único da lista que anima o corpo de forma convincente).
- Planos gerados por Kling ou gravados de verdade que precisam de fala → **Sync** como camada de lip sync, porque preserva o vídeo e não reinventa a roupa.

## 4. Alternativas open source (auto-hospedadas)

| Projeto | Observação |
|---|---|
| **Wan2.2-S2V (Alibaba)** | Fala a partir de uma imagem + áudio; close, busto e corpo inteiro. |
| **InfiniteTalk** | Vídeo falante de duração ilimitada; vídeo→vídeo e imagem→vídeo. Bom candidato para "estender" vídeos curtos com fala. |
| **TalkVerse (Snap, CVPR 2026 Findings)** | Baseline de 5B (Wan-S2V) para geração de ~1 minuto, com código e pesos. |
| **daVinci-MagiHuman** | 15B, Apache 2.0; afirmação do fornecedor: 5 s de vídeo em ~2 s numa H100. |
| **LongCat-Video-Avatar 1.5** | Framework de avatar por áudio. |
| SadTalker, Wav2Lip | Desatualizados; qualidade abaixo do exigido. Não usar. |

Exigem GPU (H100/A100 ou equivalente) e verificação de licença de cada peso. São o caminho para reduzir custo por minuto quando o volume crescer; a arquitetura já prevê um adaptador "auto-hospedado".

## 5. Voz (TTS pt-BR)

**ElevenLabs** — página oficial: v3 a US$ 0,08 por 1 mil caracteres (70+ idiomas). Também lista o **Eleven v4**, descrito como o modelo mais expressivo. Uma hora de fala ≈ 50–60 mil caracteres ≈ **US$ 4–5 por hora** de áudio no v3.

Cuidados: confirmar que a voz é **pt-BR** (não pt-PT) e testar "R$", tamanhos ("P, M, G") e números antes de produzir.

## 6. Estimativa de custo por hora de live (ordem de grandeza)

| Estratégia | Vídeo gerado | Custo aproximado |
|---|---|---|
| A. Material real + lip sync (Sync) + TTS | 0 min gerados, 60 min de lip sync | ~US$ 150–185 |
| B. Híbrida (recomendada): 30% fala OmniHuman, 20% Kling, 50% material real | 18 min OmniHuman + 12 min Kling | ~US$ 150–250 |
| C. Totalmente gerada (Kling + Sync) | 60 min | ~US$ 450–550 (com Veo 3.1: >US$ 1.400) |

O software reaproveita segmentos já aprovados entre lives (biblioteca de segmentos), o que derruba o custo das próximas lives do mesmo produto.

## 7. Decisões

1. **Arquitetura de motores plugáveis** (`VideoEngine`, `TalkingEngine`, `LipSyncEngine`, `TTSEngine`, `AmbienceEngine`), com um registro configurável por perfil. Trocar Kling por Veo, ou fal por auto-hospedado, é mudar a configuração.
2. **fal.ai como primeiro provedor remoto:** uma API de fila única para Kling, OmniHuman, Veo e outros; reduz o número de integrações.
3. **ElevenLabs** como TTS inicial.
4. **Motor local (ffmpeg)** sempre disponível: usa o material original com câmera virtual sutil. Garante que o sistema funciona sem chaves de API e serve de fallback.
5. **Nada de Sora** (descontinuado) e nada de SadTalker/Wav2Lip (qualidade insuficiente).

## 8. Caminho gratuito

O modo padrão do projeto é gratuito (`config.gratuito.toml`):

| Parte | Opção gratuita | Observação |
|---|---|---|
| Vídeo | Material real gravado na loja + câmera virtual local (ffmpeg) | O realismo vem do material; exige mais gravação (~8 min de vídeo variado por hora de live). |
| Voz | Narração gravada por uma pessoa | O mais natural possível, custo zero. |
| Voz sintética | **Piper** (código aberto, MIT, roda em CPU, vozes pt-BR como `pt_BR-faber-medium`) | Boa para narração, menos expressiva que vozes comerciais. |
| Ambiente | Gravação do som da loja no celular | Ou *room tone* gerado localmente. |

**Geração de vídeo gratuita** (Wan2.2-S2V, InfiniteTalk e outros da seção 4) é possível, mas exige placa de vídeo com muita memória. Cotas gratuitas de GPU em nuvem (como as de notebooks gratuitos) costumam ser curtas e instáveis para gerar uma hora de vídeo, por isso esse caminho não está no modo padrão; a arquitetura aceita um adaptador para um servidor próprio quando houver GPU disponível.

## Fontes

- [fal.ai — 10 Best Image-to-Video APIs in 2026](https://fal.ai/learn/tools/best-image-to-video-apis-2026)
- [apiframe — 8 Best AI Video Generation APIs in 2026](https://apiframe.ai/blog/best-ai-video-generation-apis)
- [kursvideoai — Sora 2 vs Veo 3 vs Runway vs Kling](https://kursvideoai.pl/en/blog/sora-vs-veo-vs-runway-vs-kling/)
- [teamday — AI Image & Video API Providers (Nov 2026)](https://www.teamday.ai/blog/ai-image-video-api-providers-comparison-2026)
- [getaiperks — Sora 2 vs Veo 3.1 vs Kling 3.0 vs Runway](https://www.getaiperks.com/en/blogs/44-best-ai-video-generators-2026)
- [MindStudio — Sora vs Veo 3.1 vs Seedance 2](https://www.mindstudio.ai/blog/sora-vs-veo-3-1-vs-seedance-2-comparison-2)
- [Kling — guia do modelo VIDEO 3.0](https://kling.ai/quickstart/klingai-video-3-model-user-guide) e [3.0 Omni](https://kling.ai/quickstart/klingai-video-3-omni-model-user-guide)
- [fal.ai — Kling 3.0 Pro API](https://fal.ai/docs/model-api-reference/video-generation-api/kling-video-v3-pro.md)
- [Magnific — Kling 3 Omni](https://docs.magnific.com/api-reference/video/kling-v3-omni/overview)
- [HeyGen — Best AI Avatar and Talking-Head APIs (2026)](https://www.heygen.com/blog/best-ai-avatar-talking-head-apis)
- [Stork — Talking Head API Pricing 2026](https://www.stork.ai/blog/talking-head-api-pricing-2026)
- [VEED — Best Lip-Sync API 2026](https://www.veed.io/learn/best-lipsync-api)
- [Nereo — Best AI Lip Sync Tools 2026](https://www.nereo.io/blog/best-ai-lip-sync-tools-2026)
- [ElevenLabs — preços da API](https://elevenlabs.io/pricing/api)
- [DEV — TTS APIs para português](https://dev.to/fredpsantos33/best-text-to-speech-apis-for-portuguese-in-2025-iteratools-vs-elevenlabs-vs-openai-tts-3e74)
- [TalkVerse (arXiv 2512.14938)](https://arxiv.org/html/2512.14938)
- [Alibaba Wan2.2-S2V (BetaNews)](https://betanews.com/2025/08/28/alibaba-launches-new-open-source-tool-that-turns-photos-into-video/)
- [InfiniteTalk (Gitee)](https://gitee.com/ITG/InfiniteTalk)
- [WaveSpeed — daVinci-MagiHuman](https://wavespeed.ai/blog/posts/davinci-magihuman-open-source-digital-human-lip-sync-2026)
