"""Descobre o @ oficial do Instagram de cada prefeitura do MA e do PI.

Para cada município tenta, nesta ordem:
  1. o @ já conhecido (perfis_semente.csv ou perfis.csv de uma rodada anterior);
  2. os links de Instagram que aparecem no site oficial ({cidade}.{uf}.gov.br);
  3. os padrões de nome mais comuns (prefeiturade{cidade}, prefeitura{cidade}{uf}, ...).
Cada candidato é confirmado na API da Meta. Fica o primeiro com post nos últimos 120 dias;
se só houver contas paradas, fica a mais recente, marcada como "parado".

Rode uma vez (leva algumas horas por causa do limite da API). Pode interromper e rodar de
novo: ele continua de onde parou. Para corrigir um @ na mão, edite perfis.csv e coloque
status "manual".
"""
import csv
import os
import re
from datetime import datetime, timedelta, timezone

import requests
import urllib3

from comum import TokenInvalido, checar_credenciais, handle_valido, municipios_ibge, perfil, slug

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

ARQ = "perfis.csv"
SEMENTE = "perfis_semente.csv"
CAMPOS = ["uf", "municipio", "instagram", "status", "ultimo_post", "seguidores", "fonte", "verificado_em"]
DIAS_ATIVO = 120
# Modo revisar: tenta de novo, com muito mais variações de nome, as prefeituras "nao_encontrado" e "parado".
REVISAR = os.getenv("REVISAR", "") == "1"
MAX_EXTRAS = int(os.getenv("MAX_EXTRAS", "40"))
NAO_PERFIS = {"p", "reel", "reels", "stories", "explore", "tv", "accounts", "share"}


def ler_csv(caminho):
    if not os.path.exists(caminho):
        return {}
    with open(caminho, newline="", encoding="utf-8") as f:
        return {(l["uf"], l["municipio"]): l for l in csv.DictReader(f)}


def salvar(linhas):
    tmp = ARQ + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        w.writeheader()
        for l in linhas:
            w.writerow({k: l.get(k, "") for k in CAMPOS})
    os.replace(tmp, ARQ)


def links_do_site(cidade, uf):
    s, u = slug(cidade), uf.lower()
    cab = {"User-Agent": "Mozilla/5.0 (compatible; mapeamento-eventos/1.0)"}
    for url in (f"https://{s}.{u}.gov.br/", f"https://www.{s}.{u}.gov.br/", f"http://{s}.{u}.gov.br/"):
        try:
            r = requests.get(url, headers=cab, timeout=15, verify=False)
        except requests.RequestException:
            continue
        if r.status_code >= 400:
            continue
        achados = []
        for m in re.finditer(r"instagram\.com/([A-Za-z0-9._]{2,30})", r.text):
            h = m.group(1).strip(".").lower()
            if h in NAO_PERFIS or h in achados:
                continue
            achados.append(h)
        # Só fica @ com cara de prefeitura ou com o nome da cidade
        # (evita perfil pessoal do prefeito ou da empresa que fez o site).
        achados = [h for h in achados if parece_prefeitura(h, cidade)]
        return achados[:4]
    return []


def parece_prefeitura(texto, cidade):
    t = slug(texto or "")
    nome = slug(cidade)
    return bool(re.search(r"pref|^pm|gov|munic", t)) or (len(nome) >= 4 and nome in t)


def padroes(cidade, uf):
    s, u = slug(cidade), uf.lower()
    return [
        f"prefeiturade{s}", f"prefeitura{s}", f"prefeiturade{s}{u}", f"prefeitura{s}{u}",
        f"prefeituradade{s}", f"pm{s}", f"pref{s}", f"prefeitura.{s}", f"prefeiturade{s}oficial",
    ]


CONECTIVOS = {"do", "da", "de", "dos", "das", "e"}
ESTADO = {"MA": ("maranhao", "ma"), "PI": ("piaui", "pi")}


def precisa_confirmar_estado(h, cidade, uf):
    """@ feito só com o 'nome curto' (ex.: prefeituradeitinga para Itinga do Maranhão) pode ser de outra cidade
    com o mesmo nome em outro estado."""
    t = slug(h)
    por_extenso, sigla = ESTADO[uf]
    palavras = [slug(p) for p in re.split(r"[\s\-']+", cidade) if slug(p)]
    cheio = "".join(palavras)
    sem_conectivos = "".join(p for p in palavras if p not in CONECTIVOS)
    if cheio in t or sem_conectivos in t or por_extenso in t or t.endswith(sigla):
        return False
    return True


def menciona_estado(dados, uf):
    por_extenso, sigla = ESTADO[uf]
    texto = " ".join([dados.get("name") or "", dados.get("biography") or ""])
    norm = slug(texto.replace(" ", "_"))  # sem acentos, sem espaços
    bruto = texto.lower()
    return por_extenso in norm or re.search(rf"(^|[\s\-/–(,]){sigla}($|[\s.,)/!])", bruto) is not None


def padroes_extras_v1(cidade, uf):
    """Versão usada na 1ª revisão (mantida só para saber quais @ já foram testados)."""
    u = uf.lower()
    por_extenso, sigla = ESTADO[uf]
    palavras = [slug(p) for p in re.split(r"[\s\-']+", cidade) if slug(p)]
    sem_conectivos = "".join(p for p in palavras if p not in CONECTIVOS)
    cheio = "".join(palavras)
    # nome sem o "do Maranhão" / "do Piauí" do fim
    base_pal = palavras[:]
    if base_pal and base_pal[-1] == por_extenso:
        base_pal = base_pal[:-1]
        if base_pal and base_pal[-1] in CONECTIVOS:
            base_pal = base_pal[:-1]
    base = "".join(base_pal)
    base_sc = "".join(p for p in base_pal if p not in CONECTIVOS)

    nomes = []
    # ordem pensada pelos casos reais: prefeituradeaxixa_, prefdeamapadoma, prefamarantemaranhao
    for n in (cheio, base + "do" + sigla, base_sc + por_extenso, base_sc + sigla, sem_conectivos, base,
              base + sigla, base + "do" + por_extenso, base_sc):
        if n and n not in nomes:
            nomes.append(n)
    principais = ["prefeiturade", "pref", "prefeitura", "prefde"]
    candidatos = []
    for n in nomes:  # primeiro: prefixos comuns, sem nada no fim ou com "_" no fim
        for suf in ("", "_"):
            for pre in principais:
                h = f"{pre}{n}{suf}"
                if handle_valido(h) and h not in candidatos:
                    candidatos.append(h)
    for n in nomes:  # depois: formas mais raras
        for pre in principais + ["pm", "pmde", "prefeituramunicipalde", "prefeitura_", "prefeiturade_", "_prefeiturade"]:
            for suf in ("", "_", u, "oficial", "_" + u, "." + u, "_oficial"):
                h = f"{pre}{n}{suf}"
                if handle_valido(h) and h not in candidatos:
                    candidatos.append(h)
    ja = set(padroes(cidade, uf))
    return [h for h in candidatos if h not in ja][:25]


ABREVIACOES = {"presidente": ["pres", "pres_"], "governador": ["gov", "gov_"], "senador": ["sen"],
               "sao": ["s", "sao"], "santa": ["sta"], "santo": ["sto"], "nossa": ["ns"], "monsenhor": ["mons"],
               "coronel": ["cel"], "doutor": ["dr"], "padre": ["pe"], "dom": ["d"]}


def padroes_extras(cidade, uf):
    """Variações usadas no modo revisar, na ordem do mais provável para o menos provável.
    Casos reais que guiaram a ordem: prefeituradeaxixa_, prefdeamapadoma, prefamarantemaranhao,
    prefeituradepedreiras_oficial, presdutrama, prefeiturapassagemfranca, prefeituracapinzaldonorte_."""
    u = uf.lower()
    por_extenso, sigla = ESTADO[uf]
    palavras = [slug(p) for p in re.split(r"[\s\-']+", cidade) if slug(p)]
    sem_conectivos = "".join(p for p in palavras if p not in CONECTIVOS)
    cheio = "".join(palavras)
    base_pal = palavras[:]
    if base_pal and base_pal[-1] == por_extenso:  # tira o "do Maranhão" / "do Piauí" do fim
        base_pal = base_pal[:-1]
        if base_pal and base_pal[-1] in CONECTIVOS:
            base_pal = base_pal[:-1]
    base = "".join(base_pal)
    base_sc = "".join(p for p in base_pal if p not in CONECTIVOS)

    nomes = []
    # ordem tirada dos @ reais achados: nome+sigla é o mais comum (lagoagrandema, castelopi, saomateusma)
    for n in (base + sigla, cheio, base + "do" + sigla, base, base_sc + por_extenso, sem_conectivos,
              base_sc + sigla, base + "do" + por_extenso, base_sc):
        if n and n not in nomes:
            nomes.append(n)
    # nomes abreviados: Presidente Dutra -> presdutra; São Mateus -> smateus; Santa Inês -> staines
    abreviados = []
    if base_pal and base_pal[0] in ABREVIACOES:
        resto = "".join(p for p in base_pal[1:] if p not in CONECTIVOS)
        for ab in ABREVIACOES[base_pal[0]]:
            for n in (ab + resto + sigla, ab + resto):
                if n not in abreviados and n not in nomes:
                    abreviados.append(n)

    candidatos = []

    def add(h):
        if handle_valido(h) and h not in candidatos:
            candidatos.append(h)

    for n in nomes[:4]:  # 1) prefixos mais comuns, sem nada ou com "_" no fim
        for pre in ("prefeiturade", "prefeitura", "pref"):
            for suf in ("", "_"):
                add(f"{pre}{n}{suf}")
    for n in abreviados:  # 2) abreviações, com e sem prefixo (presdutrama)
        add(n)
        add(f"pref{n}")
        add(f"prefeitura{n}")
    for n in nomes[:4]:  # 3) prefde / pm (prefdemaranhaozinho, pmcaldeiraogrande)
        for pre in ("prefde", "pm"):
            add(f"{pre}{n}")
    for n in nomes[1:4]:  # 4) "_oficial" no fim (prefeituradepedreiras_oficial)
        for pre in ("prefeiturade", "prefeitura"):
            add(f"{pre}{n}_oficial")
            add(f"{pre}{n}oficial")
    for n in nomes[4:]:  # 5) outras formas do nome
        for pre in ("prefeiturade", "prefeitura", "pref", "prefde"):
            for suf in ("", "_"):
                add(f"{pre}{n}{suf}")
    for n in nomes:  # 6) formas raras
        for pre in ("prefeiturade", "prefeitura", "pref", "prefde", "pm", "pmde", "prefeituramunicipalde",
                    "prefeitura_", "prefeiturade_"):
            for suf in ("", "_", "_" + u, "." + u, "_oficial"):
                add(f"{pre}{n}{suf}")
    ja = set(padroes(cidade, uf))
    return [h for h in candidatos if h not in ja][:MAX_EXTRAS]


def data_ultimo_post(dados):
    datas = [m.get("timestamp") for m in dados.get("media", []) if m.get("timestamp")]
    return max(datas)[:10] if datas else ""


def main():
    checar_credenciais()
    anteriores = ler_csv(ARQ)
    semente = ler_csv(SEMENTE)
    municipios = municipios_ibge()
    print(f"{len(municipios)} municípios")

    linhas = []
    limite_ativo = (datetime.now(timezone.utc) - timedelta(days=DIAS_ATIVO)).date().isoformat()

    for i, (uf, cidade) in enumerate(municipios, 1):
        chave = (uf, cidade)
        ant = anteriores.get(chave)
        revisar_esta = REVISAR and (not ant or (ant.get("status") in ("nao_encontrado", "parado")
                                                and ant.get("fonte") != "revisao2"))
        if ant and ant.get("status") in ("ok", "manual", "nao_encontrado", "parado") and not revisar_esta:
            linhas.append(ant)
            continue

        print(f"[{i}/{len(municipios)}] {cidade}/{uf}" + (" (revisão)" if revisar_esta else ""))
        candidatos = []
        if revisar_esta and ant and ant.get("fonte") == "revisao":
            # já passou pela 1ª revisão: testa só as formas novas
            ja_testados = set(padroes_extras_v1(cidade, uf))
            fontes = [h for h in padroes_extras(cidade, uf) if h not in ja_testados]
        elif revisar_esta and ant:
            # os padrões básicos já foram testados na primeira rodada
            fontes = links_do_site(cidade, uf) + padroes_extras(cidade, uf)
        elif revisar_esta:
            fontes = ([(semente.get(chave) or {}).get("instagram", "")] + links_do_site(cidade, uf)
                      + padroes(cidade, uf) + padroes_extras(cidade, uf))
        else:
            fontes = [(semente.get(chave) or {}).get("instagram", "")] + links_do_site(cidade, uf) + padroes(cidade, uf)
        for h in fontes:
            h = (h or "").strip().lstrip("@").lower()
            if handle_valido(h) and h not in candidatos:
                candidatos.append(h)

        melhor = None
        if revisar_esta and ant and ant.get("status") == "parado":
            # se nada melhor aparecer, fica a conta parada que já tínhamos
            melhor = {k: ant.get(k, "") for k in ("instagram", "ultimo_post", "seguidores", "status")}
        for h in candidatos:
            try:
                dados = perfil(h, n_posts=3)
            except TokenInvalido as e:
                salvar(linhas + [anteriores[k] for k in anteriores if k not in {(l["uf"], l["municipio"]) for l in linhas}])
                raise SystemExit(f"{e}\nGere um token novo (README.md) e rode de novo; o progresso foi salvo.")
            if not dados:
                continue
            if not (parece_prefeitura(dados.get("username", h), cidade) or parece_prefeitura(dados.get("name", ""), cidade)):
                print(f"   (ignorei @{h}: não parece perfil da prefeitura)")
                continue
            if precisa_confirmar_estado(h, cidade, uf) and not menciona_estado(dados, uf):
                print(f"   (ignorei @{h}: o perfil não menciona {ESTADO[uf][0]}; pode ser de outro estado)")
                continue
            ultimo = data_ultimo_post(dados)
            fonte = "semente" if h == (semente.get(chave) or {}).get("instagram", "").lower() else (
                "padrao" if h in padroes(cidade, uf) else "site")
            cand = {"instagram": dados.get("username", h), "ultimo_post": ultimo,
                    "seguidores": dados.get("followers_count", ""), "fonte": fonte}
            if ultimo and ultimo >= limite_ativo:
                melhor = {**cand, "status": "ok"}
                break
            if not melhor or (ultimo or "") > (melhor.get("ultimo_post") or ""):
                melhor = {**cand, "status": "parado"}

        linha = {"uf": uf, "municipio": cidade, "verificado_em": datetime.now().date().isoformat()}
        linha.update(melhor or {"instagram": "", "status": "nao_encontrado"})
        if revisar_esta:
            linha["fonte"] = "revisao2"  # marca como revisada, para poder retomar se a rodada parar no meio
        print(f"   -> {linha['status']} @{linha['instagram']} (último post {linha.get('ultimo_post', '')})")
        linhas.append(linha)
        salvar(linhas + [v for k, v in anteriores.items() if k not in {(l["uf"], l["municipio"]) for l in linhas}])

    salvar(linhas)
    resumo = {}
    for l in linhas:
        resumo[l["status"]] = resumo.get(l["status"], 0) + 1
    print("Pronto:", resumo)
    print("Os 'nao_encontrado' e 'parado' valem uma olhada manual: preencha o @ em perfis.csv com status 'manual'.")


if __name__ == "__main__":
    main()
