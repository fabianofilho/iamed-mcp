# Changelog

## Não lançado

- Cartões: item com data sem hora (meia-noite UTC) aparecia com o dia anterior, porque a
  data era convertida para o fuso de São Paulo. Agora mostra o próprio dia.
- Widgets MCP App: `listar_recentes` e `buscar` desenham uma lista de cartões
  (`ui://iamed/lista`) e `abrir_item` um cartão detalhado (`ui://iamed/item`), cada
  um num HTML único e autocontido (`mcp_server/widgets/`), com `_meta.ui.resourceUri`
  na tool. O texto da resposta não muda (campo `aviso` e links inclusos): telas que
  não desenham o quadro, como o Claude Code no iPhone, seguem com o texto. O widget
  não faz requisição e só abre `link_app` e `fonte` (http e https) pelo host. O
  claude.ai guarda a lista de ferramentas por até 6 h: use Refresh tools list no
  conector para ver os widgets.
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
