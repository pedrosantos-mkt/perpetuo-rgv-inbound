# Painel Perpétuo RGV — funil inbound

Painel no ar: https://perpetuo-rgv-inbound.vercel.app (Vercel, time grupo-r3). Responder sempre em português.

## Como trabalhar sem atropelar ninguém (mais de uma pessoa edita este repositório)
- Antes de mexer: `git pull --rebase`. Ao terminar: commit pequeno e `git push` na hora.
- Se o push for recusado: `git pull --rebase` e push de novo. Em conflito, mostrar as duas versões e perguntar qual fica.
- **Nunca** `git push --force`, nunca `git reset --hard` em cima do trabalho de outro.
- **Nunca** publicar direto na Vercel (`vercel deploy`). Publicar só pelo GitHub: push + `gh workflow run atualizar.yml`.
- Mudança só de visual (`template.html`): publicar rápido com `gh workflow run atualizar.yml -f visual=true` (reaproveita os dados da última coleta, ~1 min). Mudança de regra ou de coleta: rodar sem o `-f`.
- Não commitar o que a coleta gera (`data.json`, `index.html`, `site/index.html`, `raw/`): o workflow refaz tudo.
- Tokens (Meta, HubSpot, Clarity, Vercel) ficam só nos secrets do GitHub. Nunca escrever token em arquivo, nem imprimir.

## Como funciona
- `.github/workflows/atualizar.yml` roda a cada 3h: `atualizar.sh` → meta, etapas, material, base, hs, vendas, crm, clarity, build, gerar → publica `site/` na Vercel.
- Visual e regras de tela: `template.html` (o `gerar.py` injeta os dados). Regras de atribuição: `build.py`, `hs.py`, `crm.py`.
- Ciclos em `comum.py` (`CICLOS`); metas em `metas.json`; materiais ricos em `materiais.json`.

## Regras de negócio combinadas
- Leads e MQL só do HubSpot, todas as origens. MQL = negócio do relatório "[CICLO] MQL - PERPÉTUO" criado no ciclo.
- Investimento dos custos = Meta [FF] + Google. Card "Investimento total" mostra topo/meio/fundo (`etapas.py`).
- Vendas do ciclo atual = **cadeiras** (campo Quantidade) do HubSpot: negócio Método RGV que entrou em Dinheiro Em Casa ou depois (pipe principal) ou Contrato Assinado ou depois (pipe Boleto) no ciclo, sem cancelados e sem as origens Convocação Nacional, Resgate Convocação, Live, indicações e Clube R1 (`vendas.py`). Ciclos fechados seguem a regra antiga abaixo.
- Ciclos fechados: vendas = **cadeiras** (coluna D) da Planilha Comercial: canal Perpétuo, produto RGV, coluna L vazia/PERPETUO/MQL/Verificar. De Frente/live só conta se a pessoa já tinha oportunidade Perpétuo ativa com reunião agendada (`vendas.py`). Nunca alterar a planilha.
- Campanhas de material rico (etiquetas em `materiais.json`, ex.: [RAIOXTRIB]) ficam fora do funil do Perpétuo e aparecem só na aba Material Rico.
- MQL vindos de live (`lives.json`: etiqueta da campanha, origem "Live" ou criado sem campanha na hora da live) continuam contando; o Dia a dia mostra a observação ao passar o mouse no MQL do dia.
- Frentes (aba MQL diários frentes) pela UTM do formulário; programas do YouTube pelo utm_source (podcast, dono-com-dono, reality, jornal-r1, cases, china).
- Mudança visual grande: mostrar uma imagem antes de implementar.
