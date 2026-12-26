# CLAUDE.md, iamed-mcp

## Estado e turno da noite
- Estado: ler TODO.md (EM PROGRESSO, depois PROXIMOS PASSOS NA ORDEM) e BACKLOG.md na raiz antes de agir. A /stop atualiza o TODO.md.
- Turno da noite (/night-review): branch noite/AAAA-MM-DD, relatório NOITE-AAAA-MM-DD.md na raiz, só commit local.
- Push de branch própria e PR em rascunho, quando o Fabiano pediu o trabalho: ok. Push na main, merge, deploy, publicação e envio externo: só com ok explícito dele (no turno da noite, nada disso).
- Segredo, .env e dado de paciente nunca entram em TODO, BACKLOG, CLAUDE.md ou relatório.
- PROGRESS.md: histórico, decisões e aprendizados até a migração completa pela /stop.

## Sobre este projeto
MCP somente leitura do IA.med: expõe ao Claude o conteúdo publicado mais recente (tools listar_recentes, buscar, abrir_item, agenda_eventos, resumo_da_semana, itens_parecidos e ouvir_podcast), sem dado de usuário. Só a chave anon, nunca a service role.

## Comandos
- `make check` (ruff, mypy e pytest); `make test`, `make lint`, `make typecheck`.
- `make serve` sobe o servidor em stdio.
- `TRANSPORTE=streamable-http HTTP_PORTA=8107 uv run iamed-mcp` sobe em HTTP (modo conector).
- Unit systemd do conector: deploy/iamed-connector.service. Config de exemplo em .env.example.
