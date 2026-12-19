# Turnip para Poco F6 Pro (Snapdragon 8 Gen 2 / Adreno 740)

## Como instalar o .zip
1. Baixe o `.zip` no celular. **Não descompacte.**
2. No launcher/emulador do port (God of War 3 / Uncharted), abra **Configurações > Driver da GPU > Instalar** (ou "Install driver / Manage drivers").
3. Escolha o `.zip`, selecione o driver novo e reinicie o jogo.
4. Mantenha o driver que já funciona instalado também, para voltar se algo piorar.

## Qual escolher
- **stable** (Mesa 26.3.x): menos chance de regressões. Comece por ele.
- **main** (dev): correções e otimizações mais novas, mas pode quebrar algo.
Um driver só serve para os dois jogos. O código do Turnip não tem otimizações por jogo,
então o que muda de um jogo para outro é **qual versão** você usa e as opções abaixo.

## Ajustes que realmente existem (só se o launcher aceitar variáveis de ambiente)
- `TU_DEBUG=sysmem` : força renderização em memória do sistema. Às vezes corrige glitches/tela preta; pode custar FPS.
- `TU_DEBUG=gmem`   : força o modo em tiles (GMEM). Às vezes dá mais FPS; pode causar artefatos.
- `TU_DEBUG=noubwc` : desliga compressão UBWC. Usado para corrigir texturas corrompidas.
- `TU_DEBUG=noconform` : expõe recursos mesmo sem conformidade total; alguns ports precisam.
- Combine com vírgula, ex.: `TU_DEBUG=sysmem,noubwc`.
Teste um de cada vez: se o jogo já roda "quase perfeito", mexa só no que estiver com problema.

## Dicas de desempenho que não dependem do driver
- Ative o modo Jogo/Desempenho do HyperOS e evite jogar carregando, para não aquecer e reduzir clock.
- Resolução interna e FPS limitado (30/60) no próprio port pesam mais que a versão do driver.

## Variante "autotune-mem" (autotune com memória)

O driver escolhe sozinho, para cada parte da cena, o modo de desenho mais rápido (GMEM ou SYSMEM)
e **guarda o que aprendeu num arquivo por jogo**. Na próxima vez que você abrir o jogo (ou voltar a
uma área já visitada), ele já começa no modo certo, sem precisar testar de novo.

- `autotune-mem`: driver padrão + memória.
- `gow3-noubwc-autotune-mem`: a variante que corrigiu as listras do God of War 3 + memória.
- O arquivo fica em `<pasta de cache do app>/turnip_autotune/<nome do jogo>.tuat` e é salvo a cada 30 s.
- Para desligar só a memória: `TU_AUTOTUNE_MEMORY=0`. Para escolher a pasta: `TU_AUTOTUNE_CACHE_DIR=/caminho`.
- Patch em `patches/autotune_memory.py`.

## Variante "fria" (limitador de fps automático + autotune com memória)

O driver mede quanto tempo o jogo leva para fazer cada quadro e trava o fps no maior degrau
que o jogo consegue manter sem oscilar: 30, 40, 45 ou 60. Ex.: um jogo que pula entre 33 e 45 fps
fica num 30 estável. Isso deixa o ritmo dos quadros regular e reduz o calor, para a CPU (o gargalo)
segurar o clock alto por mais tempo. Se o jogo ficar leve, ele sobe sozinho depois de 3 s com folga.

- `fria`: driver padrão + limitador + autotune com memória.
- `gow3-noubwc-fria`: a variante que corrigiu as listras do God of War 3 + limitador + memória.
- Fixar um valor: `TU_FPS_LIMIT=30` (ou 40, 45...). Desligar: `TU_FPS_LIMIT=0`. Mudar o teto: `TU_FPS_LIMIT_MAX=45`.
- Patch em `patches/fps_limiter.py` / `patches/fps_limiter.c`.

## Variante "completo" (um driver só para todos os jogos)

Reconhece o jogo pelo nome do processo e se ajusta sozinho, como os drivers de PC:

| Jogo | O que liga sozinho |
| --- | --- |
| God of War 3 (port) | `noubwc` (corrige as listras) |
| Uncharted: Legacy of Thieves (PC) | emulação de SSBO do Adreno 7xx |
| Todos | cache de shaders em disco + autotune com memória + limitador de fps automático |

- Desligar os perfis: `TU_GAME_PROFILES=0`. Qualquer variável que você definir vence o perfil.
- Patch em `patches/game_profiles.py`.

### Cache de shaders

No Android o Mesa vem com o cache de shaders em disco desligado. Este driver liga e escolhe sozinho
uma pasta do app, então shaders já compilados não são compilados de novo na próxima vez (menos engasgos).
Para compartilhar com alguém que tenha o mesmo celular e o mesmo .zip: use `TU_SHADER_CACHE_DIR=/pasta`
nos dois e copie a pasta. Desligar: `MESA_SHADER_CACHE_DISABLE=true`. Patch em `patches/shader_cache.py`.

## Variante "completo-v2" (recomendada)

Igual à "completo", mas **sem o autotune com memória**: nos testes ele causou crash no God of War 3
e piscadas no Uncharted (o autotune "profiled" troca o modo de desenho entre quadros). O patch
continua em `patches/autotune_memory.py` para estudo, mas não entra mais no driver.

## Variante "completo-v3" (recomendada)

Igual à v2, mas o perfil do Uncharted não liga mais a emulação de SSBO: ela foi feita para a versão
de PC (DirectX 12), e o Uncharted usado aqui é o port do PS4 (shadPS4). God of War 3 continua com `noubwc`.

## Variante "completo-v4" (para o Uncharted)

O port do Uncharted (uncharted-android) traz um Turnip próprio com correções para o kernel da GPU
do Android (KGSL), sem as quais o jogo trava ou dá falhas de GPU. A v4 usa a mesma base (Mesa 26.2.5)
com essas 23 correções (`patches/uncharted_kgsl/`, licença MIT, ver `SOURCE`) e por cima tudo da v3:
perfis por jogo, cache de shaders e limitador de fps.

## Variante "completo-v5" (base v3 + desempenho de CPU)

A v4 piorou e foi descartada. A v5 parte da v3 (Mesa 26.3.2) e soma duas técnicas de desempenho
tiradas do estudo de drivers:

- **Pedido de CPU ao Android (ADPF):** a cada quadro o driver informa ao Android quanto tempo o jogo
  levou e qual o prazo; o Android sobe o clock e usa o núcleo certo (o equivalente sem root do clock
  fixo dos consoles). Desligar: `TU_ADPF=0`. Android 13 ou mais novo.
- **Compilado para o Snapdragon 8 Gen 2:** ARMv8.2 (atômicos LSE, mais rápidos que os do ARMv8.0)
  e ajuste para o Cortex-X3.
- `completo-v5-sem-adpf`: igual, mas com o ADPF desligado, para comparar.

## Teste 3: "v3-cpu-gpuboost"

Base v3-cpu (a que funcionou) + o pedido de clock máximo da GPU durante o jogo, o mesmo recurso do
kernel (KGSL_PROP_PWR_CONSTRAINT) que o driver oficial da Qualcomm usa. Regular: `TU_GPU_BOOST=85`
(piso de 85%), desligar: `TU_GPU_BOOST=0`. Patch em `patches/gpu_boost.py`.

## Teste 4: "v3-cpu-gmem"

Teste 3 (GPU no clock máximo) piorou e saiu. Teste 4 = v3-cpu + preferir desenhar pela GMEM
(`TU_AUTOTUNE_ALGO=prefer_gmem`, regra fixa do Turnip oficial). Voltar ao padrão:
`TU_AUTOTUNE_ALGO=bandwidth`. Patch em `patches/prefer_gmem.py`.

## Teste 5: "v3-cpu-ubwc"

Teste 4 (prefer_gmem) piorou e travou; saiu. Teste 5 = v3-cpu + `enable_tp_ubwc_flag_hint=1`
(ajuste do firmware novo do Adreno 740) e compressão UBWC religada no God of War 3 (sem noubwc).
Se as listras voltarem, a hipótese está errada: volte para a v3-cpu. Patch em `patches/ubwc_hint.py`.

## Testes 6 e 7 (13/12/2026)

- **Teste 6 (LTO global, forçado com allow-broken-lto):** ótimo no God of War, mas com glitches, e o Uncharted não abria. Descartado.
- **Teste 6b (`lto_turnip` parte 1, LTO só no código do Turnip):** o Uncharted voltou a abrir, mas ainda tinha "imagem dupla" de vez em quando no GoW3.
- **Teste 6c (`lto_turnip` completo, envio/sincronização sem LTO):** "ficou incrível". **É a nova base:** `turnip-26.3.2-stable-v3-cpu-ubwc-lto3-pocoF6Pro.zip`.
- **Teste 7 (Mesa main 27.0-devel):** esquenta mais e a GPU fica mais alta. Descartado.
- **Teste 8 (`lto_util`, LTO também na util):** o FPS piorou e a GPU ficou muito alta. Descartado; a base continua sendo a lto3.
- **Teste 9 (`aniso_cap`, anisotrópico máx. 4x):** não melhorou. Descartado; a base continua sendo a lto3.
- **Teste 10 (`thread64`, waves de 64):** pior que a lto3. Descartado.
- **Medição (MEDIDOR):** a GPU fica 86–95% ocupada; ~15% do tempo vai em limpar a profundidade (sombras 2048x2048 desenhadas sem GMEM por causa da tesselação); as imagens de cor estavam sem UBWC (mutáveis e sem lista de formatos).
- **Teste 12 (`mutable_ubwc`, UBWC nas imagens de cor mutáveis):** "ganho muito bom", com um pouquinho de glitch. **É a nova base:** `turnip-26.3.2-stable-v3-cpu-ubwc-lto3-mubwc-pocoF6Pro.zip`.
- **Limpeza rápida da profundidade:** inviável na Adreno 740, porque o "generic clear" (limpeza por evento) só existe a partir da 750.
- **Teste 13 (`depth_clear_3d`, medido):** limpeza de profundidade 23% mais rápida (z32 359→278 µs, s8 197→146 µs). A medição também confirmou a mubwc: o passe principal do GoW3 caiu de 2,29 ms para 1,26 ms. **Nova base:** `...-lto3-mubwc-dc3d`. No Uncharted o ganho é menor, porque lá o peso está espalhado (compute 23%, passe final em 1440x3200).
- **RITMO (frame_log):** piorou e travou, porque gravar cada quadro no armazenamento dá engasgo. Descartado.
