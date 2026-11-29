"""Gera docs/index.html: página pública com os eventos encontrados (publicada pelo GitHub Pages).

Quem usa a página pode marcar cada post como "relevante" ou "irrelevante". As marcações ficam salvas
só no navegador da pessoa (localStorage); nada é enviado para lugar nenhum.
"""
import html
import json
import os
from datetime import datetime, timedelta, timezone

PASTA = "docs"
FUSO = timezone(timedelta(hours=-3))  # horário de Fortaleza/Teresina/São Luís

PAGINA = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Eventos anunciados pelas prefeituras do MA e do PI</title>
<style>
  :root { --tinta:#1c2430; --suave:#5b6675; --linha:#e3e6ea; --fundo:#f6f7f9; --marca:#0b5cab;
          --ma:#b4541a; --pi:#0d7a5f; --sim:#17803d; --nao:#b42318; --duv:#8a6d00; }
  * { box-sizing: border-box; }
  body { margin:0; font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; color:var(--tinta); background:var(--fundo); }
  header { background:#fff; border-bottom:1px solid var(--linha); padding:12px 16px 10px; position:relative; z-index:2; }
  header.flutuante { position:fixed; top:0; left:0; right:0; z-index:10; box-shadow:0 8px 24px rgba(0,0,0,.15);
                     max-height:85vh; overflow:auto; padding-right:62px; }
  .abrir-menu { position:fixed; top:10px; right:10px; z-index:11; width:44px; height:44px; border-radius:50%; border:0;
                background:var(--marca); color:#fff; font-size:20px; line-height:1; cursor:pointer;
                box-shadow:0 4px 14px rgba(0,0,0,.25); display:none; }
  .abrir-menu.mostrar { display:block; }
  .caixa { max-width:1100px; margin:0 auto; }
  h1 { margin:0; font-size:19px; line-height:1.25; }
  .sub { color:var(--suave); margin:2px 0 8px; font-size:12.5px; }
  .filtros { display:flex; flex-wrap:wrap; gap:6px; margin-top:6px; }
  #busca, .filtros select { font:inherit; font-size:14px; padding:7px 9px; border:1px solid var(--linha); border-radius:8px; background:#fff; }
  #busca { width:100%; }
  .menu { position:relative; }
  .menu summary { list-style:none; font:inherit; font-size:14px; padding:7px 11px; border:1px solid var(--marca); background:var(--marca); color:#fff; border-radius:8px; cursor:pointer; font-weight:600; user-select:none; }
  .menu summary::-webkit-details-marker { display:none; }
  .menu .itens { position:absolute; z-index:5; top:calc(100% + 4px); left:0; min-width:240px; max-width:calc(100vw - 16px); background:#fff; border:1px solid var(--linha); border-radius:8px; box-shadow:0 6px 20px rgba(0,0,0,.12); padding:4px; }
  .menu .itens button { display:block; width:100%; text-align:left; font:inherit; padding:8px 10px; border:0; background:none; border-radius:6px; cursor:pointer; }
  .menu .itens button:hover { background:var(--fundo); }
  .menu .itens button:disabled { opacity:.4; cursor:default; }
  .linha1 { display:flex; align-items:center; gap:10px; }
  .linha1 .menu { margin-left:auto; flex:none; }
  .nuvem { flex:none; width:34px; height:34px; border-radius:50%; border:1px solid var(--linha); background:#fff;
           font-size:17px; line-height:1; color:var(--suave); cursor:pointer; position:relative; }
  .nuvem::after { content:""; position:absolute; right:3px; bottom:4px; width:9px; height:9px; border-radius:50%; background:#c4c9d0; border:2px solid #fff; }
  .nuvem.ok::after { background:var(--sim); } .nuvem.erro::after { background:var(--nao); }
  .nuvem.salvando::after { background:#e0a100; animation:pisca 1s infinite; }
  @keyframes pisca { 50% { opacity:.3; } }
  .entrada { position:fixed; inset:0; z-index:20; background:var(--fundo); display:flex; align-items:center; justify-content:center; padding:16px; }
  .entrada[hidden] { display:none; }
  .cartao { background:#fff; border:1px solid var(--linha); border-radius:14px; padding:24px; width:100%; max-width:420px; box-shadow:0 8px 30px rgba(0,0,0,.08); }
  .cartao h2 { margin:0 0 8px; font-size:20px; }
  .cartao p { color:var(--suave); font-size:14px; margin:0 0 14px; }
  .cartao input { width:100%; font:inherit; padding:10px 12px; border:1px solid var(--linha); border-radius:8px; margin-bottom:10px; }
  .cartao #entrada-ok { width:100%; font:inherit; font-weight:600; padding:10px; border:0; border-radius:8px; background:var(--marca); color:#fff; cursor:pointer; }
  .cartao #entrada-ok:disabled { opacity:.6; }
  .cartao .erro { color:var(--nao); margin:10px 0 0; }
  .aviso { background:#e3f5e9; color:var(--sim); border-radius:8px; padding:8px 12px; margin:0 0 10px; font-size:14px; }
  .aviso.erro { background:#fde8e6; color:var(--nao); }
  main { padding:12px 16px 16px; }
  @media (max-width: 600px) {
    header { padding:10px 12px 8px; }
    h1 { font-size:16.5px; }
    .sub { font-size:12px; }
    .filtros select { flex:1 1 calc(50% - 6px); min-width:0; }
    .sub .desc { display:none; }
    .menu summary { padding:6px 9px; }
    main { padding:10px 12px 16px; }
    .card { padding:12px; }
  }
  .contagem { color:var(--suave); font-size:14px; margin:0 0 10px; }
  .card { background:#fff; border:1px solid var(--linha); border-left:4px solid var(--linha); border-radius:10px; padding:14px 16px; margin-bottom:10px; }
  .card.sim { border-left-color:var(--sim); } .card.nao { border-left-color:var(--nao); opacity:.6; }
  .topo { display:flex; flex-wrap:wrap; align-items:baseline; gap:6px 10px; }
  .uf { font-size:12px; font-weight:700; color:#fff; border-radius:4px; padding:1px 6px; }
  .uf.MA { background:var(--ma); } .uf.PI { background:var(--pi); }
  .cidade { font-weight:650; font-size:16px; }
  .selo { font-size:12px; font-weight:600; border-radius:999px; padding:0 8px; }
  .selo.duv { color:var(--duv); background:#fff6d6; } .selo.sim { color:var(--sim); background:#e3f5e9; } .selo.nao { color:var(--nao); background:#fde8e6; }
  .quando { color:var(--suave); font-size:13px; margin-left:auto; }
  .evento { margin:6px 0 2px; font-weight:600; }
  .datas.sem { background:#f1f2f4; color:var(--suave); font-weight:500; }
  .datas { display:inline-block; background:#eef4fb; color:var(--marca); border-radius:6px; padding:1px 8px; font-size:13px; font-weight:600; margin:4px 0; }
  .tags { margin:4px 0; } .tag { display:inline-block; font-size:12px; color:var(--suave); border:1px solid var(--linha); border-radius:999px; padding:0 8px; margin:2px 4px 0 0; }
  .legenda { color:#333; white-space:pre-line; margin:8px 0 6px; font-size:14px; max-height:7.5em; overflow:hidden; }
  .legenda.aberta { max-height:none; }
  .acoes { display:flex; flex-wrap:wrap; align-items:center; gap:8px 14px; font-size:14px; }
  .link { color:var(--marca); background:none; border:0; padding:0; font:inherit; cursor:pointer; text-decoration:none; }
  .marcar { margin-left:auto; display:flex; gap:6px; }
  .marcar button { font:inherit; font-size:13px; font-weight:600; border-radius:8px; padding:5px 10px; cursor:pointer; background:#fff; }
  .bsim { color:var(--sim); border:1px solid var(--sim); } .bsim.on { background:var(--sim); color:#fff; }
  .bnao { color:var(--nao); border:1px solid var(--nao); } .bnao.on { background:var(--nao); color:#fff; }
  .vazio { text-align:center; color:var(--suave); padding:40px 0; }
  footer { color:var(--suave); font-size:12px; text-align:center; padding:20px 16px 30px; }
</style>
</head>
<body>
<div class="entrada" id="entrada" hidden>
  <form class="cartao" id="entrada-form">
    <h2>Eventos das prefeituras · MA e PI</h2>
    <p>Para entrar, cole a chave de acesso. Ela fica guardada neste aparelho e as suas marcações passam a ser
       compartilhadas com a equipe.</p>
    <input id="entrada-chave" type="password" placeholder="github_pat_..." autocomplete="off" required>
    <button type="submit" id="entrada-ok">Entrar</button>
    <p class="erro" id="entrada-erro" hidden></p>
  </form>
</div>
<header><div class="caixa">
  <div class="linha1">
    <h1>Eventos das prefeituras · MA e PI</h1>
    <details class="menu" id="menu-relatorio">
      <summary>📄 Relatório ▾</summary>
      <div class="itens">
        <button id="rel-eventos" type="button">Marcados como relevantes (.csv)</button>
      </div>
    </details>
    <button id="nuvem" class="nuvem" type="button" title="Sincronização: toque para sincronizar agora" aria-label="Sincronizar">☁</button>
  </div>
  <p class="sub"><span class="desc">Eventos anunciados no Instagram das prefeituras que ainda vão acontecer · </span>atualizado em __ATUALIZADO__</p>
  <input id="busca" type="search" placeholder="Buscar cidade, evento, atração…">
  <div class="filtros">
    <select id="uf" aria-label="Estado"><option value="">MA e PI</option><option>MA</option><option>PI</option></select>
    <select id="dias" aria-label="Período do post"><option value="7">7 dias</option><option value="15">15 dias</option><option value="30" selected>30 dias</option></select>
    <select id="nivel" aria-label="Classificação"><option value="prov">Prováveis</option><option value="todos">Prováveis + duvidosos</option><option value="duv">Só duvidosos</option></select>
    <select id="rev" aria-label="Revisão"><option value="padrao">Ocultar irrelevantes</option><option value="pendentes">Não revisados</option><option value="sim">Só relevantes</option><option value="nao">Só irrelevantes</option><option value="tudo">Todos</option></select>
  </div>
</div></header>
<div id="espaco-cabecalho"></div>
<button id="abrir-menu" class="abrir-menu" type="button" aria-label="Mostrar filtros" title="Mostrar filtros">☰</button>
<main class="caixa">
  <p class="aviso" id="aviso" hidden></p>
  <p class="contagem" id="contagem"></p>
  <div id="lista"></div>
</main>
<footer>Lista gerada automaticamente a partir das legendas dos posts. Confirme datas e detalhes no post original.<br>
As marcações são compartilhadas com toda a equipe.</footer>
<script>
const EVENTOS = __DADOS__;
const CHAVE = "eventos-prefeituras-marcacoes";
let marcas = {};
try { marcas = JSON.parse(localStorage.getItem(CHAVE) || "{}"); } catch (e) { marcas = {}; }
for (const [l, m] of Object.entries(marcas)) if (typeof m === "string") marcas[l] = { v: m, ts: 0 };
const ativas = () => Object.entries(marcas).filter(([, m]) => m && m.v);
function guardar() { try { localStorage.setItem(CHAVE, JSON.stringify(marcas)); } catch (e) {} }
const fmt = d => { const [a,m,dd] = d.split("-"); return dd + "/" + m + "/" + a; };
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const semAcento = s => String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const val = id => document.getElementById(id).value;

const marcaDe = link => { const m = marcas[link]; return (m && m.v) || undefined; };
function marcar(i, valor) {
  const e = EVENTOS[i];
  if (marcaDe(e.link) === valor) marcas[e.link] = { v: "", ts: Date.now() };  // desmarcado (também sincroniza)
  else marcas[e.link] = { v: valor, ts: Date.now(), quando: new Date().toLocaleString("pt-BR"), uf: e.uf,
    municipio: e.municipio, instagram: e.instagram, data: e.data, nota: e.nota, termos: e.termos, datas: e.datas,
    provavel: e.provavel, legenda: (e.legenda || "").slice(0, 1500) };
  guardar();
  desenhar();
  agendarSync();
}

// ---------- sincronização com o repositório (marcacoes.json no ramo "marcacoes")
const REPO = "__REPO__", RAMO = "marcacoes", ARQ = "marcacoes.json", CHAVE_TOKEN = "eventos-prefeituras-token";
let token = "";
try { token = localStorage.getItem(CHAVE_TOKEN) || ""; } catch (e) {}
// link de acesso: .../#chave=XXXX  -> guarda a chave neste navegador e tira ela da barra de endereço
(function () {
  const m = location.hash.match(/(?:^#|&)chave=([^&]+)/);
  if (!m) return;
  token = decodeURIComponent(m[1]).trim();
  try { localStorage.setItem(CHAVE_TOKEN, token); } catch (e) {}
  history.replaceState(null, "", location.pathname + location.search);
  window.__chaveDoLink = true;
})();
const api = (caminho, opc = {}) => fetch("https://api.github.com/repos/" + REPO + caminho, { ...opc, cache: "no-store",
  headers: { Authorization: "Bearer " + token, Accept: "application/vnd.github+json", ...(opc.headers || {}) } });
const b64dec = s => new TextDecoder().decode(Uint8Array.from(atob(s.replace(/\s/g, "")), c => c.charCodeAt(0)));
const b64enc = s => { let bin = ""; new TextEncoder().encode(s).forEach(x => bin += String.fromCharCode(x)); return btoa(bin); };
function estadoNuvem(txt, classe) {
  const b = document.getElementById("nuvem");
  b.className = "nuvem " + (classe || (txt === "salvando…" || txt === "verificando…" ? "salvando" : ""));
  b.title = "Sincronização: " + txt + " (toque para sincronizar agora)";
}
function mesclar(remotas) {
  let mudou = false;
  for (const [l, m] of Object.entries(remotas || {})) {
    const loc = marcas[l];
    if (m && (!loc || (m.ts || 0) > (loc.ts || 0))) { marcas[l] = m; mudou = true; }
  }
  return mudou;
}
async function lerRemoto() {
  const r = await api("/contents/" + ARQ + "?ref=" + RAMO);
  if (r.status === 404) return { sha: null, dados: {} };
  if (!r.ok) throw r.status;
  const j = await r.json();
  return { sha: j.sha, dados: (JSON.parse(b64dec(j.content)) || {}).marcacoes || {} };
}
let sincronizando = false, pendente = false, relogio = null;
function agendarSync() { if (!token) return; clearTimeout(relogio); relogio = setTimeout(sincronizar, 1500); }
async function sincronizar() {
  if (!token) return;
  if (sincronizando) { pendente = true; return; }
  sincronizando = true; estadoNuvem("salvando…");
  try {
    for (let tentativa = 0; tentativa < 4; tentativa++) {
      const { sha, dados } = await lerRemoto();
      if (mesclar(dados)) { guardar(); desenhar(); }
      const falta = Object.entries(marcas).some(([l, m]) => !dados[l] || (m.ts || 0) > (dados[l].ts || 0));
      if (!falta) { estadoNuvem("sincronizado", "ok"); return; }
      const corpo = { message: "Marcações do site", branch: RAMO,
        content: b64enc(JSON.stringify({ atualizado_em: new Date().toISOString(), marcacoes: marcas })) };
      if (sha) corpo.sha = sha;
      const r = await api("/contents/" + ARQ, { method: "PUT", body: JSON.stringify(corpo) });
      if (r.ok) { estadoNuvem("sincronizado", "ok"); return; }
      if (r.status === 401 || r.status === 403) throw "chave";
      if (r.status !== 409 && r.status !== 422) throw r.status;  // 409/422: alguém salvou antes; tenta de novo
    }
    throw "conflito";
  } catch (e) {
    estadoNuvem(e === "chave" || e === 401 || e === 403 ? "chave inválida" : "erro ao salvar", "erro");
  } finally {
    sincronizando = false;
    if (pendente) { pendente = false; agendarSync(); }
  }
}
function avisar(msg, erro) {
  const el = document.getElementById("aviso");
  el.textContent = msg; el.className = "aviso" + (erro ? " erro" : ""); el.hidden = false;
  clearTimeout(avisar.t); avisar.t = setTimeout(() => { el.hidden = true; }, 8000);
}
function entregar(nome, conteudo, tipo, titulo) {
  const arquivo = new File([conteudo], nome, { type: tipo });
  const celular = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
  if (celular && navigator.canShare && navigator.canShare({ files: [arquivo] })) {
    navigator.share({ files: [arquivo], title: titulo }).catch(() => {});
    return;
  }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(arquivo);
  a.download = nome;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
const hoje = () => new Date().toISOString().slice(0, 10);
function registro(link, m) {
  const atual = EVENTOS.find(x => x.link === link) || {};
  const e = typeof m === "string" ? atual
    : { ...atual, ...Object.fromEntries(Object.entries(m).filter(([, v]) => v !== undefined && v !== "")) };
  return { link, marcacao: (typeof m === "string" ? m : m.v), marcado_em: m.quando || "", uf: e.uf || "",
    municipio: e.municipio || "", instagram: e.instagram || "", postado_em: e.data || "", nota: e.nota ?? "",
    classificacao_robo: e.provavel ? "provável" : "duvidoso", palavras_chave: e.termos || "", datas_citadas: e.datas || "",
    legenda: e.legenda || "" };
}
function relatorioEventos() {
  const csv = v => '"' + String(v ?? "").replace(/"/g, '""').replace(/\r?\n/g, " ") + '"';
  const atuais = new Map(EVENTOS.map(e => [e.link, e]));
  const regs = ativas().filter(([link]) => atuais.has(link))  // evento que já passou não entra
    .map(([link, m]) => ({ ...registro(link, m), quando: atuais.get(link).quando || "sem data", ordem: atuais.get(link).ordem || "9999" }))
    .filter(r => r.marcacao === "sim");
  regs.sort((a, b) => a.ordem.localeCompare(b.ordem) || a.municipio.localeCompare(b.municipio, "pt-BR"));
  const col = ["Quando", "UF", "Município", "Instagram", "Postado em", "Datas citadas", "Link do post", "Legenda", "Marcado em"];
  const linhas = regs.map(r => [r.quando, r.uf, r.municipio, "@" + r.instagram, r.postado_em.split("-").reverse().join("/"),
    r.datas_citadas, r.link, r.legenda, r.marcado_em].map(csv).join(";"));
  entregar("eventos-relevantes-" + hoje() + ".csv", "\ufeff" + [col.join(";"), ...linhas].join("\n"),
           "text/csv;charset=utf-8", "Eventos relevantes");
  document.getElementById("menu-relatorio").open = false;
}
function desenhar() {
  const q = semAcento(val("busca").trim()), uf = val("uf"), nivel = val("nivel"), rev = val("rev");
  const limite = new Date(Date.now() - (+val("dias")) * 864e5).toISOString().slice(0, 10);
  const itens = [];
  EVENTOS.forEach((e, i) => {
    const m = marcaDe(e.link);
    if (uf && e.uf !== uf) return;
    if (e.data < limite) return;
    if (nivel === "prov" && !e.provavel && m !== "sim") return;
    if (nivel === "duv" && e.provavel) return;
    if (rev === "padrao" && m === "nao") return;
    if (rev === "pendentes" && m) return;
    if ((rev === "sim" || rev === "nao") && m !== rev) return;
    if (q && !semAcento([e.municipio, e.evento, e.atracoes, e.local, e.termos, e.legenda].join(" ")).includes(q)) return;
    itens.push([e, i, m]);
  });
  const revisados = ativas().length;
  const links = new Set(EVENTOS.map(e => e.link));
  const nSim = ativas().filter(([l, m]) => m.v === "sim" && links.has(l)).length;
  const rel = document.getElementById("rel-eventos");
  rel.disabled = nSim === 0;
  rel.textContent = "Marcados como relevantes (.csv) — " + nSim;
  document.getElementById("contagem").textContent =
    itens.length + (itens.length === 1 ? " post" : " posts") + " · " + revisados + " revisados no total";
  document.getElementById("lista").innerHTML = itens.length ? itens.map(([e, i, m]) => `
    <article class="card ${m || ""}">
      <div class="topo"><span class="uf ${esc(e.uf)}">${esc(e.uf)}</span><span class="cidade">${esc(e.municipio)}</span>
        ${m === "sim" ? '<span class="selo sim">relevante</span>' : m === "nao" ? '<span class="selo nao">irrelevante</span>' : (!e.provavel ? '<span class="selo duv">duvidoso</span>' : "")}
        <span class="quando">postado em ${fmt(e.data)} · @${esc(e.instagram)}</span></div>
      ${e.evento ? `<div class="evento">${esc(e.evento)}</div>` : ""}
      <span class="datas ${e.quando ? "" : "sem"}">📅 ${e.quando ? esc(e.quando) : "sem data"}</span>
      ${e.local ? `<div>📍 ${esc(e.local)}</div>` : ""}
      ${e.atracoes ? `<div>🎤 ${esc(e.atracoes)}</div>` : ""}
      ${e.termos ? `<div class="tags">${e.termos.split(", ").map(t => `<span class="tag">${esc(t)}</span>`).join("")}</div>` : ""}
      <div class="legenda">${esc(e.legenda)}</div>
      <div class="acoes">
        <button class="link" onclick="this.closest('.card').querySelector('.legenda').classList.toggle('aberta')">ver legenda inteira</button>
        <a class="link" href="${esc(e.link)}" target="_blank" rel="noopener">abrir no Instagram ↗</a>
        <span class="marcar">
          <button class="bsim ${m === "sim" ? "on" : ""}" onclick="marcar(${i}, 'sim')">✓ Relevante</button>
          <button class="bnao ${m === "nao" ? "on" : ""}" onclick="marcar(${i}, 'nao')">✕ Irrelevante</button>
        </span>
      </div>
    </article>`).join("") : '<p class="vazio">Nenhum post com esses filtros.</p>';
}
["busca", "uf", "dias", "nivel", "rev"].forEach(id => document.getElementById(id).addEventListener("input", desenhar));
document.getElementById("rel-eventos").addEventListener("click", relatorioEventos);
const menuRel = document.getElementById("menu-relatorio");
menuRel.addEventListener("toggle", () => {
  if (!menuRel.open) return;
  const itens = menuRel.querySelector(".itens"), margem = 8;
  itens.style.left = "0px";
  let r = itens.getBoundingClientRect();
  let desloc = 0;
  const largura = document.documentElement.clientWidth;
  if (r.right > largura - margem) desloc = largura - margem - r.right;  // passou da direita
  if (r.left + desloc < margem) desloc = margem - r.left;                                // passou da esquerda
  itens.style.left = desloc + "px";
});
async function usarChave(t) {
  // devolve true se a chave tem acesso de escrita ao repositório
  token = t; estadoNuvem("verificando…");
  try {
    const r = await api("");
    const j = r.ok ? await r.json() : {};
    if (!r.ok || !(j.permissions && j.permissions.push)) throw 0;
    try { localStorage.setItem(CHAVE_TOKEN, token); } catch (e) {}
    sincronizar(); setInterval(sincronizar, 60000);
    return true;
  } catch (e) {
    token = ""; estadoNuvem("Sincronizar", "erro");
    return false;
  }
}
const MSG_CHAVE_RUIM = "Essa chave não funcionou: ela precisa dar acesso de escrita (Contents: Read and write) a " + REPO + ".";
// cabeçalho: rola com a página; quando some, o botão ☰ mostra/recolhe por cima do conteúdo
const cab = document.querySelector("header"), btMenu = document.getElementById("abrir-menu"),
      espaco = document.getElementById("espaco-cabecalho");
let flutuando = false;
function alturaCab() { return flutuando ? parseFloat(espaco.style.height) || 0 : cab.offsetHeight; }
function flutuar(sim) {
  if (sim === flutuando) return;
  const h = cab.offsetHeight;
  flutuando = sim;
  espaco.style.height = sim ? h + "px" : "0px";  // guarda o lugar para a página não pular
  cab.classList.toggle("flutuante", sim);
  btMenu.textContent = sim ? "✕" : "☰";
  btMenu.setAttribute("aria-label", sim ? "Recolher filtros" : "Mostrar filtros");
  btMenu.title = btMenu.getAttribute("aria-label");
}
function aoRolar() {
  const passou = window.scrollY > alturaCab() - 10;
  btMenu.classList.toggle("mostrar", passou);
  if (!passou) flutuar(false);
}
window.addEventListener("scroll", aoRolar, { passive: true });
btMenu.addEventListener("click", () => flutuar(!flutuando));
// botão ☁: mostra o estado e, ao tocar, sincroniza na hora
document.getElementById("nuvem").addEventListener("click", () => sincronizar());
// tela de entrada: aparece quando o aparelho ainda não tem chave
const entrada = document.getElementById("entrada");
if (!token) entrada.hidden = false;
document.getElementById("entrada-form").addEventListener("submit", async ev => {
  ev.preventDefault();
  const t = document.getElementById("entrada-chave").value.trim();
  const bt = document.getElementById("entrada-ok"), erro = document.getElementById("entrada-erro");
  bt.disabled = true; bt.textContent = "Verificando…"; erro.hidden = true;
  if (await usarChave(t)) { entrada.hidden = true; avisar("Pronto! Suas marcações agora são compartilhadas com a equipe."); }
  else { erro.textContent = MSG_CHAVE_RUIM; erro.hidden = false; }
  bt.disabled = false; bt.textContent = "Entrar";
});

if (token) {
  if (window.__chaveDoLink) avisar("Sincronização ligada neste aparelho. Suas marcações agora são salvas para todos.");
  sincronizar(); setInterval(sincronizar, 60000);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) sincronizar(); });
document.addEventListener("click", ev => {
  const menu = document.getElementById("menu-relatorio");
  if (menu.open && !menu.contains(ev.target)) menu.open = false;
});
desenhar();
</script>
</body>
</html>
"""


def gerar(linhas):
    """linhas: lista de dicts com uf, municipio, instagram, data (AAAA-MM-DD), evento, datas, local,
    atracoes, termos, link, legenda e provavel (True = nota alta; False = duvidoso)."""
    os.makedirs(PASTA, exist_ok=True)
    dados = json.dumps(linhas, ensure_ascii=False).replace("</", "<\\/")
    agora = datetime.now(FUSO).strftime("%d/%m/%Y às %H:%M")
    repo = os.getenv("GITHUB_REPOSITORY", "RainanAraujo/robo-eventos-prefeituras")
    pagina = (PAGINA.replace("__DADOS__", dados).replace("__ATUALIZADO__", html.escape(agora))
              .replace("__REPO__", repo))
    with open(os.path.join(PASTA, "index.html"), "w", encoding="utf-8") as f:
        f.write(pagina)
