var raiz = document.getElementById("raiz");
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
  var p = audio.play();
  if (p && p.catch) p.catch(function (e) { console.warn("[widget] play falhou", e); });
}
function linhaDeToque(tempo, titulo, testid) {
  var b = el("button", "faixa-som"); b.type = "button"; b.setAttribute("data-testid", testid);
  b.appendChild(el("span", "tempo", tempo)); b.appendChild(el("span", "", titulo));
  return b;
}
function desenhar(estado, escolhido, tocar) {
  raiz.replaceChildren();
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
  var ep = d.episodios[escolhido || 0], som = Ponte.urlSegura(ep.audio);
  raiz.appendChild(cabeca("IA.med da semana", dataBr(ep.data)));
  var c = el("section", "item"); c.setAttribute("data-testid", "episodio");
  c.appendChild(el("h3", "nome", ep.titulo));
  if (ep.resumo) c.appendChild(el("p", "resumo", ep.resumo));
  var audio = el("audio", "som"); audio.controls = true; audio.preload = "none";
  audio.setAttribute("aria-label", "Tocar " + ep.titulo);
  if (som) audio.src = som;
  var falha = el("p", "falha-som", "O áudio não tocou aqui. Ouça no app ou no Spotify."); falha.hidden = true;
  falha.setAttribute("role", "status");
  audio.addEventListener("error", function () { falha.hidden = false; });
  c.appendChild(audio); c.appendChild(falha);
  c.appendChild(acoes({ link_app: ep.link_app, fonte: null }));
  var spotify = Ponte.urlSegura(ep.spotify);
  if (spotify) c.querySelector(".acoes").appendChild(botao("btn", spotify, "Ouvir no Spotify"));
  raiz.appendChild(c);
  if (ep.capitulos.length) {
    raiz.appendChild(el("h2", "faixa-titulo", "Neste episódio"));
    var caps = el("section"), linhas = []; raiz.appendChild(caps);
    emPartes(caps, ep.capitulos, function (cap) {
      var b = linhaDeToque(relogio(cap.inicio), cap.titulo, "capitulo");
      b.addEventListener("click", function () { tocarEm(audio, cap.inicio); });
      linhas.push(b);
      return b;
    });
    audio.addEventListener("timeupdate", function () {
      var atual = capituloEm(ep.capitulos, audio.currentTime);
      linhas.forEach(function (b, i) { if (i === atual) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); });
    });
  }
  if (d.episodios.length > 1) {
    raiz.appendChild(el("h2", "faixa-titulo", "Outros episódios"));
    var outros = el("section"); raiz.appendChild(outros);
    emPartes(outros, d.episodios.filter(function (o) { return o !== ep; }), function (o) {
      var b = linhaDeToque("▶", o.titulo, "outro-episodio");
      b.addEventListener("click", function () { audio.pause(); desenhar(estado, d.episodios.indexOf(o), true); });
      return b;
    });
  }
  raiz.appendChild(rodapeAviso("", ["Narração gerada por inteligência artificial."]));
  if (tocar && som) tocarEm(audio, 0);
}
desenhar({});
Ponte.conectar("iamed-podcast", function (r) { desenhar(Ponte.dadosDoResultado(r)); });
