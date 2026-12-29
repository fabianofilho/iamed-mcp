# BACKLOG, iamed-mcp

Ideias e itens sem prioridade. O que ganhar ordem vai para o TODO.md. Última revisão: 2026-12-15.

## Ideias
- Token por usuário (v2, só se houver abuso) (entrou em 2026-10-18; revisar em 2027-01-15)
- `content_markdown` de `articles` e `lessons` legível pela anon no Supabase, hoje vazio: correção no med-ia-app, sessão separada (entrou em 2026-10-18; revisar em 2027-01-15)
- Menores adiados da revisão final: ver a seção 12 do spec e o PR (entrou em 2026-10-18; revisar em 2027-01-15)
- Classificar os itens por especialidade com um modelo pequeno, porque hoje poucos têm especialidade e o filtro devolve pouco (entrou em 2026-12-28; revisar em 2027-01-31)
  - Candidato a testar: [Theta](https://weightspacelabs.ai/theta/), que codifica, decodifica e ajusta pesos de outras redes (MIT). Ele não responde pergunta médica: entraria fora do servidor, para ajustar o classificador pequeno, e o conector só leria a especialidade já gravada
  - Comparar, nos mesmos itens rotulados por um médico, com um classificador simples de texto e com um LLM que classifica uma vez. O Theta só fica se ganhar em acerto ou em custo
  - Sem diagnóstico, conduta nem dado de paciente: a tarefa é organizar conteúdo publicado

## Descartado

## Feito
