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
