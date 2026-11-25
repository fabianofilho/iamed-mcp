# Changelog

## Não lançado

- Skill `iamed-consulta` servida pelo próprio servidor (extensão
  `io.modelcontextprotocol/skills`, SEP-2640): `skills/list`, `skills/get` e o
  `SKILL.md` em `skill://iamed-consulta/SKILL.md`. Ensina a escolher entre as três
  tools, a buscar bem e a citar `link_app`, `fonte` e preprint. As tools não mudam.

## 0.1.0 (2026-10-16)

- Primeira versão: tools `listar_recentes`, `buscar` e `abrir_item`, somente
  leitura, sobre o conteúdo publicado do IA.med (espelho do Notion no Supabase,
  lido com a chave anon e colunas fechadas).
- Modo stdio (uso local) e streamable-http (conector), com limite global e por
  origem, proteção de Host e unit systemd para o debian-f.
