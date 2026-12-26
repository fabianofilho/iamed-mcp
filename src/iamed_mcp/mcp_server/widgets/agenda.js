var raiz = document.getElementById("raiz");
/* O dia do evento como AAAA-MM-DD: sem hora (meia-noite UTC) vale o próprio dia. */
function diaDe(iso) {
  var fuso = /T00:00:00(\.0+)?(Z|\+00:00)$/.test(iso) ? "UTC" : "America/Sao_Paulo";
  return new Date(iso).toLocaleDateString("sv-SE", { timeZone: fuso });
}
function parteDoDia(dia, opcoes) {
  opcoes.timeZone = "UTC";
  return new Date(dia + "T00:00:00Z").toLocaleDateString("pt-BR", opcoes).replace(/\.$/, "");
}
/* Em conferência a data é o prazo para enviar trabalho; nos outros, o dia do evento. */
function quandoSera(tipo, dia, hoje) {
  var n = Math.round((Date.parse(dia) - Date.parse(hoje)) / 86400000), prazo = tipo === "conferencias";
  if (n < 0) return prazo ? "prazo encerrado" : "já começou";
  var quando = n === 0 ? "hoje" : n === 1 ? "amanhã" : "em " + n + " dias";
  return prazo ? "prazo " + quando : quando;
}
function desenhar(estado) {
  raiz.replaceChildren();
  var d = estado.dados;
  if (estado.erro || !d || !Array.isArray(d.itens)) {
    raiz.appendChild(cabeca("Agenda de IA na medicina"));
    raiz.appendChild(vazio(estado.erro ? "Não consegui mostrar a agenda" : "Aguardando o resultado...", estado.erro ? "O texto da resposta traz os mesmos eventos." : ""));
    return;
  }
  raiz.appendChild(cabeca("Agenda de IA na medicina", d.total + (d.total === 1 ? " data" : " datas") + (d.pagina > 1 ? ", página " + d.pagina : "")));
  if (!d.itens.length) raiz.appendChild(vazio("Nenhum evento no período", "Peça mais dias à frente."));
  var hoje = new Date().toLocaleDateString("sv-SE", { timeZone: "America/Sao_Paulo" }), mes = "";
  emPartes(raiz, d.itens, function (item) {
    var parte = document.createDocumentFragment();
    var dia = item.data ? diaDe(item.data) : "";
    if (dia.slice(0, 7) !== mes) {
      mes = dia.slice(0, 7);
      parte.appendChild(el("h2", "faixa-titulo", parteDoDia(dia, { month: "long", year: "numeric" })));
    }
    var c = el("section", "item evento"); c.setAttribute("data-testid", "evento");
    var q = el("div", "quando");
    q.appendChild(el("span", "numero", parteDoDia(dia, { day: "numeric" })));
    q.appendChild(el("span", "", parteDoDia(dia, { weekday: "short" })));
    c.appendChild(q);
    var corpo = el("div", "corpo");
    corpo.appendChild(el("h3", "nome", item.titulo));
    var l = el("div", "linha-topo");
    l.appendChild(el("span", "falta", quandoSera(item.tipo, dia, hoje)));
    l.appendChild(el("span", "", item.tipo === "conferencias" ? "Envio de trabalhos" : "Evento"));
    if (item.escopo) l.appendChild(el("span", "", item.escopo));
    corpo.appendChild(l);
    if (item.resumo) corpo.appendChild(el("p", "resumo", item.resumo));
    corpo.appendChild(acoes(item));
    c.appendChild(corpo);
    parte.appendChild(c);
    return parte;
  });
  var extras = ["Evento: dia em que começa. Envio de trabalhos: prazo da conferência, que acontece depois. Confira na fonte antes de se programar."];
  if (d.tem_mais) extras.push("Há mais eventos: peça a próxima página.");
  raiz.appendChild(rodapeAviso("", extras));
}
desenhar({});
Ponte.conectar("iamed-agenda", function (r) { desenhar(Ponte.dadosDoResultado(r)); });
