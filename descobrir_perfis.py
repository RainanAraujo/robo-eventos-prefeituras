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
        if ant and ant.get("status") in ("ok", "manual", "nao_encontrado", "parado"):
            linhas.append(ant)
            continue

        print(f"[{i}/{len(municipios)}] {cidade}/{uf}")
        candidatos = []
        for h in [(semente.get(chave) or {}).get("instagram", "")] + links_do_site(cidade, uf) + padroes(cidade, uf):
            h = (h or "").strip().lstrip("@").lower()
            if handle_valido(h) and h not in candidatos:
                candidatos.append(h)

        melhor = None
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
