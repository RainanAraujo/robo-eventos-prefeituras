"""Gera docs/index.html: página pública com os eventos encontrados (publicada pelo GitHub Pages).

Quem usa a página pode marcar cada post como "é evento" ou "não é". As marcações ficam salvas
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
  header { background:#fff; border-bottom:1px solid var(--linha); padding:20px 16px 14px; position:sticky; top:0; z-index:2; }
  .caixa { max-width:1100px; margin:0 auto; }
  h1 { margin:0 0 4px; font-size:22px; }
  .sub { color:var(--suave); margin:0; font-size:14px; }
  .filtros { display:flex; flex-wrap:wrap; gap:8px; margin-top:14px; }
  .filtros input, .filtros select { font:inherit; padding:8px 10px; border:1px solid var(--linha); border-radius:8px; background:#fff; }
  .filtros input { flex:1 1 240px; }
  #exportar { font:inherit; padding:8px 12px; border:1px solid var(--marca); color:var(--marca); background:#fff; border-radius:8px; cursor:pointer; font-weight:600; }
  #exportar:disabled { opacity:.4; cursor:default; }
  #importar { font:inherit; padding:8px 12px; border:1px solid var(--linha); color:var(--tinta); background:#fff; border-radius:8px; cursor:pointer; }
  .menu { position:relative; }
  .menu summary { list-style:none; font:inherit; padding:8px 12px; border:1px solid var(--marca); background:var(--marca); color:#fff; border-radius:8px; cursor:pointer; font-weight:600; user-select:none; }
  .menu summary::-webkit-details-marker { display:none; }
  .menu .itens { position:absolute; z-index:5; top:calc(100% + 4px); left:0; min-width:240px; background:#fff; border:1px solid var(--linha); border-radius:8px; box-shadow:0 6px 20px rgba(0,0,0,.12); padding:4px; }
  .menu .itens button { display:block; width:100%; text-align:left; font:inherit; padding:8px 10px; border:0; background:none; border-radius:6px; cursor:pointer; }
  .menu .itens button:hover { background:var(--fundo); }
  .menu .itens button:disabled { opacity:.4; cursor:default; }
  #nuvem { font:inherit; padding:8px 12px; border:1px solid var(--linha); background:#fff; border-radius:8px; cursor:pointer; }
  #nuvem.ok { border-color:var(--sim); color:var(--sim); } #nuvem.erro { border-color:var(--nao); color:var(--nao); }
  .painel { background:#fff; border:1px solid var(--linha); border-radius:10px; padding:14px 16px; margin:0 0 12px; font-size:14px; }
  .painel p { color:var(--suave); margin:6px 0 10px; }
  .painel input { width:100%; font:inherit; padding:8px 10px; border:1px solid var(--linha); border-radius:8px; }
  .painel .botoes { display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; }
  .painel button { font:inherit; padding:6px 12px; border:1px solid var(--linha); background:#fff; border-radius:8px; cursor:pointer; }
  .painel #token-salvar { background:var(--marca); color:#fff; border-color:var(--marca); }
  .entrada { position:fixed; inset:0; z-index:20; background:var(--fundo); display:flex; align-items:center; justify-content:center; padding:16px; }
  .entrada[hidden] { display:none; }
  .cartao { background:#fff; border:1px solid var(--linha); border-radius:14px; padding:24px; width:100%; max-width:420px; box-shadow:0 8px 30px rgba(0,0,0,.08); }
  .cartao h2 { margin:0 0 8px; font-size:20px; }
  .cartao p { color:var(--suave); font-size:14px; margin:0 0 14px; }
  .cartao input { width:100%; font:inherit; padding:10px 12px; border:1px solid var(--linha); border-radius:8px; margin-bottom:10px; }
  .cartao #entrada-ok { width:100%; font:inherit; font-weight:600; padding:10px; border:0; border-radius:8px; background:var(--marca); color:#fff; cursor:pointer; }
  .cartao #entrada-ok:disabled { opacity:.6; }
  .cartao .erro { color:var(--nao); margin:10px 0 0; }
  .cartao .sem { display:block; margin:14px auto 0; background:none; border:0; color:var(--suave); font:inherit; font-size:13px; text-decoration:underline; cursor:pointer; }
  .aviso { background:#e3f5e9; color:var(--sim); border-radius:8px; padding:8px 12px; margin:0 0 10px; font-size:14px; }
  .aviso.erro { background:#fde8e6; color:var(--nao); }
  main { padding:16px; }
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
    <button type="button" class="sem" id="entrada-sem">Entrar sem chave (marcações só neste aparelho)</button>
  </form>
</div>
<header><div class="caixa">
  <h1>Eventos anunciados pelas prefeituras do MA e do PI</h1>
  <p class="sub">Posts do Instagram oficial das prefeituras que parecem anunciar eventos. Atualizado em __ATUALIZADO__.</p>
  <div class="filtros">
    <input id="busca" type="search" placeholder="Buscar cidade, evento, atração, palavra…">
    <select id="uf"><option value="">MA e PI</option><option>MA</option><option>PI</option></select>
    <select id="dias"><option value="7">Postados nos últimos 7 dias</option><option value="15">Últimos 15 dias</option><option value="30" selected>Últimos 30 dias</option></select>
    <select id="nivel"><option value="prov">Só prováveis eventos</option><option value="todos">Prováveis + duvidosos</option><option value="duv">Só duvidosos</option></select>
    <details class="menu" id="menu-relatorio">
      <summary>📄 Relatório ▾</summary>
      <div class="itens">
        <button id="rel-eventos" type="button">Marcados como evento (.csv)</button>
      </div>
    </details>
    <button id="nuvem" type="button">☁ Sincronizar</button>
    <button id="exportar" type="button">⬇ Exportar marcações</button>
    <button id="importar" type="button">⬆ Importar marcações</button>
    <input id="arquivo" type="file" accept=".json,application/json,.csv,text/csv" hidden>
    <select id="rev"><option value="padrao">Esconder os marcados "não é"</option><option value="pendentes">Só os não revisados</option><option value="sim">Só os marcados "é evento"</option><option value="nao">Só os marcados "não é"</option><option value="tudo">Mostrar tudo</option></select>
  </div>
</div></header>
<main class="caixa">
  <div class="painel" id="painel" hidden>
    <strong>Sincronizar marcações entre aparelhos</strong>
    <p>Cole a chave de acesso do GitHub (fine-grained token deste repositório). Ela fica guardada só neste navegador,
       e as marcações passam a ser salvas no repositório, em <code>marcacoes.json</code> (ramo <code>marcacoes</code>).</p>
    <input id="token" type="password" placeholder="github_pat_..." autocomplete="off">
    <div class="botoes"><button id="token-salvar" type="button">Salvar chave</button>
      <button id="token-remover" type="button">Remover chave</button>
      <button id="painel-fechar" type="button">Fechar</button></div>
  </div>
  <p class="aviso" id="aviso" hidden></p>
  <p class="contagem" id="contagem"></p>
  <div id="lista"></div>
</main>
<footer>Lista gerada automaticamente a partir das legendas dos posts. Confirme datas e detalhes no post original.<br>
Sem a sincronização (☁), as marcações ficam salvas só neste navegador; "Exportar" e "Importar" levam a outro aparelho.</footer>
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
  b.textContent = "☁ " + txt; b.className = classe || "";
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
function lerCSV(texto) {
  // CSV separado por ";" ou ",", com campos entre aspas ("" dentro = aspas)
  texto = texto.replace(/^\ufeff/, "");
  const sep = (texto.split("\n")[0].match(/;/g) || []).length >= (texto.split("\n")[0].match(/,/g) || []).length ? ";" : ",";
  const linhas = []; let campo = "", linha = [], aspas = false;
  for (let i = 0; i < texto.length; i++) {
    const c = texto[i];
    if (aspas) {
      if (c === '"' && texto[i + 1] === '"') { campo += '"'; i++; }
      else if (c === '"') aspas = false;
      else campo += c;
    } else if (c === '"') aspas = true;
    else if (c === sep) { linha.push(campo); campo = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && texto[i + 1] === "\n") i++;
      linha.push(campo); campo = "";
      if (linha.some(x => x !== "")) linhas.push(linha);
      linha = [];
    } else campo += c;
  }
  linha.push(campo);
  if (linha.some(x => x !== "")) linhas.push(linha);
  return linhas;
}
function avisar(msg, erro) {
  const el = document.getElementById("aviso");
  el.textContent = msg; el.className = "aviso" + (erro ? " erro" : ""); el.hidden = false;
  clearTimeout(avisar.t); avisar.t = setTimeout(() => { el.hidden = true; }, 8000);
}
function importar(texto) {
  let json = null;
  try { json = JSON.parse(texto.replace(/^\ufeff/, "")); } catch (e) {}
  if (json) {
    const lista = Array.isArray(json) ? json : json.marcacoes;
    if (!Array.isArray(lista)) return avisar('Este arquivo não parece ter vindo do botão "Exportar marcações".', true);
    const cab = ["marcacao", "marcado_em", "uf", "municipio", "instagram", "postado_em", "nota", "classificacao_robo",
                 "palavras_chave", "datas_citadas", "link", "legenda"];
    return aplicarLinhas(cab, lista.map(r => cab.map(c => c === "marcacao"
      ? (r.marcacao === "sim" ? "é evento" : r.marcacao === "nao" ? "não é" : String(r.marcacao || ""))
      : String(r[c] ?? ""))));
  }
  const linhas = lerCSV(texto);
  if (linhas.length < 2) return avisar("Arquivo vazio ou em formato desconhecido.", true);
  return aplicarLinhas(linhas[0], linhas.slice(1));
}
function aplicarLinhas(cabecalho, corpo) {
  const cab = cabecalho.map(c => semAcento(c.trim()));
  const col = nome => cab.indexOf(nome);
  const iM = col("marcacao"), iL = col("link");
  if (iM < 0 || iL < 0) return avisar('Este arquivo não parece ter vindo do botão "Exportar marcações" (faltam as colunas marcacao e link).', true);
  const pega = (l, nome) => { const i = col(nome); return i >= 0 ? (l[i] || "").trim() : ""; };
  let novas = 0, trocadas = 0, ignoradas = 0;
  for (const l of corpo) {
    const link = (l[iL] || "").trim();
    const m = semAcento(l[iM] || "");
    const v = m.startsWith("e evento") || m === "sim" ? "sim" : (m.startsWith("nao") ? "nao" : "");
    if (!link || !v) { ignoradas++; continue; }
    const antes = marcaDe(link);
    if (antes === v) continue;
    if (antes) trocadas++; else novas++;
    const e = EVENTOS.find(x => x.link === link) || {};
    marcas[link] = { v, ts: Date.now(), quando: pega(l, "marcado_em") || new Date().toLocaleString("pt-BR"),
      uf: e.uf || pega(l, "uf"), municipio: e.municipio || pega(l, "municipio"), instagram: e.instagram || pega(l, "instagram"),
      data: e.data || pega(l, "postado_em"), nota: e.nota ?? pega(l, "nota"), termos: e.termos ?? pega(l, "palavras_chave"),
      datas: e.datas ?? pega(l, "datas_citadas"), provavel: e.provavel ?? pega(l, "classificacao_robo") === "provável",
      legenda: (e.legenda || pega(l, "legenda")).slice(0, 1500) };
  }
  guardar();
  desenhar();
  agendarSync();
  avisar(`Importado: ${novas} marcações novas` + (trocadas ? `, ${trocadas} alteradas` : "") +
         (ignoradas ? `, ${ignoradas} linhas ignoradas` : "") + ".");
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
  const e = typeof m === "string" ? (EVENTOS.find(x => x.link === link) || {}) : m;
  return { link, marcacao: (typeof m === "string" ? m : m.v), marcado_em: m.quando || "", uf: e.uf || "",
    municipio: e.municipio || "", instagram: e.instagram || "", postado_em: e.data || "", nota: e.nota ?? "",
    classificacao_robo: e.provavel ? "provável" : "duvidoso", palavras_chave: e.termos || "", datas_citadas: e.datas || "",
    legenda: e.legenda || "" };
}
function exportar() {
  const dados = { formato: "marcacoes-eventos-prefeituras", versao: 1, exportado_em: new Date().toISOString(),
    marcacoes: ativas().map(([link, m]) => registro(link, m)) };
  entregar("marcacoes-eventos-" + hoje() + ".json", JSON.stringify(dados, null, 1), "application/json",
           "Marcações de eventos");
}
function relatorioEventos() {
  const csv = v => '"' + String(v ?? "").replace(/"/g, '""').replace(/\r?\n/g, " ") + '"';
  const regs = ativas().map(([link, m]) => registro(link, m)).filter(r => r.marcacao === "sim");
  regs.sort((a, b) => (a.uf + a.municipio).localeCompare(b.uf + b.municipio, "pt-BR") || b.postado_em.localeCompare(a.postado_em));
  const col = ["UF", "Município", "Instagram", "Postado em", "Datas citadas", "Link do post", "Legenda", "Marcado em"];
  const linhas = regs.map(r => [r.uf, r.municipio, "@" + r.instagram, r.postado_em.split("-").reverse().join("/"),
    r.datas_citadas, r.link, r.legenda, r.marcado_em].map(csv).join(";"));
  entregar("eventos-confirmados-" + hoje() + ".csv", "\ufeff" + [col.join(";"), ...linhas].join("\n"),
           "text/csv;charset=utf-8", "Eventos confirmados");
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
  const bt = document.getElementById("exportar");
  bt.disabled = revisados === 0;
  bt.textContent = "⬇ Exportar marcações (" + revisados + ")";
  const nSim = ativas().filter(([, m]) => m.v === "sim").length;
  const rel = document.getElementById("rel-eventos");
  rel.disabled = nSim === 0;
  rel.textContent = "Marcados como evento (.csv) — " + nSim;
  document.getElementById("contagem").textContent =
    itens.length + (itens.length === 1 ? " post" : " posts") + " · " + revisados + " revisados no total";
  document.getElementById("lista").innerHTML = itens.length ? itens.map(([e, i, m]) => `
    <article class="card ${m || ""}">
      <div class="topo"><span class="uf ${esc(e.uf)}">${esc(e.uf)}</span><span class="cidade">${esc(e.municipio)}</span>
        ${m === "sim" ? '<span class="selo sim">é evento</span>' : m === "nao" ? '<span class="selo nao">não é evento</span>' : (!e.provavel ? '<span class="selo duv">duvidoso</span>' : "")}
        <span class="quando">postado em ${fmt(e.data)} · @${esc(e.instagram)}</span></div>
      ${e.evento ? `<div class="evento">${esc(e.evento)}</div>` : ""}
      ${e.datas ? `<span class="datas">${esc(e.datas)}</span>` : ""}
      ${e.local ? `<div>📍 ${esc(e.local)}</div>` : ""}
      ${e.atracoes ? `<div>🎤 ${esc(e.atracoes)}</div>` : ""}
      ${e.termos ? `<div class="tags">${e.termos.split(", ").map(t => `<span class="tag">${esc(t)}</span>`).join("")}</div>` : ""}
      <div class="legenda">${esc(e.legenda)}</div>
      <div class="acoes">
        <button class="link" onclick="this.closest('.card').querySelector('.legenda').classList.toggle('aberta')">ver legenda inteira</button>
        <a class="link" href="${esc(e.link)}" target="_blank" rel="noopener">abrir no Instagram ↗</a>
        <span class="marcar">
          <button class="bsim ${m === "sim" ? "on" : ""}" onclick="marcar(${i}, 'sim')">✓ É evento</button>
          <button class="bnao ${m === "nao" ? "on" : ""}" onclick="marcar(${i}, 'nao')">✕ Não é</button>
        </span>
      </div>
    </article>`).join("") : '<p class="vazio">Nenhum post com esses filtros.</p>';
}
["busca", "uf", "dias", "nivel", "rev"].forEach(id => document.getElementById(id).addEventListener("input", desenhar));
document.getElementById("exportar").addEventListener("click", exportar);
document.getElementById("rel-eventos").addEventListener("click", relatorioEventos);
const painel = document.getElementById("painel");
document.getElementById("nuvem").addEventListener("click", () => {
  painel.hidden = !painel.hidden;
  document.getElementById("token").value = token ? "••••••••••••" : "";
});
document.getElementById("painel-fechar").addEventListener("click", () => { painel.hidden = true; });
document.getElementById("token-remover").addEventListener("click", () => {
  token = ""; try { localStorage.removeItem(CHAVE_TOKEN); } catch (e) {}
  estadoNuvem("Sincronizar"); painel.hidden = true; avisar("Chave removida deste navegador.");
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
document.getElementById("token-salvar").addEventListener("click", async () => {
  const t = document.getElementById("token").value.trim();
  if (!t || t.startsWith("•")) return avisar("Cole a chave no campo.", true);
  if (await usarChave(t)) { painel.hidden = true; avisar("Sincronização ligada. As marcações agora são salvas no repositório."); }
  else avisar(MSG_CHAVE_RUIM, true);
});
// tela de entrada: aparece quando o aparelho ainda não tem chave
const entrada = document.getElementById("entrada");
let semChave = false;
try { semChave = sessionStorage.getItem("eventos-sem-chave") === "1"; } catch (e) {}
if (!token && !semChave) entrada.hidden = false;
document.getElementById("entrada-form").addEventListener("submit", async ev => {
  ev.preventDefault();
  const t = document.getElementById("entrada-chave").value.trim();
  const bt = document.getElementById("entrada-ok"), erro = document.getElementById("entrada-erro");
  bt.disabled = true; bt.textContent = "Verificando…"; erro.hidden = true;
  if (await usarChave(t)) { entrada.hidden = true; avisar("Pronto! Suas marcações agora são compartilhadas com a equipe."); }
  else { erro.textContent = MSG_CHAVE_RUIM; erro.hidden = false; }
  bt.disabled = false; bt.textContent = "Entrar";
});
document.getElementById("entrada-sem").addEventListener("click", () => {
  try { sessionStorage.setItem("eventos-sem-chave", "1"); } catch (e) {}
  entrada.hidden = true;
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
document.getElementById("importar").addEventListener("click", () => document.getElementById("arquivo").click());
document.getElementById("arquivo").addEventListener("change", ev => {
  const f = ev.target.files[0];
  if (!f) return;
  const leitor = new FileReader();
  leitor.onload = () => { importar(String(leitor.result)); ev.target.value = ""; };
  leitor.readAsText(f, "utf-8");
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
