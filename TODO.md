# TODO, iamed-mcp

MCP somente leitura do IA.med (listar, buscar e abrir item do conteúdo publicado). Detalhe e histórico em PROGRESS.md.

---

## STATUS ATUAL DO ROADMAP

### Concluido e deployado
- [x] **Servidor MCP e primeiro deploy** (commit `2b97efb`, merge `cab9d54`; PRs #3 a #13 na main, até `4fb4712`). Conferir o deploy dos PRs #9 a #13 no host de produção antes de tratar como no ar (a conferir; o PROGRESS.md parou em 25/10/2026).

### EM PROGRESSO (parado aqui, para retomar)
- [ ] **Adicionar o conector no claude.ai e testar as três tools.** Nada aberto registrado além disso no PROGRESS.md (estado de 25/10/2026).
  - **Como retomar:** `cd ~/Projetos/iamed-mcp && git log --oneline -10 && make check`; depois ler PROGRESS.md, seção "Próximos passos".

### PROXIMOS PASSOS NA ORDEM
- [ ] **Conector no claude.ai e teste das três tools** (cada passo com ok do Fabiano); fonte: PROGRESS.md, Próximos passos, item 4.
- [ ] **PR no med-ia-app**: entrada em `web/src/lib/mcps.ts` e landing em iamed.cc/mcps; aviso de feature nova pela /push-iamed com texto aprovado; fonte: PROGRESS.md, Próximos passos, item 5.

Detalhe e histórico em PROGRESS.md.

---

## INFRA
Conector HTTP no debian-f (porta 8107, unit de usuário iamed-connector, sandbox), publicado em mcp.iamed.cc/iamed/mcp. Atualizar no host: `git pull`, `uv sync --frozen --no-dev`, reiniciar a unit (passo completo em PROGRESS.md, item 3). Deploy e push só com ok explícito do Fabiano.

## HISTORICO
- 2026-10-16: spec aprovado e versão 0.1.0.
- 2026-10-17 a 2026-10-25: no ar, Funnel trocado por mcp.iamed.cc. Estado detalhado em PROGRESS.md.
- Estado vivo e histórico completo: PROGRESS.md (nada foi movido ou apagado dele).
