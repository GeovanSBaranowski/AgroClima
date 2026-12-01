import json
import os
from datetime import date
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from math import isfinite
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import geopandas as gpd
import psycopg
import rasterio
from dotenv import load_dotenv

from clima_ponto import consultar_clima_ponto
from consultar_raster_ponto import consultar_raster_ponto
from consultar_solo import consultar_solo_ponto, formatar_valor
from fontes_mapa import carregar_configuracao

PASTA_MAPAS = Path(__file__).resolve().parent.parent / "data" / "maps"


def buscar_clima(data_clima, latitude, longitude):
    with psycopg.connect(
        host=os.environ["PGHOST"],
        port=int(os.environ["PGPORT"]),
        dbname=os.environ["PGDATABASE"],
        user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"],
        connect_timeout=5,
    ) as conexao:
        return consultar_clima_ponto(conexao, data_clima, latitude, longitude)

class ServidorMapa(SimpleHTTPRequestHandler):
    arquivo_ndvi = None
    arquivo_elevacao = None
    arquivo_inclinacao = None
    dados_solo = None
    data_ndvi = None
    id_mapa = None
    data_clima = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PASTA_MAPAS), **kwargs)

    def do_GET(self):
        requisicao = urlparse(self.path)

        if requisicao.path != "/api/ponto":
            return super().do_GET()

        parametros = parse_qs(requisicao.query)

        id_recebido = parametros.get("id_mapa", [None])[0]



        if not self.id_mapa or id_recebido != self.id_mapa:
            return self.enviar_json(
                {
                    "erro": (
                        "O mapa e o servidor estão usando configurações "
                        "diferentes. Reinicie o servidor e atualize o mapa."
                    )
                },
                status=409,
            )

        try:
            latitude = float(parametros["latitude"][0])
            longitude = float(parametros["longitude"][0])

            if not (
                isfinite(latitude)
                and isfinite(longitude)
                and -90 <= latitude <= 90
                and -180 <= longitude <= 180
            ):
                raise ValueError("Coordenadas fora do intervalo válido")

        except (KeyError, ValueError, IndexError):
            return self.enviar_json(
                {"erro": "Informe latitude e longitude válidas."},
                status=400,
            )

        valor_ndvi = None

        if self.arquivo_ndvi is not None:
            valor_ndvi = consultar_raster_ponto(
                self.arquivo_ndvi,
                latitude=latitude,
                longitude=longitude,
            )

        valor_elevacao = None
        valor_inclinacao = None

        if self.arquivo_elevacao is not None:
            valor_elevacao = consultar_raster_ponto(
                self.arquivo_elevacao,
                latitude=latitude,
                longitude=longitude,
            )

        if self.arquivo_inclinacao is not None:
            valor_inclinacao = consultar_raster_ponto(
                self.arquivo_inclinacao,
                latitude=latitude,
                longitude=longitude,
            )

        unidades_solo = None

        if self.dados_solo is not None:
            encontrados = consultar_solo_ponto(
                self.dados_solo,
                latitude=latitude,
                longitude=longitude,
            )

            unidades_solo = []

            for _, unidade in encontrados.iterrows():
                unidades_solo.append({
                    "categoria": formatar_valor(unidade.get("leg_ordem")),
                    "legenda": formatar_valor(unidade.get("legenda")),
                })

        try:
            clima = buscar_clima(self.data_clima, latitude, longitude)
            clima_indisponivel = False
        except (psycopg.Error, KeyError, ValueError):
            clima = None
            clima_indisponivel = True
        self.enviar_json({
            "latitude": latitude,
            "longitude": longitude,
            "ndvi": valor_ndvi,
            "data_ndvi": self.data_ndvi,
            "elevacao": valor_elevacao,
            "inclinacao": valor_inclinacao,
            "solo": unidades_solo,
            "data_clima": self.data_clima.isoformat(),
            "clima": clima,
            "clima_indisponivel": clima_indisponivel,
        })

    def enviar_json(self, dados, status=200):
        conteudo = json.dumps(dados, ensure_ascii=False).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(conteudo)))
        self.end_headers()
        self.wfile.write(conteudo)


if __name__ == "__main__":
    raiz_projeto = Path(__file__).resolve().parent.parent

    load_dotenv(raiz_projeto / ".env")

    arquivo_configuracao = (
        raiz_projeto / "data" / "configuracao" / "mapa_atual.json"
    )

    configuracao = carregar_configuracao(arquivo_configuracao)
    fontes = configuracao["fontes"]

    ServidorMapa.id_mapa = configuracao["id_mapa"]

    ServidorMapa.data_clima = date.fromisoformat(
        configuracao["data_clima"]
    )

    print(f"Data climática do mapa: {ServidorMapa.data_clima}")

    for nome in ("ndvi", "elevacao", "inclinacao", "solo"):
        caminho = fontes[nome]

        if caminho is None:
            continue

        arquivo = Path(caminho)

        if not arquivo.is_file():
            raise FileNotFoundError(
                f"Arquivo de {nome} não encontrado: {arquivo}"
            )

        if nome == "solo":
            ServidorMapa.dados_solo = gpd.read_file(arquivo)
        else:
            setattr(ServidorMapa, f"arquivo_{nome}", arquivo)

    if ServidorMapa.arquivo_ndvi is not None:
        with rasterio.open(ServidorMapa.arquivo_ndvi) as raster:
            ServidorMapa.data_ndvi = raster.tags().get(
                "data_observacao_utc"
            )

    endereco = ("127.0.0.1", 8001)

    print("Configuração carregada:", arquivo_configuracao)
    print("Servidor disponível em http://127.0.0.1:8001/chapeco.html")

    ThreadingHTTPServer(endereco, ServidorMapa).serve_forever()