"""Gera docs/index.html: página pública com os eventos encontrados (publicada pelo GitHub Pages)."""
import html
import json
import os
from datetime import datetime, timedelta, timezone

PASTA = "docs"
FUSO = timezone(timedelta(hours=-3))  # horário de Fortaleza/Teresina/São Luís

PAGINA = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Eventos anunciados pelas prefeituras do MA e do PI</title>
<style>
  :root { --tinta:#1c2430; --suave:#5b6675; --linha:#e3e6ea; --fundo:#f6f7f9; --marca:#0b5cab; --ma:#b4541a; --pi:#0d7a5f; }
  * { box-sizing: border-box; }
  body { margin:0; font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; color:var(--tinta); background:var(--fundo); }
  header { background:#fff; border-bottom:1px solid var(--linha); padding:20px 16px 14px; }
  .caixa { max-width:1100px; margin:0 auto; }
  h1 { margin:0 0 4px; font-size:22px; }
  .sub { color:var(--suave); margin:0; font-size:14px; }
  .filtros { display:flex; flex-wrap:wrap; gap:8px; margin-top:14px; }
  .filtros input, .filtros select { font:inherit; padding:8px 10px; border:1px solid var(--linha); border-radius:8px; background:#fff; }
  .filtros input { flex:1 1 260px; }
  main { padding:16px; }
  .contagem { color:var(--suave); font-size:14px; margin:0 0 10px; }
  .card { background:#fff; border:1px solid var(--linha); border-radius:10px; padding:14px 16px; margin-bottom:10px; }
  .topo { display:flex; flex-wrap:wrap; align-items:baseline; gap:6px 10px; }
  .uf { font-size:12px; font-weight:700; color:#fff; border-radius:4px; padding:1px 6px; }
  .uf.MA { background:var(--ma); } .uf.PI { background:var(--pi); }
  .cidade { font-weight:650; font-size:16px; }
  .quando { color:var(--suave); font-size:13px; margin-left:auto; }
  .evento { margin:6px 0 2px; font-weight:600; }
  .datas { display:inline-block; background:#eef4fb; color:var(--marca); border-radius:6px; padding:1px 8px; font-size:13px; font-weight:600; margin:4px 0; }
  .tags { margin:4px 0; } .tag { display:inline-block; font-size:12px; color:var(--suave); border:1px solid var(--linha); border-radius:999px; padding:0 8px; margin:2px 4px 0 0; }
  .legenda { color:#333; white-space:pre-line; margin:8px 0 6px; font-size:14px; max-height:7.5em; overflow:hidden; position:relative; }
  .legenda.aberta { max-height:none; }
  .acoes { display:flex; gap:14px; font-size:14px; }
  .acoes a, .acoes button { color:var(--marca); background:none; border:0; padding:0; font:inherit; cursor:pointer; text-decoration:none; }
  .vazio { text-align:center; color:var(--suave); padding:40px 0; }
  footer { color:var(--suave); font-size:12px; text-align:center; padding:20px 16px 30px; }
</style>
</head>
<body>
<header><div class="caixa">
  <h1>Eventos anunciados pelas prefeituras do MA e do PI</h1>
  <p class="sub">Posts do Instagram oficial das prefeituras que parecem anunciar eventos. Atualizado em __ATUALIZADO__.</p>
  <div class="filtros">
    <input id="busca" type="search" placeholder="Buscar cidade, evento, atração, palavra…">
    <select id="uf"><option value="">MA e PI</option><option>MA</option><option>PI</option></select>
    <select id="dias"><option value="7">Postados nos últimos 7 dias</option><option value="15">Últimos 15 dias</option><option value="30" selected>Últimos 30 dias</option></select>
  </div>
</div></header>
<main class="caixa">
  <p class="contagem" id="contagem"></p>
  <div id="lista"></div>
</main>
<footer>Lista gerada automaticamente a partir das legendas dos posts. Confirme datas e detalhes no post original.</footer>
<script>
const EVENTOS = __DADOS__;
const fmt = d => { const [a,m,dd] = d.split("-"); return dd + "/" + m + "/" + a; };
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;"}[c]));
const semAcento = s => String(s ?? "").normalize("NFD").replace(/[\\u0300-\\u036f]/g, "").toLowerCase();
function desenhar() {
  const q = semAcento(document.getElementById("busca").value.trim());
  const uf = document.getElementById("uf").value;
  const dias = +document.getElementById("dias").value;
  const limite = new Date(Date.now() - dias * 864e5).toISOString().slice(0, 10);
  const itens = EVENTOS.filter(e => (!uf || e.uf === uf) && e.data >= limite &&
    (!q || semAcento([e.municipio, e.evento, e.atracoes, e.local, e.termos, e.legenda].join(" ")).includes(q)));
  document.getElementById("contagem").textContent = itens.length + (itens.length === 1 ? " post encontrado" : " posts encontrados");
  document.getElementById("lista").innerHTML = itens.length ? itens.map(e => `
    <article class="card">
      <div class="topo"><span class="uf ${esc(e.uf)}">${esc(e.uf)}</span><span class="cidade">${esc(e.municipio)}</span>
        <span class="quando">postado em ${fmt(e.data)} · @${esc(e.instagram)}</span></div>
      ${e.evento ? `<div class="evento">${esc(e.evento)}</div>` : ""}
      ${e.datas ? `<span class="datas">${esc(e.datas)}</span>` : ""}
      ${e.local ? `<div>📍 ${esc(e.local)}</div>` : ""}
      ${e.atracoes ? `<div>🎤 ${esc(e.atracoes)}</div>` : ""}
      ${e.termos ? `<div class="tags">${e.termos.split(", ").map(t => `<span class="tag">${esc(t)}</span>`).join("")}</div>` : ""}
      <div class="legenda">${esc(e.legenda)}</div>
      <div class="acoes"><button onclick="this.parentNode.previousElementSibling.classList.toggle('aberta')">ver legenda inteira</button>
        <a href="${esc(e.link)}" target="_blank" rel="noopener">abrir no Instagram ↗</a></div>
    </article>`).join("") : '<p class="vazio">Nenhum post com esses filtros.</p>';
}
["busca", "uf", "dias"].forEach(id => document.getElementById(id).addEventListener("input", desenhar));
desenhar();
</script>
</body>
</html>
"""


def gerar(linhas):
    """linhas: lista de dicts com uf, municipio, instagram, data (AAAA-MM-DD), evento, datas, local,
    atracoes, termos, link, legenda."""
    os.makedirs(PASTA, exist_ok=True)
    dados = json.dumps(linhas, ensure_ascii=False).replace("</", "<\\/")
    agora = datetime.now(FUSO).strftime("%d/%m/%Y às %H:%M")
    pagina = PAGINA.replace("__DADOS__", dados).replace("__ATUALIZADO__", html.escape(agora))
    with open(os.path.join(PASTA, "index.html"), "w", encoding="utf-8") as f:
        f.write(pagina)
