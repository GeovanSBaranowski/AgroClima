import json
from pathlib import Path

from fontes_mapa import (
    carregar_configuracao,
    criar_configuracao,
    preparar_fontes,
    salvar_configuracao,
)


def test_resolve_caminho_relativo(tmp_path):
    fontes = preparar_fontes(
        tmp_path,
        ndvi="data/ndvi.tif",
    )

    assert fontes["ndvi"] == str(
        (tmp_path / "data" / "ndvi.tif").resolve()
    )


def test_preserva_caminho_absoluto(tmp_path):
    arquivo = (tmp_path / "solo.zip").resolve()

    fontes = preparar_fontes(
        tmp_path,
        solo=arquivo,
    )

    assert Path(fontes["solo"]) == arquivo


def test_fontes_nao_informadas_ficam_vazias(tmp_path):
    fontes = preparar_fontes(tmp_path)

    assert fontes == {
        "ndvi": None,
        "elevacao": None,
        "inclinacao": None,
        "solo": None,
    }

def test_cada_configuracao_recebe_identificador_proprio(tmp_path):
    fontes = preparar_fontes(tmp_path, ndvi="data/ndvi.tif")

    primeira = criar_configuracao(fontes)
    segunda = criar_configuracao(fontes)

    assert primeira["fontes"] == fontes
    assert primeira["id_mapa"]
    assert primeira["id_mapa"] != segunda["id_mapa"]

def test_salva_configuracao_em_json(tmp_path):
    fontes = preparar_fontes(tmp_path, ndvi="data/ndvi.tif")
    configuracao = criar_configuracao(fontes)
    arquivo = tmp_path / "configuracao" / "mapa.json"

    salvar_configuracao(configuracao, arquivo)

    dados_salvos = json.loads(arquivo.read_text(encoding="utf-8"))

    assert dados_salvos == configuracao

def test_carrega_configuracao_salva(tmp_path):
    fontes = preparar_fontes(tmp_path, ndvi="data/ndvi.tif")
    configuracao = criar_configuracao(fontes)
    arquivo = tmp_path / "mapa.json"

    salvar_configuracao(configuracao, arquivo)
    carregada = carregar_configuracao(arquivo)

    assert carregada == configuracao