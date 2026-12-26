var raiz = document.getElementById("raiz");
var VELOCIDADES = [1, 1.25, 1.5, 2];
var ICONES = {
  proximo: "M5 6.2v11.6a.8.8 0 0 0 1.2.7l8.6-5.8a.8.8 0 0 0 0-1.4L6.2 5.5a.8.8 0 0 0-1.2.7zM16.5 5.5h2.5v13h-2.5z",
  tocar: "M8 5.2v13.6a.8.8 0 0 0 1.2.7l11-6.8a.8.8 0 0 0 0-1.4l-11-6.8a.8.8 0 0 0-1.2.7z",
  pausar: "M7 4.5h3.2a.8.8 0 0 1 .8.8v13.4a.8.8 0 0 1-.8.8H7a.8.8 0 0 1-.8-.8V5.3a.8.8 0 0 1 .8-.8zm6.8 0H17a.8.8 0 0 1 .8.8v13.4a.8.8 0 0 1-.8.8h-3.2a.8.8 0 0 1-.8-.8V5.3a.8.8 0 0 1 .8-.8z"
};
function relogio(s) {
  var h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, r = (s % 60 < 10 ? "0" : "") + (s % 60);
  return h ? h + ":" + (m < 10 ? "0" : "") + m + ":" + r : (m < 10 ? "0" : "") + m + ":" + r;
}
/* O capítulo em que o tempo está; -1 antes do primeiro. */
function capituloEm(capitulos, segundos) {
  var atual = -1;
  capitulos.forEach(function (c, i) { if (segundos >= c.inicio) atual = i; });
  return atual;
}
/* O play() sai no próprio toque, porque o iOS só deixa tocar dentro do gesto. */
function tocarEm(audio, segundos) {
  if (audio.readyState >= 1) audio.currentTime = segundos;
  else audio.addEventListener("loadedmetadata", function () { audio.currentTime = segundos; }, { once: true });
  tocar(audio);
}
function tocar(audio) {
  var p = audio.play();
  if (p && p.catch) p.catch(function (e) { console.warn("[widget] play falhou", e); });
}
function icone(nome) {
  var ns = "http://www.w3.org/2000/svg", s = document.createElementNS(ns, "svg"), p = document.createElementNS(ns, "path");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); s.setAttribute("class", "ic-" + nome);
  p.setAttribute("d", ICONES[nome]); s.appendChild(p);
  return s;
}
function controle(cls, rotulo, texto, aoTocar) {
  var b = el("button", cls, texto); b.type = "button"; b.setAttribute("aria-label", rotulo);
  b.addEventListener("click", aoTocar);
  return b;
}
function linhaDeToque(tempo, titulo, testid) {
  var b = el("button", "faixa-som"); b.type = "button"; b.setAttribute("data-testid", testid);
  b.appendChild(tempo); b.appendChild(el("span", "", titulo));
  return b;
}
/* Duas camadas iguais de barras: a de cima, acesa, é recortada no ponto em que o áudio está. */
function barras(onda, cls) {
  var c = el("div", "barras " + cls);
  (onda || "").split("").forEach(function (h) {
    var b = el("i"); b.style.height = 10 + parseInt(h, 16) * 6 + "%"; c.appendChild(b);
  });
  if (!onda) c.className += " lisa";
  return c;
}
function player(ep) {
  var audio = el("audio"), caps = ep.capitulos, total = ep.duracao || 0, inicio = 0, p = el("section", "player");
  p.setAttribute("data-testid", "episodio"); audio.preload = "none";
  var som = Ponte.urlSegura(ep.audio); if (som) audio.src = som;
  function duracao() { return isFinite(audio.duration) && audio.duration > 0 ? audio.duration : total; }
  /* Antes de carregar, currentTime é zero: `inicio` guarda onde a pessoa mandou começar. */
  function tempo() { return audio.readyState >= 1 ? audio.currentTime : inicio; }
  function ir(s) {
    s = Math.max(0, Math.min(s, Math.max(0, duracao() - 1)));
    if (audio.readyState >= 1) { audio.currentTime = s; pintar(); }
    else { inicio = s; tocarEm(audio, s); }
  }

  var alto = el("div", "player-topo"), capa = el("img", "capa"), dir = el("div", "player-titulo");
  capa.src = "__CAPA__"; capa.alt = "Capa do podcast IA.med"; alto.appendChild(capa);
  dir.appendChild(el("span", "olho", "Podcast IA.med da semana"));
  dir.appendChild(el("h3", "nome", ep.titulo.replace(/^IA\.med da semana · /, "")));
  var agora = el("p", "agora", ep.resumo); dir.appendChild(agora);
  alto.appendChild(dir); p.appendChild(alto);

  var onda = el("div", "onda"); onda.tabIndex = 0;
  [["role", "slider"], ["aria-label", "Posição no episódio"], ["aria-valuemin", "0"], ["data-testid", "onda"]].forEach(function (a) { onda.setAttribute(a[0], a[1]); });
  var acesa = barras(ep.onda, "acesa");
  onda.appendChild(barras(ep.onda, "apagada")); onda.appendChild(acesa);
  if (total) caps.forEach(function (c) { var m = el("b"); m.style.left = 100 * c.inicio / total + "%"; onda.appendChild(m); });
  p.appendChild(onda);
  var tempos = el("div", "tempos"), t1 = el("span", "", "00:00"), t2 = el("span");
  tempos.appendChild(t1); tempos.appendChild(t2); p.appendChild(tempos);

  var linha = el("div", "controles"), v = 0;
  var veloz = controle("ctl", "Velocidade 1x", "1x", function () {
    v = (v + 1) % VELOCIDADES.length; audio.playbackRate = audio.defaultPlaybackRate = VELOCIDADES[v];
    veloz.textContent = String(VELOCIDADES[v]).replace(".", ",") + "x"; veloz.setAttribute("aria-label", "Velocidade " + veloz.textContent);
  });
  var principal = controle("principal", "Tocar", "", function () { if (audio.paused) tocar(audio); else audio.pause(); });
  principal.setAttribute("data-testid", "tocar"); principal.appendChild(icone("tocar")); principal.appendChild(icone("pausar"));
  linha.appendChild(veloz);
  linha.appendChild(controle("ctl", "Voltar 15 segundos", "-15", function () { ir(tempo() - 15); }));
  linha.appendChild(principal);
  linha.appendChild(controle("ctl", "Avançar 15 segundos", "+15", function () { ir(tempo() + 15); }));
  var seguinte = controle("ctl", "Próximo capítulo", "", function () {
    var c = caps[capituloEm(caps, tempo()) + 1]; if (c) ir(c.inicio);
  });
  seguinte.appendChild(icone("proximo")); seguinte.hidden = !caps.length; linha.appendChild(seguinte); p.appendChild(linha);
  var falha = el("p", "falha-som", "O áudio não tocou aqui. Ouça no app ou no Spotify."); falha.hidden = true;
  falha.setAttribute("role", "status"); p.appendChild(falha);

  var aoMudar = function () {}, ultimo = -2;
  function pintar() {
    var d = duracao(), t = tempo(), f = d ? Math.min(1, t / d) : 0, i = capituloEm(caps, t), s = Math.floor(t);
    acesa.style.clipPath = "inset(0 " + (100 - 100 * f) + "% 0 0)";
    t1.textContent = relogio(s); t2.textContent = d ? relogio(Math.round(d)) : "";
    onda.setAttribute("aria-valuemax", String(Math.round(d))); onda.setAttribute("aria-valuenow", String(s));
    onda.setAttribute("aria-valuetext", relogio(s) + (d ? " de " + relogio(Math.round(d)) : ""));
    if (!t && audio.paused) i = -1;
    if (i !== ultimo) { ultimo = i; agora.textContent = i >= 0 ? caps[i].titulo : ep.resumo; aoMudar(i); }
  }
  function quadro() { pintar(); if (!audio.paused) requestAnimationFrame(quadro); }
  function estado() {
    var toca = !audio.paused; p.classList.toggle("tocando", toca); raiz.classList.toggle("tocando", toca);
    principal.setAttribute("aria-label", toca ? "Pausar" : "Tocar");
    if (toca) requestAnimationFrame(quadro); else pintar();
  }
  audio.addEventListener("play", estado); audio.addEventListener("pause", estado); audio.addEventListener("ended", estado);
  ["loadedmetadata", "seeked", "timeupdate"].forEach(function (e) { audio.addEventListener(e, pintar); });
  audio.addEventListener("playing", function () { falha.hidden = true; });
  audio.addEventListener("error", function () { falha.hidden = false; estado(); });
  function noPonto(ev) { var r = onda.getBoundingClientRect(); return duracao() * Math.max(0, Math.min(1, (ev.clientX - r.left) / r.width)); }
  var arrasta = false;
  onda.addEventListener("pointerdown", function (ev) { arrasta = true; onda.setPointerCapture(ev.pointerId); });
  onda.addEventListener("pointermove", function (ev) { if (arrasta && audio.readyState >= 1) ir(noPonto(ev)); });
  onda.addEventListener("pointercancel", function () { arrasta = false; });
  onda.addEventListener("pointerup", function (ev) { if (arrasta) { arrasta = false; if (duracao()) ir(noPonto(ev)); } });
  onda.addEventListener("keydown", function (ev) {
    var passo = { ArrowLeft: -5, ArrowDown: -5, ArrowRight: 5, ArrowUp: 5, PageDown: -30, PageUp: 30 }[ev.key];
    if (ev.key === "Home") ir(0); else if (ev.key === "End") ir(duracao()); else if (passo) ir(tempo() + passo); else return;
    ev.preventDefault();
  });
  p.appendChild(audio);
  return { no: p, audio: audio, tocarEm: function (s) { inicio = s; tocarEm(audio, s); }, pintar: pintar, aoMudar: function (f) { aoMudar = f; ultimo = -2; pintar(); } };
}
function desenhar(estado, escolhido, jaToca) {
  raiz.replaceChildren(); raiz.classList.remove("tocando");
  var d = estado.dados;
  if (estado.erro || !d || !Array.isArray(d.episodios)) {
    raiz.appendChild(cabeca("IA.med da semana"));
    raiz.appendChild(vazio(estado.erro ? "Não consegui abrir o podcast" : "Aguardando o resultado...", estado.erro ? "O texto da resposta traz os episódios." : ""));
    return;
  }
  if (!d.episodios.length) {
    raiz.appendChild(cabeca("IA.med da semana"));
    raiz.appendChild(vazio("Nenhum episódio com áudio agora", "Tente de novo em alguns minutos."));
    return;
  }
  var ep = d.episodios[escolhido || 0], pl = player(ep);
  raiz.appendChild(pl.no);
  if (ep.capitulos.length) {
    raiz.appendChild(el("h2", "faixa-titulo", "Neste episódio"));
    var caps = el("section"), linhas = []; raiz.appendChild(caps);
    var marcar = function (atual) {
      linhas.forEach(function (b, i) { if (i === atual) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); });
    };
    emPartes(caps, ep.capitulos, function (cap) {
      var t = el("span", "tempo", relogio(cap.inicio)), eq = el("span", "eq"); eq.setAttribute("aria-hidden", "true");
      for (var k = 0; k < 3; k++) eq.appendChild(el("i"));
      t.appendChild(eq);
      var b = linhaDeToque(t, cap.titulo, "capitulo");
      b.addEventListener("click", function () { pl.tocarEm(cap.inicio); });
      linhas.push(b);
      return b;
    });
    caps.addEventListener("click", function () { pl.aoMudar(marcar); });
    pl.aoMudar(marcar);
  } else pl.pintar();
  if (d.episodios.length > 1) {
    raiz.appendChild(el("h2", "faixa-titulo", "Outros episódios"));
    var outros = el("section"); raiz.appendChild(outros);
    emPartes(outros, d.episodios.filter(function (o) { return o !== ep; }), function (o) {
      var t = el("span", "tempo bola"); t.appendChild(icone("tocar"));
      var b = linhaDeToque(t, o.titulo.replace(/^IA\.med da semana · /, "") + (o.duracao ? " · " + Math.round(o.duracao / 60) + " min" : ""), "outro-episodio");
      b.addEventListener("click", function () { pl.audio.pause(); desenhar(estado, d.episodios.indexOf(o), true); });
      return b;
    });
  }
  var pe = el("div", "item pe"), a = acoes({ link_app: ep.link_app, fonte: null }), spotify = Ponte.urlSegura(ep.spotify);
  if (spotify) a.appendChild(botao("btn", spotify, "Ouvir no Spotify"));
  pe.appendChild(a); raiz.appendChild(pe);
  raiz.appendChild(rodapeAviso("", ["Narração gerada por inteligência artificial."]));
  if (jaToca) pl.tocarEm(0);
}
desenhar({});
Ponte.conectar("iamed-podcast", function (r) { desenhar(Ponte.dadosDoResultado(r)); });
