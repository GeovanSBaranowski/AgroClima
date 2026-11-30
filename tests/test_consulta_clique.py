import folium

from consulta_clique import ConsultaPorClique


def test_mapa_inclui_identificador_na_consulta():
    mapa = folium.Map(location=[-27.1, -52.62])
    ConsultaPorClique("mapa-de-teste").add_to(mapa)

    html = mapa.get_root().render()

    assert 'id_mapa: "mapa-de-teste"' in html
    assert "/api/ponto?" in html