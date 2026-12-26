var raiz = document.getElementById("raiz");
var PLURAL = { artigo: "Artigos", news: "News", episodio: "Podcasts", aula: "Aulas", repo: "Repositórios" };
function periodo(de, ate) {
  function f(dia) { return new Date(dia + "T00:00:00Z").toLocaleDateString("pt-BR", { day: "numeric", month: "short", timeZone: "UTC" }).replace(/\.$/, ""); }
  return de === ate ? f(de) : f(de) + " a " + f(ate);
}
function secao(titulo, total, itens) {
  raiz.appendChild(el("h2", "faixa-titulo", titulo + " (" + total + ")"));
  itens.forEach(function (item) {
    var c = el("section", "item"); c.setAttribute("data-testid", "item");
    c.appendChild(el("h3", "nome", item.titulo));
    var l = el("div", "linha-topo");
    var d = dataItem(item); if (d) l.appendChild(el("span", "", d));
    if (item.preprint) l.appendChild(el("span", "selo", "Preprint, sem revisão por pares"));
    c.appendChild(l);
    c.appendChild(acoes(item));
    raiz.appendChild(c);
  });
  if (total > itens.length) raiz.appendChild(el("p", "mais", "E mais " + (total - itens.length) + ". Para ver, é só pedir."));
}
function desenhar(estado) {
  raiz.replaceChildren();
  var d = estado.dados;
  if (estado.erro || !d || !Array.isArray(d.grupos)) {
    raiz.appendChild(cabeca("Resumo da semana"));
    raiz.appendChild(vazio(estado.erro ? "Não consegui mostrar o resumo" : "Aguardando o resultado...", estado.erro ? "O texto da resposta traz os mesmos itens." : ""));
    return;
  }
  raiz.appendChild(cabeca("O que saiu", periodo(d.de, d.ate)));
  if (!d.total && !d.eventos_total) raiz.appendChild(vazio("Nada no período", "Peça mais dias."));
  d.grupos.forEach(function (g) { secao(PLURAL[g.tipo] || g.tipo, g.total, g.itens); });
  if (d.eventos_total) secao("Eventos e prazos que vêm", d.eventos_total, d.eventos);
  raiz.appendChild(rodapeAviso("", ["Conta pela data de publicação de cada item. O podcast da semana pode usar outro recorte."]));
}
desenhar({});
Ponte.conectar("iamed-semana", function (r) { desenhar(Ponte.dadosDoResultado(r)); });
