import json

import folium

from fontes_mapa import criar_configuracao, preparar_fontes
from gerar_mapa import salvar_mapa_com_configuracao


def test_mapa_e_configuracao_usam_mesmo_identificador(tmp_path):
    mapa = folium.Map(location=[-27.1, -52.62])

    fontes = preparar_fontes(tmp_path, ndvi="dados/ndvi.tif")
    configuracao = criar_configuracao(fontes)

    arquivo_mapa = tmp_path / "mapa.html"
    arquivo_configuracao = tmp_path / "configuracao.json"

    salvar_mapa_com_configuracao(
        mapa,
        configuracao,
        arquivo_mapa,
        arquivo_configuracao,
    )

    html = arquivo_mapa.read_text(encoding="utf-8")
    dados_salvos = json.loads(
        arquivo_configuracao.read_text(encoding="utf-8")
    )

    identificador = dados_salvos["id_mapa"]

    assert f'id_mapa: "{identificador}"' in html
    assert dados_salvos["fontes"] == fontes