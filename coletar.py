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
PULAR_HORAS = float(os.getenv("PULAR_HORAS", "12"))  # perfil lido há menos de X horas não é lido de novo
DIAS_JANELA = int(os.getenv("DIAS_JANELA", "30"))      # posts publicados há até X dias entram na planilha
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
MODELO_IA = os.getenv("MODELO_IA", "claude-haiku-5-5")

# ---------------------------------------------------------------- filtro por palavras
# peso 3: quase sempre é evento; peso 2: forte indício; peso 1: ajuda a confirmar.
# Pesos negativos: sinais de cobertura de algo que já passou ou de serviço público.
DIAS_SEMANA = "".join(f"(?<!{d}{sep})" for d in ("segunda", "terça", "terca", "quarta", "quinta", "sexta")
                      for sep in ("-", " "))
TERMOS = {
    3: [r"r[ée]veillon", r"carnaval", r"micareta", r"vaquejada", r"cavalgada", r"festejos?\b",
        r"anivers[áa]rio da cidade", r"anivers[áa]rio de \d+ anos", r"\d+ anos de emancipa",
        r"festival", r"\bshows?\b", r"atra[çc][õo]es", r"arrai[áa]l", r"festa junina", r"festejo junino",
        r"festa de s[ãa]o jo[ãa]o", r"natal (de luz|iluminado|encantado|m[áa]gico)", r"vesperata",
        r"exposi[çc][ãa]o agropecu", r"\bexpo[a-z]+"],
    2: [r"\bfesta\b", r"palco", r"ao vivo", r"\bbanda\b", r"\bcantor(a)?\b", r"forr[óo]", r"\bdj\b",
        r"open\s?air", DIAS_SEMANA + r"\bfeira\b(?! (livre|de sa[úu]de|de ci[êe]ncias|interdisciplinar|do conhecimento))",
        r"\bcorrida\b", r"campeonato", r"torneio", r"jogos (escolares|municipais)", r"desfile",
        r"prociss[ãa]o", r"novena", r"padroeir[oa]", r"\brainha\b", r"\bmiss\b", r"\bnatal\b", r"cantata"],
    1: [r"programa[çc][ãa]o", r"apresenta[çc][õo]es", r"evento", r"venha", r"participe", r"prestigie",
        r"n[ãa]o perca", r"pra[çc]a", r"gratuit[oa]", r"a partir das", r"\b\d{1,2}h\b", r"\b\d{1,2}:\d{2}\b",
        r"local:", r"data:", r"vem a[íi]", r"est[áa] chegando", r"prepare-se", r"anota a[íi]"],
    -3: [r"\bcelebrou\b", r"\baconteceu\b", r"\bfoi (lindo|linda|incr[íi]vel|um sucesso|um momento|marcad[oa])",
         r"\bregistros\b", r"confira (os|alguns|as) (registros|fotos|imagens|momentos)", r"\brealizad[oa]s?\b",
         r"\bmarcou\b", r"\bencerr(ou|amos|aram)\b", r"\bfechamos\b", r"\bteve\b", r"\bprestigiaram\b", r"\bagradece\b", r"obrigad[oa] a todos",
         r"\bcelebramos\b", r"\brealizou\b", r"\bontem\b", r"no [úu]ltimo (s[áa]bado|domingo|fim de semana|final de semana|dia)",
         r"tiveram in[íi]cio", r"\bfoi dado\b", r"\bcontou com\b"],
    -2: [r"vacina", r"\bedital\b", r"confer[êe]ncia", r"inscri[çc][õo]es", r"processo seletivo", r"matr[íi]cula",
         r"concurso p[úu]blico", r"novembro azul", r"outubro rosa", r"\bubs\b", r"licita", r"\biptu\b",
         r"transporte (gratuito|escolar)", r"\bobra(s)?\b", r"pavimenta", r"audi[êe]ncia p[úu]blica", r"capacita[çc]",
         r"\bcurso\b"],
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


def avaliar(legenda: str, municipio: str = ""):
    # tira o nome da própria cidade (ex.: "São João dos Patos") para não confundir com as palavras-chave
    texto = re.sub(re.escape(municipio), " ", legenda, flags=re.I) if municipio else legenda
    nota, achados, forte = 0, [], False
    for peso, rx in TERMOS_RX:
        m = rx.search(texto)
        if m:
            nota += peso
            if peso >= 2:
                achados.append(m.group(0).strip(" -").lower())
                forte = True
    datas = []
    for rx in DATAS_RX:
        for m in rx.finditer(legenda):
            d = m.group(0).strip()
            if d not in datas and not any(d in x for x in datas):
                datas.append(d)
    if datas:
        nota += 1
    if not forte:  # sem nenhuma palavra forte, no máximo "duvidoso"
        nota = min(nota, NOTA_MINIMA - 1)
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
    db.execute("CREATE TABLE IF NOT EXISTS lidos (instagram TEXT PRIMARY KEY, lido_em TEXT)")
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
COLUNAS = ["UF", "Município", "Instagram", "Publicado em", "Quando", "Evento (IA)", "Datas citadas", "Local (IA)",
           "Tipo (IA)", "Atrações (IA)", "Palavras-chave", "Nota", "Link do post", "Legenda"]


# ---------------------------------------------------------------- quando o evento acontece
SEM_DATA_DIAS = int(os.getenv("SEM_DATA_DIAS", "7"))  # post sem data nenhuma fica no site por X dias
FUSO_LOCAL = timezone(timedelta(hours=-3))
NUM_MES = {"janeiro": 1, "fevereiro": 2, "marco": 3, "março": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7,
           "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
DIAS_SEM = {"segunda": 0, "terca": 1, "terça": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5, "sábado": 5,
            "domingo": 6}
_SEP = r"\s*(?:,|e|a|à|ao|at[ée]|-|–)\s*"
RX_EXTENSO = re.compile(rf"((?:\d{{1,2}}(?:º|°)?{_SEP})*\d{{1,2}})(?:º|°)?\s+de\s+({MESES})(?:\s+de\s+(\d{{4}}))?", re.I)
RX_FAIXA_BARRA = re.compile(r"(?<![\d/])(\d{1,2})\s*(?:a|à|e|-|–|até)\s*(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", re.I)
RX_BARRA = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?(?![\d/])")
RX_DIA_SOLTO = re.compile(r"\bdias?\s+(\d{1,2})\b(?!\s*(?:de\s|/|º|°|\d))", re.I)
RX_SEMANA = re.compile(r"\b(?:neste|nesta|pr[óo]ximo|pr[óo]xima|este|esta)\s+(segunda|ter[çc]a|quarta|quinta|sexta|s[áa]bado|domingo)", re.I)


def _data(ano, mes, dia, base):
    """Monta a data; sem ano explícito, usa o ano do post (ou o seguinte, se ficaria bem antes do post)."""
    from datetime import date
    try:
        if ano:
            ano = int(ano)
            ano = ano + 2000 if ano < 100 else ano
            return date(ano, mes, dia)
        d = date(base.year, mes, dia)
        if d < base - timedelta(days=60):
            seguinte = date(base.year + 1, mes, dia)
            if (seguinte - base).days <= 183:  # só vira o ano para datas próximas (dez/jan/fev...)
                d = seguinte
        return d
    except ValueError:
        return None


def datas_do_evento(legenda, ts_post):
    """Datas (objetos date) que a legenda cita para o evento, relativas à data do post."""
    from datetime import date
    try:
        base = datetime.fromisoformat(ts_post.replace("+0000", "+00:00")).astimezone(FUSO_LOCAL).date()
    except (ValueError, AttributeError):
        return []
    texto = legenda or ""
    datas = []
    for m in RX_EXTENSO.finditer(texto):
        mes = NUM_MES.get(m.group(2).lower())
        for dia in re.findall(r"\d{1,2}", m.group(1)):
            d = _data(m.group(3), mes, int(dia), base)
            if d: datas.append(d)
    for m in RX_FAIXA_BARRA.finditer(texto):
        for dia in (m.group(1), m.group(2)):
            if 1 <= int(m.group(3)) <= 12:
                d = _data(m.group(4), int(m.group(3)), int(dia), base)
                if d: datas.append(d)
    for m in RX_BARRA.finditer(texto):
        if 1 <= int(m.group(2)) <= 12:
            d = _data(m.group(3), int(m.group(2)), int(m.group(1)), base)
            if d: datas.append(d)
    baixo = texto.lower()
    if not datas:
        for m in RX_DIA_SOLTO.finditer(texto):  # "dia 29" sem mês: este mês, ou o próximo se já passou
            dia = int(m.group(1))
            if 1 <= dia <= 31:
                mes, ano = (base.month, base.year) if dia >= base.day else (base.month % 12 + 1, base.year + (base.month == 12))
                try: datas.append(date(ano, mes, dia))
                except ValueError: pass
        if re.search(r"\bhoje\b|nesta noite|logo mais|logo [àa] noite", baixo): datas.append(base)
        if re.search(r"\bamanh[ãa]\b", baixo): datas.append(base + timedelta(days=1))
        for m in RX_SEMANA.finditer(baixo):
            alvo = DIAS_SEM.get(m.group(1).replace("ç", "c").replace("á", "a"))
            if alvo is not None:
                datas.append(base + timedelta(days=(alvo - base.weekday()) % 7))
    return sorted(set(datas))


def situacao_evento(legenda, ts_post, hoje=None):
    """('futuro'|'passado'|'sem_data', primeira_data, ultima_data)"""
    hoje = hoje or datetime.now(FUSO_LOCAL).date()
    datas = datas_do_evento(legenda, ts_post)
    if not datas:
        try:
            postado = datetime.fromisoformat(ts_post.replace("+0000", "+00:00")).astimezone(FUSO_LOCAL).date()
        except (ValueError, AttributeError):
            return "passado", None, None
        return ("sem_data" if (hoje - postado).days <= SEM_DATA_DIAS else "passado"), None, None
    futuras = [d for d in datas if d > hoje]  # evento de hoje também sai: não dá mais tempo de vender
    if not futuras:
        return "passado", datas[0], datas[-1]
    return "futuro", futuras[0], datas[-1]


def texto_quando(ini, fim):
    if not ini:
        return ""
    if fim and fim != ini:
        if ini.month == fim.month:
            return f"{ini.day:02d} a {fim.day:02d}/{fim.month:02d}"
        return f"{ini.day:02d}/{ini.month:02d} a {fim.day:02d}/{fim.month:02d}"
    return f"{ini.day:02d}/{ini.month:02d}"


def reavaliar(db):
    """Aplica o filtro atual a todos os posts já guardados (assim, ajustes no filtro valem para o histórico)."""
    for link, mun, leg in db.execute("SELECT link, municipio, legenda FROM posts").fetchall():
        nota, termos, datas = avaliar(leg or "", mun or "")
        db.execute("UPDATE posts SET nota = ?, termos = ?, datas = ? WHERE link = ?",
                   (nota, ", ".join(termos), " | ".join(datas), link))
    db.commit()


def montar_saida(db):
    reavaliar(db)
    desde = (datetime.now(timezone.utc) - timedelta(days=DIAS_JANELA)).isoformat()
    linhas = []
    for (link, uf, mun, ig, ts, leg, nota, termos, datas, ia) in db.execute(
            "SELECT link, uf, municipio, instagram, timestamp, legenda, nota, termos, datas, ia "
            "FROM posts WHERE timestamp >= ? AND nota >= ? ORDER BY timestamp DESC", (desde, NOTA_MINIMA)):
        ia = json.loads(ia) if ia else None
        if ia is not None and ia.get("anuncia_evento") is False:
            continue
        ia = ia or {}
        sit, ini, fim = situacao_evento(leg, ts)
        if sit == "passado":
            continue  # evento que já aconteceu não interessa mais
        linhas.append([uf, mun, "@" + ig, ts[:10], texto_quando(ini, fim) or "sem data", ia.get("nome", ""),
                       ia.get("datas") or datas, ia.get("local", ""), ia.get("tipo", ""), ia.get("atracoes", ""),
                       termos, nota, link, (leg or "")[:1500], ini.isoformat() if ini else "9999"])
    linhas.sort(key=lambda l: (l[-1], l[1]))  # o que acontece primeiro vem primeiro; sem data no fim
    linhas = [l[:-1] for l in linhas]

    try:
        import site_publico
        posts_site = []
        for (link, uf, mun, ig, ts, leg, nota, termos, datas, ia) in db.execute(
                "SELECT link, uf, municipio, instagram, timestamp, legenda, nota, termos, datas, ia "
                "FROM posts WHERE timestamp >= ? AND nota >= ? ORDER BY timestamp DESC", (desde, NOTA_DUVIDOSA)):
            ia = json.loads(ia) if ia else {}
            if ia.get("anuncia_evento") is False:
                continue
            sit, ini, fim = situacao_evento(leg, ts)
            if sit == "passado":
                continue
            posts_site.append({"quando": texto_quando(ini, fim), "ordem": ini.isoformat() if ini else "9999",
                "uf": uf, "municipio": mun, "instagram": ig, "data": ts[:10], "evento": ia.get("nome", ""),
                "datas": ia.get("datas") or datas, "local": ia.get("local", ""), "atracoes": ia.get("atracoes", ""),
                "termos": termos, "link": link, "legenda": (leg or "")[:1500],
                "provavel": nota >= NOTA_MINIMA, "nota": nota})
        posts_site.sort(key=lambda p: (p["ordem"], p["municipio"]))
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
    larguras = [5, 22, 28, 12, 14, 30, 22, 22, 18, 28, 30, 6, 45, 90]
    for i, larg in enumerate(larguras, 1):
        ws.column_dimensions[get_column_letter(i)].width = larg
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
    for linha in ws.iter_rows(min_row=2):
        linha[12].hyperlink = linha[12].value
        linha[12].font = Font(color="0563C1", underline="single")
        linha[13].alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    info = wb.create_sheet("Sobre")
    info.append(["Atualizado em", datetime.now().strftime("%d/%m/%Y %H:%M")])
    info.append(["Janela", f"posts dos últimos {DIAS_JANELA} dias; eventos que já passaram ficam de fora "
                           f"(sem data citada: some {SEM_DATA_DIAS} dias depois do post)"])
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

    corte = (datetime.now() - timedelta(hours=PULAR_HORAS)).isoformat(timespec="seconds")
    recentes = {r[0] for r in db.execute("SELECT instagram FROM lidos WHERE lido_em >= ?", (corte,))}
    # perfis lidos numa rodada anterior (antes de existir a tabela "lidos")
    recentes |= {r[0] for r in db.execute("SELECT DISTINCT instagram FROM posts WHERE coletado_em >= ?", (corte,))}
    if recentes:
        print(f"{len(recentes)} perfis já lidos nas últimas {PULAR_HORAS:.0f} h serão pulados")

    for i, p in enumerate(perfis, 1):
        if p["instagram"] in recentes:
            continue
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
            nota, termos, datas = avaliar(legenda, p["municipio"])
            post = {"uf": p["uf"], "municipio": p["municipio"], "timestamp": m.get("timestamp", ""), "legenda": legenda}
            ia = ler_com_ia(post) if nota >= NOTA_MINIMA else None
            db.execute("INSERT INTO posts VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
                link, p["uf"], p["municipio"], p["instagram"], m.get("timestamp", ""), m.get("media_type", ""),
                legenda, nota, ", ".join(termos), " | ".join(datas), json.dumps(ia, ensure_ascii=False) if ia else None,
                datetime.now().isoformat(timespec="seconds")))
            n_novos += 1
        db.execute("INSERT OR REPLACE INTO lidos VALUES (?, ?)", (p["instagram"], datetime.now().isoformat(timespec="seconds")))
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
