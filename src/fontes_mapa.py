import json
from pathlib import Path
from uuid import uuid4


def preparar_fontes(raiz_projeto, ndvi=None, elevacao=None, inclinacao=None, solo=None):
    raiz = Path(raiz_projeto).resolve()

    arquivos = {
        "ndvi": ndvi,
        "elevacao": elevacao,
        "inclinacao": inclinacao,
        "solo": solo,
    }

    fontes = {}

    for nome, caminho in arquivos.items():
        if caminho is None:
            fontes[nome] = None
        else:
            fontes[nome] = str((raiz / caminho).resolve())

    return fontes


def criar_configuracao(fontes):
    return {
        "id_mapa": uuid4().hex,
        "fontes": fontes,
    }


def salvar_configuracao(configuracao, arquivo):
    caminho = Path(arquivo)
    caminho.parent.mkdir(parents=True, exist_ok=True)

    caminho.write_text(
        json.dumps(configuracao, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

def carregar_configuracao(arquivo):
    caminho = Path(arquivo)

    dados = json.loads(caminho.read_text(encoding="utf-8"))

    return dados