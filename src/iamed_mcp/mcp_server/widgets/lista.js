var raiz = document.getElementById("raiz");
function desenhar(estado) {
  raiz.replaceChildren();
  var d = estado.dados;
  if (estado.erro || !d || !Array.isArray(d.itens)) {
    raiz.appendChild(cabeca("IA.med"));
    var e = el("div", "aviso-vazio");
    e.appendChild(el("span", "titulo", estado.erro ? "Não consegui mostrar o quadro" : "Aguardando o resultado..."));
    if (estado.erro) e.appendChild(el("span", "", "O texto da resposta traz os mesmos itens."));
    raiz.appendChild(e); return;
  }
  var meta = d.total + (d.total === 1 ? " item" : " itens") + (d.pagina > 1 ? ", página " + d.pagina : "");
  raiz.appendChild(cabeca("IA.med", meta));
  if (!d.itens.length) {
    var v = el("div", "aviso-vazio");
    v.appendChild(el("span", "titulo", "Nada encontrado"));
    v.appendChild(el("span", "", "Tente outro tema, mais dias ou menos filtros."));
    raiz.appendChild(v);
  }
  emPartes(raiz, d.itens, function (item) {
    var c = el("section", "item"); c.setAttribute("data-testid", "item");
    c.appendChild(topo(item));
    c.appendChild(el("h3", "nome", item.titulo));
    if (item.resumo) c.appendChild(el("p", "resumo", item.resumo));
    var ch = chips(item); if (ch) c.appendChild(ch);
    c.appendChild(acoes(item, true));
    return c;
  });
  var extras = [];
  if (d.tem_mais) extras.push("Há mais itens: peça a próxima página.");
  raiz.appendChild(rodapeAviso(d.aviso, extras));
}
desenhar({});
Ponte.conectar("iamed-lista", function (r) { desenhar(Ponte.dadosDoResultado(r)); });
