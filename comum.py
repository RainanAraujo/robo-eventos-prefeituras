"""Funções compartilhadas: acesso à API do Instagram (Graph API da Meta) e utilitários."""
import json
import os
import re
import sys
import time
import unicodedata

import requests

API_VERSION = os.getenv("GRAPH_API_VERSION", "v27.0")
IG_USER_ID = os.getenv("IG_USER_ID", "").strip()
IG_TOKEN = os.getenv("IG_TOKEN", "").strip()
GRAPH = f"https://graph.facebook.com/{API_VERSION}"

# Pausa mínima entre chamadas à API (segundos). A Meta permite cerca de 200 consultas por hora por conta;
# 20 s dá umas 180 por hora, logo abaixo do limite.
INTERVALO = float(os.getenv("INTERVALO_SEGUNDOS", "20"))

UF_CODIGO = {"MA": 21, "PI": 22}


class TokenInvalido(Exception):
    pass


class ErroAPI(Exception):
    pass


def checar_credenciais():
    if not IG_USER_ID or not IG_TOKEN:
        sys.exit(
            "Faltam as variáveis IG_USER_ID e IG_TOKEN. "
            "Veja o passo a passo no README.md."
        )


def slug(nome: str) -> str:
    s = unicodedata.normalize("NFD", nome)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", s.lower())


def handle_valido(h: str) -> bool:
    return bool(h) and re.fullmatch(r"[A-Za-z0-9._]{1,30}", h) is not None


def _uso_percentual(resp) -> float:
    """Lê os cabeçalhos de uso que a Meta devolve e retorna o maior percentual."""
    maior = 0.0

    def varrer(d):
        nonlocal maior
        if isinstance(d, dict):
            for k, v in d.items():
                if k in ("call_count", "total_time", "total_cputime") and isinstance(v, (int, float)):
                    maior = max(maior, float(v))
                else:
                    varrer(v)
        elif isinstance(d, list):
            for x in d:
                varrer(x)

    for h in ("x-app-usage", "x-business-use-case-usage"):
        bruto = resp.headers.get(h)
        if bruto:
            try:
                varrer(json.loads(bruto))
            except ValueError:
                pass
    return maior


def _minutos_para_liberar(resp) -> int:
    """A Meta informa em quantos minutos o acesso volta (estimated_time_to_regain_access)."""
    maior = 0
    bruto = resp.headers.get("x-business-use-case-usage")
    if bruto:
        try:
            for lista in json.loads(bruto).values():
                for item in lista:
                    maior = max(maior, int(item.get("estimated_time_to_regain_access") or 0))
        except (ValueError, AttributeError, TypeError):
            pass
    return maior


_ultima_chamada = 0.0
_avisou_erro_100 = False


def perfil(username: str, n_posts: int = 12):
    """Consulta um perfil comercial/criador pelo @.

    Retorna dict com username, name, followers_count, media_count e media (lista de posts
    com caption, timestamp, permalink, media_type), ou None se o perfil não existe
    ou não é conta profissional.
    """
    global _ultima_chamada, _avisou_erro_100
    if not handle_valido(username):
        return None

    campos = (
        f"business_discovery.username({username})"
        "{username,name,biography,followers_count,media_count,"
        f"media.limit({n_posts}){{caption,timestamp,permalink,media_type}}}}"
    )

    for tentativa in range(6):
        espera = INTERVALO - (time.time() - _ultima_chamada)
        if espera > 0:
            time.sleep(espera)
        _ultima_chamada = time.time()
        try:
            r = requests.get(
                f"{GRAPH}/{IG_USER_ID}",
                params={"fields": campos, "access_token": IG_TOKEN},
                timeout=40,
            )
        except requests.RequestException as e:
            print(f"   rede falhou ({e}); tentando de novo em 30 s")
            time.sleep(30)
            continue

        uso = _uso_percentual(r)
        if uso >= 95:
            print(f"   uso da API em {uso:.0f}%: pausando 5 min")
            time.sleep(300)
        elif uso >= 85:
            time.sleep(INTERVALO)  # perto do limite: dobra o intervalo desta vez

        if r.ok:
            dados = r.json().get("business_discovery")
            if dados is not None:
                dados["media"] = (dados.get("media") or {}).get("data", [])
            return dados

        try:
            erro = r.json().get("error", {})
        except ValueError:
            erro = {"message": r.text[:200]}
        codigo = erro.get("code")
        msg = erro.get("message", "")

        if codigo == 190:
            raise TokenInvalido(f"Token expirado ou inválido: {msg}")
        if codigo in (4, 17, 32, 613, 80002) or r.status_code == 429:
            pausa = max(_minutos_para_liberar(r) * 60, 300) + 60
            print(f"   limite de chamadas atingido (código {codigo}); pausando {pausa // 60} min")
            time.sleep(pausa)
            continue
        if codigo in (100, 110):
            # Perfil inexistente, pessoal (não profissional) ou privado.
            if codigo == 100 and not _avisou_erro_100:
                print(f"   (aviso: a API respondeu '{msg}' para @{username}; tratando como perfil não encontrado)")
                _avisou_erro_100 = True
            return None
        if r.status_code >= 500:
            time.sleep(60)
            continue
        raise ErroAPI(f"@{username}: HTTP {r.status_code} código {codigo}: {msg}")

    raise ErroAPI(f"@{username}: desisti depois de várias tentativas")


def municipios_ibge(ufs=("MA", "PI")):
    """Lista oficial de municípios do IBGE: [(uf, nome), ...]."""
    saida = []
    for uf in ufs:
        url = f"https://servicodados.ibge.gov.br/api/v1/localidades/estados/{UF_CODIGO[uf]}/municipios"
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        saida += [(uf, m["nome"]) for m in r.json()]
    return saida
