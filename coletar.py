"""Coleta diária: lê as legendas dos últimos posts de cada prefeitura e separa as que anunciam evento.

Entrada:  perfis.csv (gerado por descobrir_perfis.py)
Saída:    eventos.xlsx e eventos.csv (posts com cara de evento, mais recentes primeiro)
          dados.db (histórico de todos os posts lidos, para não reprocessar)
"""
import csv
import json
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone

import requests

from comum import ErroAPI, TokenInvalido, checar_credenciais, perfil

PERFIS = "perfis.csv"
EXTRAS = "perfis_extras.csv"
BANCO = "dados.db"
POSTS_POR_PERFIL = int(os.getenv("POSTS_POR_PERFIL", "12"))
DIAS_JANELA = int(os.getenv("DIAS_JANELA", "30"))      # posts publicados há até X dias entram na planilha
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
MODELO_IA = os.getenv("MODELO_IA", "claude-haiku-5-5")

# ---------------------------------------------------------------- filtro por palavras
# peso 3: quase sempre é evento; peso 2: forte indício; peso 1: ajuda a confirmar
TERMOS = {
    3: [r"r[ée]veillon", r"carnaval", r"micareta", r"vaquejada", r"cavalgada", r"festejos?",
        r"anivers[áa]rio da cidade", r"anivers[áa]rio de \d+ anos", r"\d+ anos de emancipa",
        r"festival", r"shows?\b", r"atra[çc][õo]es", r"arrai[áa]l", r"s[ãa]o jo[ãa]o", r"festa junina",
        r"natal (de luz|iluminado|encantado|m[áa]gico)", r"vesperata", r"exposi[çc][ãa]o agropecu", r"expo\w+"],
    2: [r"programa[çc][ãa]o", r"\bfesta\b", r"palco", r"ao vivo", r"banda", r"cantor(a)?", r"forr[óo]",
        r"apresenta[çc][õo]es", r"open\s?air", r"feira", r"corrida", r"campeonato", r"torneio",
        r"encontro de", r"semana (da|do|de)", r"jogos (escolares|municipais)", r"gincana", r"desfile",
        r"prociss[ãa]o", r"novena", r"padroeir[oa]", r"concurso de", r"rainha", r"\bmiss\b"],
    1: [r"evento", r"venha", r"participe", r"prestigie", r"convida", r"n[ãa]o perca", r"pra[çc]a",
        r"gratuit[oa]", r"a partir das", r"\b\d{1,2}h\b", r"\b\d{1,2}:\d{2}\b", r"local:", r"data:"],
}
TERMOS_RX = [(peso, re.compile(t, re.I)) for peso, lista in TERMOS.items() for t in lista]
NOTA_MINIMA = int(os.getenv("NOTA_MINIMA", "4"))       # daqui pra cima: "provável evento"
NOTA_DUVIDOSA = int(os.getenv("NOTA_DUVIDOSA", "2"))   # entre esta e a mínima: "duvidoso" (só no site, para revisar)

MESES = "janeiro|fevereiro|mar[çc]o|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
DATAS_RX = [
    re.compile(rf"\bdias?\s+\d{{1,2}}(?:\s*(?:,|e|a|ao|-|/)\s*\d{{1,2}})*\s+de\s+(?:{MESES})", re.I),
    re.compile(rf"\b\d{{1,2}}\s+de\s+(?:{MESES})(?:\s+de\s+\d{{4}})?", re.I),
    re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b"),
    re.compile(r"\b\d{1,2}\s+(?:a|e)\s+\d{1,2}/\d{1,2}\b"),
]


def avaliar(legenda: str):
    nota, achados = 0, []
    for peso, rx in TERMOS_RX:
        m = rx.search(legenda)
        if m:
            nota += peso
            if peso >= 2:
                achados.append(m.group(0).lower())
    datas = []
    for rx in DATAS_RX:
        for m in rx.finditer(legenda):
            d = m.group(0).strip()
            if d not in datas and not any(d in x for x in datas):
                datas.append(d)
    if datas:
        nota += 1
    return nota, sorted(set(achados)), datas[:5]


# ---------------------------------------------------------------- leitura opcional com IA
PROMPT_IA = """Você recebe a legenda de um post do Instagram de uma prefeitura ({municipio}/{uf}), publicado em {data}.
Responda só com um JSON, sem texto extra, com estas chaves:
"anuncia_evento": true se o post divulga um evento público que ainda vai acontecer (show, festa, festival, aniversário da cidade, réveillon, carnaval, festejo, vaquejada, feira, competição etc.); false se é cobertura de algo que já passou, serviço público, obra, saúde, aviso etc.
"nome": nome do evento ou "" ,
"datas": datas do evento como aparecem (ex.: "13 e 14 de dezembro") ou "",
"local": local ou "",
"tipo": um de ["show/festa", "aniversario da cidade", "reveillon", "carnaval", "religioso", "esportivo", "feira/exposicao", "cultural", "outro"],
"atracoes": artistas ou atrações citadas, ou "".

Legenda:
\"\"\"{legenda}\"\"\""""


def ler_com_ia(post):
    if not ANTHROPIC_API_KEY:
        return None
    try:
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": MODELO_IA, "max_tokens": 400,
                  "messages": [{"role": "user", "content": PROMPT_IA.format(
                      municipio=post["municipio"], uf=post["uf"], data=post["timestamp"][:10],
                      legenda=post["legenda"][:3000])}]},
            timeout=60,
        )
        r.raise_for_status()
        texto = "".join(b.get("text", "") for b in r.json().get("content", []))
        texto = texto[texto.find("{"): texto.rfind("}") + 1]
        return json.loads(texto)
    except Exception as e:  # a IA é opcional: se falhar, segue só com o filtro de palavras
        print(f"   IA falhou ({e})")
        return None


# ---------------------------------------------------------------- banco
def abrir_banco():
    db = sqlite3.connect(BANCO)
    db.execute("""CREATE TABLE IF NOT EXISTS posts (
        link TEXT PRIMARY KEY, uf TEXT, municipio TEXT, instagram TEXT, timestamp TEXT,
        tipo_midia TEXT, legenda TEXT, nota INTEGER, termos TEXT, datas TEXT, ia TEXT,
        coletado_em TEXT)""")
    db.execute("CREATE TABLE IF NOT EXISTS execucoes (inicio TEXT, fim TEXT, perfis INTEGER, novos INTEGER, erros INTEGER)")
    return db


def ler_perfis():
    with open(PERFIS, newline="", encoding="utf-8") as f:
        perfis = [l for l in csv.DictReader(f) if l.get("instagram") and l.get("status") in ("ok", "manual", "parado")]
    # Perfis extras (secretarias de cultura, fundações, festivais...): uma linha por perfil, colunas uf,municipio,instagram.
    # Ficam num arquivo à parte porque a descoberta regrava o perfis.csv com uma linha por município.
    if os.path.exists(EXTRAS):
        with open(EXTRAS, newline="", encoding="utf-8") as f:
            for l in csv.DictReader(f):
                ig = (l.get("instagram") or "").strip().lstrip("@")
                if ig:
                    perfis.append({"uf": (l.get("uf") or "").strip().upper(), "municipio": (l.get("municipio") or "").strip(),
                                   "instagram": ig, "status": "extra"})
    vistos, unicos = set(), []
    for p in perfis:
        if p["instagram"].lower() not in vistos:
            vistos.add(p["instagram"].lower())
            unicos.append(p)
    return unicos


# ---------------------------------------------------------------- planilha
COLUNAS = ["UF", "Município", "Instagram", "Publicado em", "Evento (IA)", "Datas citadas", "Local (IA)",
           "Tipo (IA)", "Atrações (IA)", "Palavras-chave", "Nota", "Link do post", "Legenda"]


def montar_saida(db):
    desde = (datetime.now(timezone.utc) - timedelta(days=DIAS_JANELA)).isoformat()
    linhas = []
    for (link, uf, mun, ig, ts, leg, nota, termos, datas, ia) in db.execute(
            "SELECT link, uf, municipio, instagram, timestamp, legenda, nota, termos, datas, ia "
            "FROM posts WHERE timestamp >= ? AND nota >= ? ORDER BY timestamp DESC", (desde, NOTA_MINIMA)):
        ia = json.loads(ia) if ia else None
        if ia is not None and ia.get("anuncia_evento") is False:
            continue
        ia = ia or {}
        linhas.append([uf, mun, "@" + ig, ts[:10], ia.get("nome", ""), ia.get("datas") or datas,
                       ia.get("local", ""), ia.get("tipo", ""), ia.get("atracoes", ""), termos, nota,
                       link, (leg or "")[:1500]])

    try:
        import site_publico
        posts_site = []
        for (link, uf, mun, ig, ts, leg, nota, termos, datas, ia) in db.execute(
                "SELECT link, uf, municipio, instagram, timestamp, legenda, nota, termos, datas, ia "
                "FROM posts WHERE timestamp >= ? AND nota >= ? ORDER BY timestamp DESC", (desde, NOTA_DUVIDOSA)):
            ia = json.loads(ia) if ia else {}
            if ia.get("anuncia_evento") is False:
                continue
            posts_site.append({
                "uf": uf, "municipio": mun, "instagram": ig, "data": ts[:10], "evento": ia.get("nome", ""),
                "datas": ia.get("datas") or datas, "local": ia.get("local", ""), "atracoes": ia.get("atracoes", ""),
                "termos": termos, "link": link, "legenda": (leg or "")[:1500],
                "provavel": nota >= NOTA_MINIMA})
        site_publico.gerar(posts_site)
    except Exception as e:  # o site é um extra: se falhar, a planilha sai do mesmo jeito
        print(f"Página pública não foi gerada: {e}")

    with open("eventos.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(COLUNAS)
        w.writerows(linhas)

    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        print("openpyxl não instalado: gerei só o eventos.csv")
        return len(linhas)

    wb = Workbook()
    ws = wb.active
    ws.title = "Eventos"
    ws.append(COLUNAS)
    for l in linhas:
        ws.append(l)
    larguras = [5, 22, 28, 12, 30, 22, 22, 18, 28, 30, 6, 45, 90]
    for i, larg in enumerate(larguras, 1):
        ws.column_dimensions[get_column_letter(i)].width = larg
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
    for linha in ws.iter_rows(min_row=2):
        linha[11].hyperlink = linha[11].value
        linha[11].font = Font(color="0563C1", underline="single")
        linha[12].alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    info = wb.create_sheet("Sobre")
    info.append(["Atualizado em", datetime.now().strftime("%d/%m/%Y %H:%M")])
    info.append(["Janela", f"posts dos últimos {DIAS_JANELA} dias"])
    info.append(["Filtro", f"nota mínima {NOTA_MINIMA}" + (" + leitura por IA" if ANTHROPIC_API_KEY else "")])
    wb.save("eventos.xlsx")
    return len(linhas)


# ---------------------------------------------------------------- principal
def main():
    checar_credenciais()
    db = abrir_banco()
    perfis = ler_perfis()
    inicio = datetime.now().isoformat(timespec="seconds")
    print(f"{len(perfis)} perfis para ler")
    novos = erros = 0

    for i, p in enumerate(perfis, 1):
        try:
            dados = perfil(p["instagram"], n_posts=POSTS_POR_PERFIL)
        except TokenInvalido as e:
            print(e, "\nGere um token novo (README.md). Salvando o que já foi coletado.")
            break
        except ErroAPI as e:
            print(f"[{i}/{len(perfis)}] erro: {e}")
            erros += 1
            continue
        if not dados:
            print(f"[{i}/{len(perfis)}] @{p['instagram']} não respondeu (mudou de @ ou virou conta pessoal?)")
            erros += 1
            continue

        n_novos = 0
        for m in dados["media"]:
            link = m.get("permalink")
            if not link or db.execute("SELECT 1 FROM posts WHERE link = ?", (link,)).fetchone():
                continue
            legenda = m.get("caption") or ""
            nota, termos, datas = avaliar(legenda)
            post = {"uf": p["uf"], "municipio": p["municipio"], "timestamp": m.get("timestamp", ""), "legenda": legenda}
            ia = ler_com_ia(post) if nota >= NOTA_MINIMA else None
            db.execute("INSERT INTO posts VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
                link, p["uf"], p["municipio"], p["instagram"], m.get("timestamp", ""), m.get("media_type", ""),
                legenda, nota, ", ".join(termos), " | ".join(datas), json.dumps(ia, ensure_ascii=False) if ia else None,
                datetime.now().isoformat(timespec="seconds")))
            n_novos += 1
        db.commit()
        novos += n_novos
        print(f"[{i}/{len(perfis)}] {p['municipio']}/{p['uf']}: {n_novos} posts novos")

    db.execute("INSERT INTO execucoes VALUES (?,?,?,?,?)",
               (inicio, datetime.now().isoformat(timespec="seconds"), len(perfis), novos, erros))
    db.commit()
    total = montar_saida(db)
    print(f"Fim: {novos} posts novos, {erros} perfis com problema, {total} possíveis eventos na planilha.")


if __name__ == "__main__":
    main()
