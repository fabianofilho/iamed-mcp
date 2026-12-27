var raiz = document.getElementById("raiz");
var PLURAL = { artigo: "Artigos", news: "Notícias", episodio: "Podcasts", aula: "Aulas", repo: "Repos", eventos: "Eventos" };
var SINGULAR = { artigo: "Artigo", news: "Notícia", episodio: "Podcast", aula: "Aula", repo: "Repo", eventos: "Evento" };
var FONTE = { artigo: "Artigo original", news: "Notícia original", episodio: "Página do episódio", aula: "Fonte da aula", evento: "Site do evento", conferencias: "Site do evento", repo: "Ver o repositório" };
var A_MOSTRA = 3, AVISAR_PRAZO = 7;
function periodo(de, ate) {
  function f(dia, opcoes) { opcoes.timeZone = "UTC"; return new Date(dia + "T00:00:00Z").toLocaleDateString("pt-BR", opcoes).replace(/\.$/, ""); }
  var fim = f(ate, { day: "numeric", month: "short" });
  if (de === ate) return fim;
  return f(de, de.slice(0, 7) === ate.slice(0, 7) ? { day: "numeric" } : { day: "numeric", month: "short" }) + " a " + fim;
}
/* O prazo de trabalho que vence primeiro, se faltar no máximo uma semana. */
function prazoPerto(eventos, hoje) {
  var perto = null;
  (eventos || []).forEach(function (e) {
    if (e.tipo !== "conferencias" || !e.data) return;
    var n = Math.round((Date.parse(diaDe(e.data)) - Date.parse(hoje)) / 86400000);
    if (n >= 0 && n <= AVISAR_PRAZO && (!perto || n < perto.dias)) perto = { dias: n, item: e };
  });
  return perto;
}
function faltam(n) { return n === 0 ? "Último dia" : n === 1 ? "Falta 1 dia" : "Faltam " + n + " dias"; }
function nomeCurto(titulo) { return titulo.split(/[,:(]/)[0].trim() || titulo; }
/* O resumo chega cortado no meio da palavra: volta até o último espaço. */
function resumoInteiro(item) { return item.resumo_cortado ? item.resumo.replace(/\s+\S*$/, "") + "..." : item.resumo; }
/* A lista do tipo no app sai do link do próprio item. */
function listaNoApp(item) { return (item.link_app || "").replace(/^(https?:\/\/[^\/]+\/[^\/?#]+).*$/i, "$1"); }
function quando(item) {
  var d = dataBr(item.data).replace(/ de \d{4}$/, "").replace(/\.$/, "");
  return d && item.tipo === "conferencias" ? "prazo de envio: " + d : d;
}
/* doi.org não diz nada a quem lê, e o podcast já se apresenta pelo nome. */
function veiculo(item) {
  if (item.tipo !== "news" || !Ponte.urlSegura(item.fonte)) return "";
  return hostDe(item.fonte);
}
/* O pedido leva só o id: o título é texto de terceiros e entraria na conversa como fala da pessoa. */
function pedidoDeResumo(item) {
  if (!/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(item.id || "")) return "";
  var artigo = ["este artigo", "o que foi feito, o principal resultado e as limitações"];
  var p = {
    artigo: artigo, news: ["esta notícia", "o que aconteceu e por que importa para o médico"],
    episodio: ["este episódio", "do que ele trata e os pontos principais"], aula: ["esta aula", "do que ela trata"],
    evento: ["este evento", "do que trata, onde e quando"], conferencias: ["esta conferência", "do que trata, quando é e qual o prazo de envio"],
    repo: ["este repositório", "para que serve"]
  }[item.tipo];
  return p ? "Resuma " + p[0] + " do IA.med: " + p[1] + ", com o link da fonte. (id " + item.id + ")" : "";
}
var ESPERA = 10000;
/* O botão e o aviso de quando o assistente não aceita. Sem resposta em 10 s vale como recusa, mas
 * uma aceitação tardia (o host pode pedir confirmação) ainda corrige o texto. */
function resumir(pedido, titulo, cls) {
  var b = el("button", cls, "Resumir aqui"), aviso = el("p", "resumir-aviso"); b.type = "button";
  b.setAttribute("data-testid", "resumir"); aviso.hidden = true; aviso.setAttribute("role", "status");
  function fim(aceitou) {
    b.disabled = aceitou; b.textContent = aceitou ? "Pedido enviado" : "Resumir aqui"; aviso.hidden = aceitou;
    aviso.textContent = aceitou ? "" : 'O assistente não recebeu o pedido. Escreva na conversa: resuma "' + titulo + '", do IA.med.';
  }
  b.addEventListener("click", function () {
    b.disabled = true; b.textContent = "Enviando..."; aviso.hidden = true;
    var espera = setTimeout(function () { fim(false); }, ESPERA);
    Ponte.perguntar(pedido).then(function (aceitou) { clearTimeout(espera); fim(aceitou); });
  });
  return { no: b, aviso: aviso };
}
function relogio(s) { s = Math.floor(s); return Math.floor(s / 60) + ":" + (s % 60 < 10 ? "0" : "") + (s % 60); }

/* O som fica fora das abas: trocar de aba não para o episódio nem esconde o pausar. */
function tocador() {
  var audio = el("audio"), barra = el("section", "som"), b = el("button", "som-botao"), meio = el("div", "som-meio");
  var nome = el("span", "som-nome"), tempo = el("span", "som-tempo"), trilho = el("div", "som-trilho"), feito = el("i"), falhou = false;
  barra.hidden = true; barra.setAttribute("data-testid", "som"); audio.preload = "none"; b.type = "button";
  trilho.appendChild(feito); meio.appendChild(nome); meio.appendChild(tempo); meio.appendChild(trilho);
  tempo.setAttribute("role", "status");
  barra.appendChild(b); barra.appendChild(meio); barra.appendChild(audio);
  function pintar() {
    var d = isFinite(audio.duration) ? audio.duration : 0;
    b.textContent = audio.paused ? "Ouvir" : "Pausar";
    tempo.textContent = falhou ? "O áudio não tocou aqui. Ouça no app." : relogio(audio.currentTime) + (d ? " de " + relogio(d) : "");
    feito.style.width = (d ? 100 * audio.currentTime / d : 0) + "%";
  }
  /* O play() sai no próprio toque, porque o iOS só deixa tocar dentro do gesto. */
  function tocar() {
    falhou = false;
    var p = audio.play();
    if (p && p.catch) p.catch(function (e) { console.warn("[widget] play falhou", e); });
  }
  b.addEventListener("click", function () { if (audio.paused) tocar(); else audio.pause(); });
  ["play", "pause", "ended", "timeupdate", "loadedmetadata"].forEach(function (e) { audio.addEventListener(e, pintar); });
  audio.addEventListener("error", function () { falhou = true; pintar(); });
  return { no: barra, tocar: function (titulo, url) {
    if (audio.src !== url) { audio.src = url; nome.textContent = titulo; }
    barra.hidden = false; tocar(); pintar();
  } };
}

function desenhar(estado) {
  raiz.replaceChildren();
  var d = estado.dados;
  if (estado.erro || !d || !Array.isArray(d.grupos)) {
    raiz.appendChild(cabeca("O que saiu"));
    raiz.appendChild(vazio(estado.erro ? "Não consegui mostrar o resumo" : "Aguardando o resultado...", estado.erro ? "O texto da resposta traz os mesmos itens." : ""));
    return;
  }
  raiz.appendChild(cabeca("O que saiu", periodo(d.de, d.ate)));
  var sons = d.audios || {}, eventos = d.eventos || [];
  function som(item) { return Ponte.urlSegura(sons[item.id]); }
  var abas = d.grupos.map(function (g) {
    /* O episódio que toca aqui vem primeiro. */
    var itens = g.itens.filter(som).concat(g.itens.filter(function (i) { return !som(i); }));
    return { chave: g.tipo, total: g.total, itens: itens };
  });
  if (eventos.length) abas.push({ chave: "eventos", total: d.eventos_total, itens: eventos });
  abas = abas.filter(function (a) { return a.itens.length; });
  if (!abas.length) { raiz.appendChild(vazio("Nada no período", "Peça mais dias.")); return; }

  var fila = el("nav", "abas"), painel = el("div"), player = tocador(), botoes = [];
  fila.setAttribute("aria-label", "Tipo de conteúdo");
  fila.style.gridTemplateColumns = "repeat(" + (abas.length > 4 ? 3 : abas.length) + ", 1fr)";
  abas.forEach(function (aba) {
    var b = el("button", "aba"); b.type = "button"; b.setAttribute("data-testid", "aba");
    b.appendChild(el("b", "", String(aba.total)));
    b.appendChild(el("span", "", (aba.total === 1 ? SINGULAR : PLURAL)[aba.chave] || aba.chave));
    b.addEventListener("click", function () { mostrar(aba); });
    botoes.push(b); fila.appendChild(b);
  });
  raiz.appendChild(fila);
  var perto = prazoPerto(eventos, new Date().toLocaleDateString("sv-SE", { timeZone: "America/Sao_Paulo" }));
  if (perto) {
    var p = el("button", "prazo"), t = el("span"); p.type = "button"; p.setAttribute("data-testid", "prazo");
    t.appendChild(el("b", "", faltam(perto.dias)));
    t.appendChild(document.createTextNode(" para enviar trabalho: " + nomeCurto(perto.item.titulo)));
    p.appendChild(t); p.appendChild(el("i", "seta"));
    p.addEventListener("click", function () { mostrar(abas[abas.length - 1], perto.item); });
    raiz.appendChild(p);
  }
  raiz.appendChild(player.no); raiz.appendChild(painel);

  function mostrar(aba, alvo) {
    botoes.forEach(function (b, i) { b.setAttribute("aria-pressed", String(abas[i] === aba)); });
    painel.replaceChildren();
    var aberto = null, vistos = 0, fim = el("div", "fim");
    function linha(item) {
      var c = el("section", "linha"), topo = el("button", "linha-botao"), texto = el("span", "linha-texto"), dentro = el("div", "dentro");
      c.setAttribute("data-testid", "item"); topo.type = "button"; dentro.hidden = true;
      texto.appendChild(el("span", "nome", item.titulo));
      var pe = el("span", "linha-topo");
      [quando(item), veiculo(item)].forEach(function (x) { if (x) pe.appendChild(el("span", "", x)); });
      if (item.preprint) pe.appendChild(el("span", "selo", "Preprint, sem revisão por pares"));
      texto.appendChild(pe); topo.appendChild(texto); topo.appendChild(el("i", "seta"));
      if (item.resumo) dentro.appendChild(el("p", "resumo", resumoInteiro(item)));
      var a = el("div", "acoes"), app = Ponte.urlSegura(item.link_app), fonte = Ponte.urlSegura(item.fonte), toca = som(item);
      var pedido = Ponte.emHost ? pedidoDeResumo(item) : "", resumo = pedido && resumir(pedido, item.titulo, toca ? "btn" : "btn primario");
      if (resumo && !toca) { resumo.no.className += " largo"; a.appendChild(resumo.no); }
      if (toca) {
        var o = el("button", "btn primario" + (resumo ? " largo" : ""), "Ouvir aqui"); o.type = "button"; o.setAttribute("data-testid", "ouvir");
        o.addEventListener("click", function () { player.tocar(item.titulo, toca); });
        a.appendChild(o);
        if (resumo) a.appendChild(resumo.no);
      }
      if (app) a.appendChild(botao(toca || resumo ? "btn" : "btn primario", app, "Abrir no app"));
      if (fonte && !toca) a.appendChild(botao("btn", fonte, hostDe(fonte) === "open.spotify.com" ? "Ouvir no Spotify" : FONTE[item.tipo] || "Fonte"));
      dentro.appendChild(a); if (resumo) dentro.appendChild(resumo.aviso);
      c.appendChild(topo); c.appendChild(dentro);
      function abrir(sim) { dentro.hidden = !sim; topo.setAttribute("aria-expanded", String(sim)); }
      topo.addEventListener("click", function () {
        var abre = dentro.hidden;
        if (aberto) aberto(false);
        abrir(abre); aberto = abre ? abrir : null;
      });
      abrir(false);
      return { no: c, abrir: abrir };
    }
    function mais(quantos) {
      aba.itens.slice(vistos, vistos + quantos).forEach(function (item) {
        var l = linha(item); painel.insertBefore(l.no, fim);
        if (alvo ? item === alvo : !vistos && !aberto) { l.abrir(true); aberto = l.abrir; }
      });
      vistos = Math.min(vistos + quantos, aba.itens.length);
      fim.replaceChildren();
      var faltando = aba.itens.length - vistos, lista = Ponte.urlSegura(listaNoApp(aba.itens[0]));
      if (faltando) {
        var b = el("button", "", "Ver mais " + faltando); b.type = "button"; b.setAttribute("data-testid", "ver-mais");
        b.addEventListener("click", function () { mais(faltando); });
        fim.appendChild(b);
      }
      if (lista) fim.appendChild(botao("", lista, "Todos no app"));
    }
    painel.appendChild(fim);
    mais(alvo ? Math.max(A_MOSTRA, aba.itens.indexOf(alvo) + 1) : A_MOSTRA);
  }
  mostrar(abas[0]);
}
desenhar({});
Ponte.conectar("iamed-semana", function (r) { desenhar(Ponte.dadosDoResultado(r)); });
