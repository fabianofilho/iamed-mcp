var raiz = document.getElementById("raiz");
function desenhar(estado) {
  raiz.replaceChildren();
  var d = estado.dados;
  raiz.appendChild(cabeca("IA.med"));
  if (estado.erro || !d || typeof d.encontrado !== "boolean") {
    var e = el("div", "aviso-vazio");
    e.appendChild(el("span", "titulo", estado.erro ? "Não consegui mostrar o item" : "Aguardando o resultado..."));
    if (estado.erro) e.appendChild(el("span", "", "O texto da resposta traz os mesmos dados."));
    raiz.appendChild(e); return;
  }
  if (!d.encontrado || !d.item) {
    var v = el("div", "aviso-vazio");
    v.appendChild(el("span", "titulo", "Item não encontrado"));
    v.appendChild(el("span", "", "Use o id de um item de listar_recentes ou buscar."));
    raiz.appendChild(v);
    raiz.appendChild(rodapeAviso(d.aviso));
    return;
  }
  var item = d.item;
  var c = el("section", "item"); c.setAttribute("data-testid", "item");
  c.appendChild(topo(item));
  c.appendChild(el("h2", "nome", item.titulo));
  if (item.organizador) c.appendChild(el("p", "", "Organizador: " + item.organizador));
  if (item.resumo) {
    var r = el("p", "resumo-completo", item.resumo);
    r.style.whiteSpace = "pre-line"; r.style.margin = "0 0 8px"; r.style.overflowWrap = "anywhere";
    c.appendChild(r);
  }
  if (item.resumo_cortado) c.appendChild(el("p", "", "Resumo cortado; o texto completo fica no app."));
  var ch = chips(item); if (ch) c.appendChild(ch);
  c.appendChild(acoes(item));
  raiz.appendChild(c);
  raiz.appendChild(rodapeAviso(d.aviso));
}
desenhar({});
Ponte.conectar("iamed-item", function (r) { desenhar(Ponte.dadosDoResultado(r)); });
