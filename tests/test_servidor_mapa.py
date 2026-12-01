import threading
from datetime import date
from http.server import ThreadingHTTPServer

import geopandas as gpd
import numpy as np
import pytest
import psycopg
import rasterio
import requests
from rasterio.transform import from_origin
from shapely.geometry import Polygon

from servidor_mapa import ServidorMapa


@pytest.fixture
def endereco_servidor(tmp_path, monkeypatch):
    monkeypatch.setattr("servidor_mapa.buscar_clima", lambda *args: [])
    arquivo_ndvi = tmp_path / "ndvi.tif"

    with rasterio.open(
        arquivo_ndvi,
        "w",
        driver="GTiff",
        width=1,
        height=1,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(-53, -27, 1, 1),
    ) as raster:
        raster.write(np.array([[0.75]], dtype="float32"), 1)

    solos = gpd.GeoDataFrame(
        {
            "leg_ordem": ["LATOSSOLO"],
            "legenda": ["Solo de teste"],
        },
        geometry=[
            Polygon([
                (-53, -28),
                (-52, -28),
                (-52, -27),
                (-53, -27),
                (-53, -28),
            ])
        ],
        crs="EPSG:4326",
    )

    class ServidorTeste(ServidorMapa):
        pass

    ServidorTeste.arquivo_ndvi = arquivo_ndvi
    ServidorTeste.arquivo_elevacao = None
    ServidorTeste.arquivo_inclinacao = None
    ServidorTeste.dados_solo = solos
    ServidorTeste.data_ndvi = "2024-02-01"
    ServidorTeste.id_mapa = "mapa-de-teste"
    ServidorTeste.data_clima = date(2024, 2, 1)

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), ServidorTeste)
    thread = threading.Thread(target=servidor.serve_forever, daemon=True)
    thread.start()

    try:
        porta = servidor.server_address[1]
        yield f"http://127.0.0.1:{porta}"
    finally:
        servidor.shutdown()
        thread.join()
        servidor.server_close()


def test_consulta_ponto_com_ndvi_e_solo(endereco_servidor):
    resposta = requests.get(
        f"{endereco_servidor}/api/ponto",
        params={
            "latitude": -27.5,
            "longitude": -52.5,
            "id_mapa": "mapa-de-teste",
        },
        timeout=5,
    )

    assert resposta.status_code == 200
    dados = resposta.json()

    assert dados["latitude"] == -27.5
    assert dados["longitude"] == -52.5
    assert dados["ndvi"] == pytest.approx(0.75)
    assert dados["data_ndvi"] == "2024-02-01"
    assert dados["elevacao"] is None
    assert dados["inclinacao"] is None
    assert dados["solo"] == [
        {"categoria": "LATOSSOLO", "legenda": "Solo de teste"}
    ]


def test_ponto_fora_da_cobertura(endereco_servidor):
    resposta = requests.get(
        f"{endereco_servidor}/api/ponto",
        params={
            "latitude": -29,
            "longitude": -52.5,
            "id_mapa": "mapa-de-teste",
        },
        timeout=5,
    )

    assert resposta.status_code == 200
    assert resposta.json()["ndvi"] is None
    assert resposta.json()["solo"] == []


@pytest.mark.parametrize(
    "parametros",
    [
        {"latitude": "abc", "longitude": -52.5},
        {"latitude": 91, "longitude": -52.5},
        {"latitude": "nan", "longitude": -52.5},
        {"latitude": -27.5},
    ],
)
def test_rejeita_coordenadas_invalidas(endereco_servidor, parametros):
    resposta = requests.get(
        f"{endereco_servidor}/api/ponto",
        params={**parametros, "id_mapa": "mapa-de-teste"},
        timeout=5,
    )

    assert resposta.status_code == 400
    assert "erro" in resposta.json()


@pytest.mark.parametrize("id_mapa", [None, "outro-mapa"])
def test_rejeita_identificador_ausente_ou_diferente(
    endereco_servidor,
    id_mapa,
):
    parametros = {"latitude": -27.5, "longitude": -52.5}

    if id_mapa is not None:
        parametros["id_mapa"] = id_mapa

    resposta = requests.get(
        f"{endereco_servidor}/api/ponto",
        params=parametros,
        timeout=5,
    )

    assert resposta.status_code == 409
    assert "erro" in resposta.json()


def test_consulta_clima_na_data_e_coordenadas_exatas(endereco_servidor, monkeypatch):
    chamadas = []
    observacoes = [{"variavel": "T2M", "valor": 0.0, "unidade": "C",
                    "fonte": "NASA_POWER", "referencia_temporal": "UTC"}]

    def consulta(data, latitude, longitude):
        chamadas.append((data, latitude, longitude))
        return observacoes

    monkeypatch.setattr("servidor_mapa.buscar_clima", consulta)
    resposta = requests.get(
        f"{endereco_servidor}/api/ponto",
        params={"latitude": -27.1, "longitude": -52.62, "id_mapa": "mapa-de-teste"},
        timeout=5,
    )
    assert resposta.status_code == 200
    assert chamadas == [(date(2024, 2, 1), -27.1, -52.62)]
    assert resposta.json()["clima"] == observacoes
    assert resposta.json()["data_clima"] == "2024-02-01"
    assert resposta.json()["clima_indisponivel"] is False


def test_falha_no_banco_preserva_outros_dados(endereco_servidor, monkeypatch):
    def falhar(*args):
        raise psycopg.OperationalError("falha simulada")

    monkeypatch.setattr("servidor_mapa.buscar_clima", falhar)
    resposta = requests.get(
        f"{endereco_servidor}/api/ponto",
        params={"latitude": -27.5, "longitude": -52.5, "id_mapa": "mapa-de-teste"},
        timeout=5,
    )
    assert resposta.status_code == 200
    assert resposta.json()["clima"] is None
    assert resposta.json()["clima_indisponivel"] is True
    assert resposta.json()["ndvi"] == pytest.approx(0.75)


def test_clima_sem_observacoes_e_consulta_bem_sucedida(endereco_servidor):
    resposta = requests.get(
        f"{endereco_servidor}/api/ponto",
        params={"latitude": -27.5, "longitude": -52.5, "id_mapa": "mapa-de-teste"},
        timeout=5,
    )
    assert resposta.json()["clima"] == []
    assert resposta.json()["clima_indisponivel"] is False
