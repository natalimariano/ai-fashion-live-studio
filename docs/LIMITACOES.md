# Limitações conhecidas e próximos passos

Este documento registra, sem maquiagem, o que o sistema ainda **não** faz, por que, quais alternativas existem e onde a arquitetura já está preparada para integrá-las.

## 1. Uma hora de vídeo totalmente gerada, com a mesma pessoa, ainda não é confiável

**Situação (nov/2026):** os melhores motores de image-to-video (Kling 3.0/O3, Veo 3.1, Seedance 2.0) geram até ~10–15 s por chamada. A consistência de rosto e roupa entre centenas de gerações independentes ainda deriva: pequenas mudanças de tom do tecido, botões que somem, mãos com dedos a mais.

**O que o sistema faz:** monta a live em segmentos curtos; prioriza material real; cada geração recebe a foto real como referência e um prompt de fidelidade; o QA reprova segmentos gerados cuja cor da peça ou cenário se afasta da referência; só o segmento reprovado é regenerado.

**Alternativas:** motores com *elements*/referências múltiplas (Kling O3), avatares de corpo inteiro (OmniHuman), modelos auto-hospedados de vídeo longo (InfiniteTalk, TalkVerse) — ver `PESQUISA_TECNOLOGIAS.md`.

**Recomendação prática:** a estratégia híbrida (material real + gerações curtas + avatar falante) é hoje o caminho mais realista. Gravar 3–8 minutos de material variado por peça melhora o resultado mais do que qualquer motor.

## 2. Motores remotos implementados, mas não validados com chave real

`engines/fal.py` e `engines/elevenlabs.py` seguem as APIs públicas (fila do fal.ai; endpoint de TTS do ElevenLabs), mas **não foram executados contra os serviços** neste ambiente (sem credenciais). Antes de produzir:

1. Defina `FAL_KEY` e `ELEVENLABS_API_KEY`.
2. Confira na documentação do fal o `model_id` atual e os nomes dos campos de entrada de cada modelo, e ajuste `fields` em `config.pago.toml`.
3. Imagens e áudios vão como *data URI*. Vídeos grandes (lip sync sobre vídeo real) devem ir pelo armazenamento do fal, ainda não implementado (`to_data_uri` tem o ponto de troca).
4. Faça uma geração de teste de cada motor e revise o resultado.

## 2b. Voz gratuita Piper

O motor `piper` foi implementado sobre a API do pacote `piper-tts` e está coberto por testes de configuração, mas a síntese com uma voz pt-BR real não foi executada neste ambiente (o download das vozes estava bloqueado pela rede). Rode um teste curto na sua máquina antes de produzir.

## 3. Verificações de qualidade que dependem de modelos dedicados

| Verificação | Estado | Como completar |
|---|---|---|
| Identidade facial (mesmo rosto) | Interface `IdentityChecker` pronta, sem implementação | Plugar InsightFace/ArcFace (embedding do rosto da referência × quadros) |
| Mãos e dedos deformados | Não implementado | Detector de mãos/pose (ex.: MediaPipe) + regra de contagem de dedos |
| Lip sync (boca × fala) | Só a duração é verificada | Modelo de sincronia áudio-visual (ex.: SyncNet) |
| Tags visuais automáticas (manga visível, caimento…) | Tags vêm do manifesto, escritas por uma pessoa | Modelo de visão-linguagem classificando quadros |

As verificações atuais são estatísticas (cor, histograma, hash perceptual, luminância, loudness). Pegam os defeitos grosseiros, mas não substituem a revisão humana do vídeo final.

## 4. Áudio

- **Respiração e entonação** vêm do próprio motor de voz (ElevenLabs v3/v4 produz pausas e respirações naturais). O sistema **não** insere respirações sintéticas, porque elas soam falsas.
- **Ambiente:** o padrão é um *room tone* discreto (ruído rosa filtrado, −38 dB, cedendo sob a fala). Para ambiente realmente convincente, grave 1–2 minutos do ambiente da loja vazia e configure `[engines.ambience] recording = "…"`.
- O motor `local-silence` serve só para revisar ritmo e plano; não é voz.

## 5. Câmera virtual

A câmera virtual (zoom ≤ 6%, deriva ≤ 1,5%, micro-tremor) dá vida a planos de tripé, mas não cria paralaxe: não há mudança real de perspectiva. Para movimentos de câmera com paralaxe, o caminho é gerar o plano com um motor de vídeo (Runway e Kling aceitam controle de câmera).

## 6. Duração

O sistema **não repete falas** para completar uma hora: se o roteiro cobre 40 minutos, a live tem 40 minutos e o plano avisa. Repetir blocos de fala é algo que lives reais fazem ("pra quem chegou agora…"), mas deve ser escrito no roteiro, com variações, não colado pelo software.

## 7. Transmissão ao vivo

A saída atual é um arquivo MP4. Transmitir por RTMP a partir dos segmentos pré-renderizados é um passo previsto (a linha do tempo já é a fonte da verdade). Qualquer transmissão deve informar que o conteúdo foi produzido com IA — o arquivo já leva esse aviso nos metadados.
