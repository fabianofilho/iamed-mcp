var raiz = document.getElementById("raiz");
function desenhar(estado) {
  raiz.replaceChildren();
  var d = estado.dados;
  raiz.appendChild(cabeca("Itens parecidos"));
  if (estado.erro || !d || typeof d.encontrado !== "boolean") {
    raiz.appendChild(vazio(estado.erro ? "Não consegui mostrar o quadro" : "Aguardando o resultado...", estado.erro ? "O texto da resposta traz os mesmos itens." : ""));
    return;
  }
  if (!d.encontrado || !d.origem) { raiz.appendChild(vazio("Item não encontrado", "Peça a partir de um item de uma busca.")); return; }
  var o = el("section", "origem");
  o.appendChild(el("span", "", "Parecidos com"));
  o.appendChild(el("strong", "", d.origem.titulo));
  raiz.appendChild(o);
  if (!d.itens.length) raiz.appendChild(vazio("Nada parecido o bastante", "Isso não quer dizer que não exista: tente buscar pelo tema."));
  d.itens.forEach(function (item) {
    var c = el("section", "item"); c.setAttribute("data-testid", "item");
    c.appendChild(topo(item));
    c.appendChild(el("h3", "nome", item.titulo));
    if (item.resumo) c.appendChild(el("p", "resumo", item.resumo));
    if (item.em_comum && item.em_comum.length) c.appendChild(el("p", "comum", "Em comum: " + item.em_comum.join(", ")));
    c.appendChild(acoes(item, true));
    raiz.appendChild(c);
  });
  raiz.appendChild(rodapeAviso("", ["Comparação pelas palavras do título e do resumo: confira se o assunto é mesmo o mesmo."]));
}
desenhar({});
Ponte.conectar("iamed-parecidos", function (r) { desenhar(Ponte.dadosDoResultado(r)); });
