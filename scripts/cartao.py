"""Gera cartao/stats.svg: o cartão do GitHub Stats Extended, contando também os repositórios privados.

Só números vão para a imagem: nenhum nome de repositório é gravado.
Uso: TOKEN=... DONO=usuario python3 scripts/cartao.py
"""
import json
import math
import os
import pathlib
import urllib.parse
import urllib.request

API = "https://api.github.com"
CONSULTA = """query($cursor: String) {
  viewer {
    login
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    contributionsCollection { totalPullRequestReviewContributions }
    repositoriesContributedTo(first: 1, contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]) { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, after: $cursor) {
      nodes { stargazerCount }
      pageInfo { hasNextPage endCursor }
    }
  }
}"""


def pedir(caminho, token, corpo=None):
    pedido = urllib.request.Request(
        API + caminho,
        data=json.dumps(corpo).encode() if corpo else None,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "User-Agent": "cartao-perfil"},
    )
    with urllib.request.urlopen(pedido, timeout=30) as resposta:
        dados = json.load(resposta)
    if dados.get("errors"):
        raise SystemExit("A API do GitHub recusou a consulta: " + "; ".join(e["message"] for e in dados["errors"]))
    return dados


def buscar(token, dono):
    estrelas, cursor = 0, None
    while True:
        v = pedir("/graphql", token, {"query": CONSULTA, "variables": {"cursor": cursor}})["data"]["viewer"]
        if v["login"].lower() != dono.lower():
            raise SystemExit("O token não é do dono do perfil.")
        estrelas += sum(r["stargazerCount"] for r in v["repositories"]["nodes"])
        pagina = v["repositories"]["pageInfo"]
        if not pagina["hasNextPage"]:
            break
        cursor = pagina["endCursor"]
    busca = urllib.parse.urlencode({"q": f"author:{v['login']}", "per_page": 1})
    numeros = {
        "stars": estrelas,
        "commits": pedir(f"/search/commits?{busca}", token)["total_count"],
        "prs": v["pullRequests"]["totalCount"],
        "issues": v["issues"]["totalCount"],
        "contribs": v["repositoriesContributedTo"]["totalCount"],
    }
    revisoes = v["contributionsCollection"]["totalPullRequestReviewContributions"]
    return numeros, revisoes, v["followers"]["totalCount"]


def calcular_nota(n, revisoes, seguidores):
    """Mesma conta do GitHub Readme Stats. Devolve a nota e o percentil (menor é melhor)."""
    exp = lambda x: 1 - 2**-x
    log = lambda x: x / (1 + x)
    pesos = [
        (2, exp(n["commits"] / 1000)),
        (3, exp(n["prs"] / 50)),
        (1, exp(n["issues"] / 25)),
        (1, exp(revisoes / 2)),
        (4, log(n["stars"] / 50)),
        (1, log(seguidores / 10)),
    ]
    percentil = 100 * (1 - sum(p * x for p, x in pesos) / sum(p for p, _ in pesos))
    faixas = [(1, "S"), (12.5, "A+"), (25, "A"), (37.5, "A-"), (50, "B+"), (62.5, "B"), (75, "B-"), (87.5, "C+"), (100, "C")]
    return next(nota for limite, nota in faixas if percentil <= limite), percentil


def main():
    token = os.environ.get("TOKEN")
    if not token:
        raise SystemExit("Falta o segredo TOKEN_CARTAO nas configurações do repositório.")
    numeros, revisoes, seguidores = buscar(token, os.environ["DONO"])
    nota, percentil = calcular_nota(numeros, revisoes, seguidores)
    svg = (pathlib.Path(__file__).parent / "cartao-modelo.svg").read_text(encoding="utf-8")
    campos = {**numeros, "nota": nota, "anel": percentil / 100 * math.pi * 80}
    for campo, valor in campos.items():
        svg = svg.replace("{{" + campo + "}}", str(valor))
    destino = pathlib.Path("cartao/stats.svg")
    destino.parent.mkdir(exist_ok=True)
    destino.write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
