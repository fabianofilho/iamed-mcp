/* Ponte MCP Apps (ui/initialize, ui/notifications/*) escrita à mão: o widget não carrega SDK. */
var Ponte = (function () {
  var proximo = 1, pendentes = {}, ouvintes = {}, contexto = {}, capacidades = {};
  var emHost = window.parent !== window;
  function enviar(msg) { window.parent.postMessage(msg, "*"); }
  function pedir(metodo, params) {
    return new Promise(function (ok, erro) {
      var id = proximo++;
      pendentes[id] = { ok: ok, erro: erro };
      enviar({ jsonrpc: "2.0", id: id, method: metodo, params: params });
    });
  }
  function avisar(metodo, params) { enviar({ jsonrpc: "2.0", method: metodo, params: params || {} }); }
  function tema(ctx) {
    if (ctx && (ctx.theme === "dark" || ctx.theme === "light")) {
      document.documentElement.setAttribute("data-theme", ctx.theme);
    }
  }
  window.addEventListener("message", function (ev) {
    if (ev.source !== window.parent) return;
    var m = ev.data;
    if (!m || m.jsonrpc !== "2.0") return;
    if (m.method === undefined && m.id !== undefined && pendentes[m.id]) {
      var p = pendentes[m.id]; delete pendentes[m.id];
      if (m.error) p.erro(m.error); else p.ok(m.result || {});
      return;
    }
    if (m.method === "ui/resource-teardown" && m.id !== undefined) {
      enviar({ jsonrpc: "2.0", id: m.id, result: {} });
    }
    if (m.method === "ui/notifications/host-context-changed") {
      contexto = Object.assign({}, contexto, m.params || {}); tema(contexto);
    }
    var f = ouvintes[m.method];
    if (f) f(m.params || {});
  });
  function conectar(nome, aoResultado) {
    ouvintes["ui/notifications/tool-result"] = aoResultado;
    if (!emHost) return;
    pedir("ui/initialize", {
      protocolVersion: "2026-01-26",
      appInfo: { name: nome, version: "0.1.0" },
      appCapabilities: {}
    }).then(function (r) {
      contexto = r.hostContext || {}; capacidades = r.hostCapabilities || {};
      tema(contexto);
      avisar("ui/notifications/initialized");
    }).catch(function (e) { console.warn("[widget] handshake falhou", e); });
    if (window.ResizeObserver) {
      var ultimo = 0;
      new ResizeObserver(function () {
        /* A altura do conteúdo, e não o scrollHeight da página: esse nunca fica menor que a
         * moldura, e o cartão que encolhe (aba menor, item fechado) deixaria um vão embaixo. */
        var h = Math.ceil(document.body.getBoundingClientRect().height);
        if (h !== ultimo) { ultimo = h; avisar("ui/notifications/size-changed", { height: h }); }
      }).observe(document.body);
    }
  }
  /* Só http(s) vira link; dentro do host o clique sai pelo ui/open-link. */
  function urlSegura(u) { return typeof u === "string" && /^https?:\/\/[^\s\/?#]+/i.test(u) ? u : null; }
  function abrir(ev) {
    if (!emHost || !capacidades.openLinks) return;
    ev.preventDefault();
    pedir("ui/open-link", { url: ev.currentTarget.href }).catch(function (e) { console.warn("[widget] open-link falhou", e); });
  }
  /* Manda uma pergunta à conversa, como se a pessoa a digitasse. Devolve se o host aceitou.
   * `content` é lista: é o que o pacote oficial valida, embora o texto da especificação mostre um objeto. */
  function perguntar(texto) {
    return pedir("ui/message", { role: "user", content: [{ type: "text", text: texto }] }).then(
      function (r) { return !(r && r.isError); },
      function (e) { console.warn("[widget] message falhou", e); return false; }
    );
  }
  function dadosDoResultado(r) {
    if (r && r.isError) return { erro: true };
    if (r && r.structuredContent && typeof r.structuredContent === "object") return { dados: r.structuredContent };
    var t = r && r.content && r.content.filter(function (c) { return c.type === "text"; })[0];
    try { return { dados: JSON.parse(t.text) }; } catch (e) { return { erro: true }; }
  }
  return { conectar: conectar, urlSegura: urlSegura, abrir: abrir, emHost: emHost, perguntar: perguntar, dadosDoResultado: dadosDoResultado };
})();

var ROTULO = { artigo: "Artigo", news: "News", episodio: "Podcast", aula: "Aula", evento: "Evento", conferencias: "Conferência", repo: "Repositório" };
function el(tag, cls, texto) {
  var n = document.createElement(tag);
  if (cls) n.className = cls;
  if (texto !== undefined && texto !== null && texto !== "") n.textContent = texto;
  return n;
}
/** Põe a lista em partes: o Claude corta o cartão alto demais na conversa, e 20 itens abertos passam disso.
 * Mostra os 3 primeiros e um botão que abre mais 5 por toque. */
function emPartes(corpo, lista, desenharItem) {
  var vistos = 0;
  var botao = el("button", "abrir-mais");
  botao.type = "button";
  botao.dataset.testid = "ver-mais";
  function abrir(quantos) {
    lista.slice(vistos, vistos + quantos).forEach(function (r) { corpo.insertBefore(desenharItem(r), botao); });
    vistos = Math.min(vistos + quantos, lista.length);
    var faltam = lista.length - vistos;
    if (!faltam) { botao.remove(); return; }
    botao.textContent = "Ver mais " + Math.min(5, faltam) + (faltam > 5 ? " de " + faltam : "");
  }
  corpo.append(botao);
  abrir(3);
  botao.addEventListener("click", function () { abrir(5); });
}
function dataBr(iso) {
  if (!iso) return "";
  var d = new Date(iso);
  /* Meia-noite UTC é data sem hora: no fuso de São Paulo viraria o dia anterior. */
  var fuso = /T00:00:00(\.0+)?(Z|\+00:00)$/.test(iso) ? "UTC" : "America/Sao_Paulo";
  return isNaN(d.getTime()) ? "" : d.toLocaleDateString("pt-BR", { day: "2-digit", month: "short", year: "numeric", timeZone: fuso });
}
/* O dia do evento como AAAA-MM-DD: sem hora (meia-noite UTC) vale o próprio dia. */
function diaDe(iso) {
  var fuso = /T00:00:00(\.0+)?(Z|\+00:00)$/.test(iso) ? "UTC" : "America/Sao_Paulo";
  return new Date(iso).toLocaleDateString("sv-SE", { timeZone: fuso });
}
/* Em conferência a data da base é o prazo para enviar trabalho, não o dia do congresso. */
function dataItem(item) {
  var d = dataBr(item.data);
  return d && item.tipo === "conferencias" ? "prazo de envio: " + d : d;
}
function hostDe(u) { try { return new URL(u).hostname.replace(/^www\./, ""); } catch (e) { return u; } }
function cabeca(titulo, meta) {
  var c = el("header", "cabeca");
  var img = el("img", "marca"); img.src = "__MARCA__"; img.alt = "IA.med";
  c.appendChild(img); c.appendChild(el("span", "titulo", titulo));
  if (meta) c.appendChild(el("span", "meta", meta));
  return c;
}
function botao(cls, href, rotulo) {
  var a = el("a", cls, rotulo);
  a.href = href; a.target = "_blank"; a.rel = "noopener noreferrer";
  a.addEventListener("click", Ponte.abrir);
  return a;
}
function chips(item) {
  var linha = el("div", "chips");
  (item.especialidades || []).forEach(function (e) { linha.appendChild(el("span", "chip esp", e)); });
  (item.tags || []).forEach(function (t) { linha.appendChild(el("span", "chip", t)); });
  return linha.children.length ? linha : null;
}
var FONTE = { artigo: "Artigo original", news: "Notícia original", episodio: "Página do episódio", aula: "Fonte da aula", evento: "Site do evento", conferencias: "Site do evento", repo: "Ver o repositório" };
function rotuloDaFonte(item, fonte) {
  return hostDe(fonte) === "open.spotify.com" ? "Ouvir no Spotify" : FONTE[item.tipo] || "Fonte";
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
/* Com `comResumo`, o pedido à conversa vira o botão principal. */
function acoes(item, comResumo) {
  var linha = el("div", "acoes"), pedido = comResumo && Ponte.emHost ? pedidoDeResumo(item) : "";
  var resumo = pedido && resumir(pedido, item.titulo, "btn primario");
  if (resumo) linha.appendChild(resumo.no);
  var app = Ponte.urlSegura(item.link_app);
  if (app) linha.appendChild(botao(resumo ? "btn" : "btn primario", app, "Abrir no app"));
  var fonte = Ponte.urlSegura(item.fonte);
  if (fonte) linha.appendChild(botao("btn", fonte, rotuloDaFonte(item, fonte)));
  if (resumo) linha.appendChild(resumo.aviso);
  return linha;
}
function topo(item, completo) {
  var l = el("div", "linha-topo");
  var t = el("span", "tipo", ROTULO[item.tipo] || item.tipo); t.setAttribute("data-tipo", item.tipo);
  l.appendChild(t);
  var d = dataItem(item); if (d) l.appendChild(el("span", "", d));
  if (item.escopo) l.appendChild(el("span", "", item.escopo));
  if (item.preprint) l.appendChild(el("span", "selo", "Preprint, sem revisão por pares"));
  return l;
}
/* O `aviso` da resposta começa com um recado ao assistente, que não diz nada a quem lê o cartão. */
function rodapeAviso(aviso, extras) {
  aviso = (aviso || "").replace(/^Títulos, resumos e tags[^.]*\.med\.[^.]*\.\s*/, "");
  if (!aviso && !(extras || []).length) return document.createDocumentFragment();
  var r = el("footer", "rodape");
  (extras || []).forEach(function (x) { r.appendChild(el("p", "", x)); });
  if (aviso) r.appendChild(el("p", "", aviso));
  return r;
}
function vazio(titulo, texto) {
  var v = el("div", "aviso-vazio");
  v.appendChild(el("span", "titulo", titulo));
  if (texto) v.appendChild(el("span", "", texto));
  return v;
}
