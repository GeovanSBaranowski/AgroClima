import argparse
import json
import os
from datetime import date, datetime, timezone
from html import escape
from pathlib import Path

import folium
import geopandas as gpd
import psycopg
from dotenv import load_dotenv

from camada_elevacao import adicionar_camada_elevacao
from camada_inclinacao import adicionar_camada_inclinacao
from camada_ndvi import adicionar_camada_ndvi
from camada_satelite import adicionar_camada_satelite
from camada_solo import (
    COR_NAO_IDENTIFICADA,
    CORES_SOLO,
    adicionar_camada_solo,
)
from coletar_limite import validar_limite
from configuracao import LATITUDE_REFERENCIA, LONGITUDE_REFERENCIA
from consulta_clique import ConsultaPorClique
from consultar_clima import consultar_observacoes
from consultar_raster_ponto import consultar_raster_ponto
from consultar_solo import consultar_solo_ponto, formatar_valor
from data_ndvi import avaliar_data_raster_ndvi
from fontes_mapa import criar_configuracao, preparar_fontes, salvar_configuracao


def montar_popup(registros, data_observacao):
    nomes_variaveis = {
        "T2M": "Temperatura do ar",
        "RH2M": "Umidade relativa do ar",
        "PRECTOTCORR": "Precipitação",
    }

    linhas = [
        f"<b>Observações de {data_observacao:%d/%m/%Y}</b>",
        "Fonte: NASA POWER | UTC",
    ]

    if not registros:
        linhas.append("Sem observações disponíveis para esta data.")
        return "<br>".join(linhas)

    for registro in registros:
        codigo = registro["variavel"]
        nome = nomes_variaveis.get(codigo, codigo)
        valor = registro["valor"]

        if valor is None:
            texto_valor = "Sem medição"
        else:
            texto_valor = f"{valor:.2f} {registro['unidade']}"

        linhas.append(
            f"{escape(nome)}: {escape(texto_valor)}"
        )

    return "<br>".join(linhas)

def montar_popup_solo(unidades):
    linhas = [
        "<b>Unidades de mapeamento no ponto</b>",
        "Fonte: IBGE | BDiA",
    ]

    if unidades.empty:
        linhas.append("Nenhuma unidade de solo encontrada neste ponto.")
        return "<br>".join(linhas)

    for _, unidade in unidades.iterrows():
        categoria = formatar_valor(unidade.get("leg_ordem"))
        legenda = formatar_valor(unidade.get("legenda"))

        linhas.append(
            f"Categoria: {escape(categoria)}"
        )
        linhas.append(
            f"Unidade: {escape(legenda)}"
        )

    return "<br>".join(linhas)

def montar_popup_integrado(registros, data_observacao, unidades_solo=None):
    conteudo = montar_popup(registros, data_observacao)

    if unidades_solo is not None:
        conteudo += "<br><br>" + montar_popup_solo(unidades_solo)

    return conteudo

def montar_popup_ndvi(valor, avaliacao_data=None):
    linhas = [
        "<b>NDVI no ponto</b>",
        "Fonte: Sentinel-2",
    ]

    if avaliacao_data is None or avaliacao_data["situacao"] == "ausente":
        linhas.append("Data da imagem nao verificada: tag ausente.")

    elif avaliacao_data["situacao"] == "invalida":
        linhas.append("Data da imagem nao verificada: tag invalida.")

    elif avaliacao_data["situacao"] in ("coincide", "diferente"):
        data_ndvi = avaliacao_data["data_ndvi"]

        linhas.append(f"Data registrada: {data_ndvi:%d/%m/%Y} UTC")

        if avaliacao_data["situacao"] == "coincide":
            linhas.append("A data coincide com a data climatica.")
        else:
            linhas.append("A data difere da data climatica.")

    else:
        raise ValueError("Situacao da data de NDVI desconhecida")

    if valor is None:
        linhas.append("NDVI indisponivel neste ponto.")
    else:
        linhas.append(f"NDVI: {valor:.4f}")

    return "<br>".join(linhas)

def montar_popup_superficie(valores):
    linhas = [
        "<b>Superficie no ponto</b>",
        "Fonte: Copernicus DEM",
    ]

    campos = [
        ("elevacao", "Elevacao", "m"),
        ("inclinacao", "Inclinacao", "graus"),
    ]

    for chave, nome, unidade in campos:
        if chave not in valores:
            continue

        valor = valores[chave]

        if valor is None:
            texto = "Indisponivel"
        else:
            texto = f"{valor:.2f} {unidade}"

        linhas.append(f"{nome}: {texto}")

    return "<br>".join(linhas)

def estilizar_contorno_cena(feicao):
    return {
        "color": "#e67e22",
        "weight": 2,
        "fill": False,
    }

def adicionar_contornos_cenas(mapa, dados_catalogo, data_observacao):
    if dados_catalogo.get("type") != "FeatureCollection":
        raise ValueError("O catalogo precisa ser uma FeatureCollection")

    total = 0

    for cena in dados_catalogo["features"]:
        instante = datetime.fromisoformat(
            cena["properties"]["datetime"]
        )

        data_cena = instante.astimezone(timezone.utc).date()  # noqa: UP017

        if data_cena != data_observacao:
            continue

        identificador = escape(cena["id"])

        folium.GeoJson(
            data=cena["geometry"],
            name=f"Cena {identificador}",
            tooltip=identificador,
            style_function=estilizar_contorno_cena,
        ).add_to(mapa)

        total += 1

    return total

def estilizar_limite_municipal(feicao):
    return {
        "color": "#3388ff",
        "weight": 2,
        "fill": False,
    }

def salvar_mapa_com_configuracao(
    mapa,
    configuracao,
    arquivo_mapa,
    arquivo_configuracao,
):
    ConsultaPorClique(configuracao["id_mapa"]).add_to(mapa)
    mapa.save(str(arquivo_mapa))
    salvar_configuracao(configuracao, arquivo_configuracao)
        
if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Gera o mapa com observacoes meteorologicas"
    )

    parser.add_argument(
        "--data",
        type=date.fromisoformat,
        required=True,
        help="Data das observacoes, por exemplo: 2024-02-01",
    )

    parser.add_argument(
        "--pasta-cenas",
        type=Path,
        help="Pasta da consulta ao catalogo de satelite",
    )

    parser.add_argument(
        "--raster",
        type=Path,
        help="GeoTIFF que sera exibido no mapa",
    )

    parser.add_argument(
        "--ndvi",
        type=Path,
        help="GeoTIFF de NDVI que sera exibido no mapa",
    )

    parser.add_argument(
        "--elevacao",
        type=Path,
        help="GeoTIFF de elevacao que sera exibido no mapa",
    )

    parser.add_argument(
        "--inclinacao",
        type=Path,
        help="GeoTIFF de inclinacao em graus",
    )

    parser.add_argument(
        "--solo",
        type=Path,
        help="Arquivo vetorial das unidades de solo",
    )

    argumentos = parser.parse_args()

    raiz_projeto = Path(__file__).resolve().parent.parent

    pasta_raw = raiz_projeto / "data" / "raw" / "ibge_malhas"

    arquivos = sorted(
        pasta_raw.glob("chapeco_4204202_minima_*.geojson")
    )

    if not arquivos:
        raise FileNotFoundError(
            f"Nenhum limite de Chapeco encontrado em {pasta_raw}"
        )    

    arquivo_raw = arquivos[-1]

    dados = json.loads(
        arquivo_raw.read_text(encoding="utf-8")
    )

    validar_limite(dados, "4204202")

    ponto_referencia = [LATITUDE_REFERENCIA, LONGITUDE_REFERENCIA]

    ndvi_consultado = False
    valor_ndvi = None

    load_dotenv(raiz_projeto / ".env")

    with psycopg.connect(
        host=os.environ["PGHOST"],
        port=int(os.environ["PGPORT"]),
        dbname=os.environ["PGDATABASE"],
        user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"],
        connect_timeout=10,
    ) as conexao:
        registros = consultar_observacoes(
            conexao,
            data_observacao=argumentos.data,
            latitude=ponto_referencia[0],
            longitude=ponto_referencia[1],
        )

    conteudo_popup = montar_popup_integrado(
        registros,
        argumentos.data,
    )

    mapa = folium.Map(
        location=ponto_referencia,
        tiles="OpenStreetMap",
        control_scale=True,
    )

    if argumentos.raster is not None:
        arquivo_raster = (
            raiz_projeto / argumentos.raster
        ).resolve()

        adicionar_camada_satelite(
            mapa,
            arquivo_raster,
        )

        print(f"Imagem utilizada: {arquivo_raster}")

    if argumentos.ndvi is not None:
        arquivo_ndvi = (
            raiz_projeto / argumentos.ndvi
        ).resolve()

        valor_ndvi = consultar_raster_ponto(
            arquivo_ndvi,
            latitude=ponto_referencia[0],
            longitude=ponto_referencia[1],
        )

        avaliacao_data_ndvi = avaliar_data_raster_ndvi(
            arquivo_ndvi,
            argumentos.data,
        )
        ndvi_consultado = True

        adicionar_camada_ndvi(
            mapa,
            arquivo_ndvi,
        )

        print(f"NDVI utilizado: {arquivo_ndvi}")

        legenda_ndvi = """
        <div style="
            position: fixed;
            bottom: 35px;
            left: 20px;
            z-index: 9999;
            background: white;
            padding: 10px 12px;
            border: 1px solid #777;
            border-radius: 4px;
            font-size: 13px;
        ">
            <strong>NDVI Sentinel-2</strong><br>
            <span style="color: #2d6eb4;">&#9632;</span>
            -1 a menos de 0<br>
            <span style="color: #dcc8a0;">&#9632;</span>
            0 a menos de 0,2<br>
            <span style="color: #96c850;">&#9632;</span>
            0,2 a menos de 0,5<br>
            <span style="color: #1e7837;">&#9632;</span>
            0,5 a 1<br>
            <span style="color: #963caa;">&#9632;</span>
            Fora de [-1, 1]
        </div>
        """

        mapa.get_root().html.add_child(
            folium.Element(legenda_ndvi)
        )

    if argumentos.elevacao is not None:
        arquivo_elevacao = (
            raiz_projeto / argumentos.elevacao
        ).resolve()

        adicionar_camada_elevacao(
            mapa,
            arquivo_elevacao,
        )

        print(f"Elevacao utilizada: {arquivo_elevacao}")

        legenda_elevacao = """
        <div style="
            position: fixed;
            bottom: 190px;
            left: 20px;
            z-index: 9999;
            background: white;
            padding: 10px 12px;
            border: 1px solid #777;
            border-radius: 4px;
            font-size: 13px;
        ">
            <strong>Elevacao da superficie (m)</strong><br>
            <span style="color: #28784b;">&#9632;</span>
            Menos de 400<br>
            <span style="color: #96be5f;">&#9632;</span>
            400 a menos de 500<br>
            <span style="color: #ebd77d;">&#9632;</span>
            500 a menos de 600<br>
            <span style="color: #d7914b;">&#9632;</span>
            600 a menos de 700<br>
            <span style="color: #875037;">&#9632;</span>
            700 ou mais
        </div>
        """

        mapa.get_root().html.add_child(
            folium.Element(legenda_elevacao)
        )

    if argumentos.inclinacao is not None:
        arquivo_inclinacao = (
            raiz_projeto / argumentos.inclinacao
        ).resolve()

        adicionar_camada_inclinacao(
            mapa,
            arquivo_inclinacao,
        )

        print(f"Inclinacao utilizada: {arquivo_inclinacao}")

        legenda_inclinacao = """
        <div style="
            position: fixed;
            bottom: 345px;
            left: 20px;
            z-index: 9999;
            background: white;
            padding: 10px 12px;
            border: 1px solid #777;
            border-radius: 4px;
            font-size: 13px;
        ">
            <strong>Inclinacao (graus)</strong><br>
            <span style="color: #28784b;">&#9632;</span>
            0 a menos de 5<br>
            <span style="color: #96be5f;">&#9632;</span>
            5 a menos de 10<br>
            <span style="color: #ebd77d;">&#9632;</span>
            10 a menos de 20<br>
            <span style="color: #d7914b;">&#9632;</span>
            20 a menos de 30<br>
            <span style="color: #b93c32;">&#9632;</span>
            30 a menos de 90<br>
            <span style="color: #963caa;">&#9632;</span>
            Fora do intervalo
        </div>
        """

        mapa.get_root().html.add_child(
            folium.Element(legenda_inclinacao)
        )

    if argumentos.solo is not None:
        arquivo_solo = (
            raiz_projeto / argumentos.solo
        ).resolve()

        solos = gpd.read_file(arquivo_solo)

        unidades_no_ponto = consultar_solo_ponto(
            solos,
            latitude=ponto_referencia[0],
            longitude=ponto_referencia[1],
        )

        conteudo_popup = montar_popup_integrado(
            registros,
            argumentos.data,
            unidades_no_ponto,
        )

        adicionar_camada_solo(
            mapa,
            solos,
        )

        itens_legenda = []

        for categoria, cor in CORES_SOLO.items():
            itens_legenda.append(
                f'<span style="color: {cor};">&#9632;</span> '
                f'{escape(categoria)}<br>'
            )

        itens_legenda.append(
            f'<span style="color: {COR_NAO_IDENTIFICADA};">'
            "&#9632;</span> Categoria nao identificada<br>"
        )

        conteudo_legenda = "".join(itens_legenda)

        legenda_solo = f"""
        <details style="
            position: fixed;
            bottom: 35px;
            right: 20px;
            z-index: 9999;
            background: white;
            padding: 10px 12px;
            border: 1px solid #777;
            border-radius: 4px;
            font-size: 13px;
        ">
            <summary>Unidades de solo — IBGE</summary>
            {conteudo_legenda}
        </details>
        """

        mapa.get_root().html.add_child(
            folium.Element(legenda_solo)
        )

        print(f"Solo utilizado: {arquivo_solo}")
        
    
    limite = folium.GeoJson(
        data=dados,
        name="Limite municipal de Chapeco",
        tooltip="Chapeco - IBGE",
        style_function=estilizar_limite_municipal,
    ).add_to(mapa)

    if argumentos.pasta_cenas is not None:
        pasta_cenas = (
            raiz_projeto / argumentos.pasta_cenas
        ).resolve()

        paginas = sorted(pasta_cenas.glob("pagina_*.json"))

        if not paginas:
            raise FileNotFoundError(
                f"Nenhuma pagina encontrada em {pasta_cenas}"
            )

        total_contornos = 0

        for pagina in paginas:
            dados_catalogo = json.loads(
                pagina.read_text(encoding="utf-8")
            )

            total_contornos += adicionar_contornos_cenas(
                mapa,
                dados_catalogo,
                argumentos.data,
            )

        print(f"Contornos de cenas adicionados: {total_contornos}")

    if ndvi_consultado:
        conteudo_popup += "<br><br>" + montar_popup_ndvi(
            valor_ndvi,
            avaliacao_data_ndvi,
        )

    valores_superficie = {}

    if argumentos.elevacao is not None:
        arquivo_elevacao = (
            raiz_projeto / argumentos.elevacao
        ).resolve()

        valores_superficie["elevacao"] = consultar_raster_ponto(
            arquivo_elevacao,
            latitude=ponto_referencia[0],
            longitude=ponto_referencia[1],
        )

    if argumentos.inclinacao is not None:
        arquivo_inclinacao = (
            raiz_projeto / argumentos.inclinacao
        ).resolve()

        valores_superficie["inclinacao"] = consultar_raster_ponto(
            arquivo_inclinacao,
            latitude=ponto_referencia[0],
            longitude=ponto_referencia[1],
        )

    if valores_superficie:
        conteudo_popup += (
            "<br><br>" + montar_popup_superficie(valores_superficie)
        )
        
    folium.Marker(
        location=ponto_referencia,
        tooltip="Consultar observações meteorológicas",
        popup=folium.Popup(
            conteudo_popup,
            max_width=350,
        ),
    ).add_to(mapa)

    fontes = preparar_fontes(
        raiz_projeto,
        ndvi=argumentos.ndvi,
        elevacao=argumentos.elevacao,
        inclinacao=argumentos.inclinacao,
        solo=argumentos.solo,
    )

    configuracao = criar_configuracao(fontes)

    configuracao["data_clima"] = argumentos.data.isoformat()

    folium.LayerControl(collapsed=False).add_to(mapa)
    mapa.fit_bounds(limite.get_bounds())

    pasta_mapas = raiz_projeto / "data" / "maps"
    pasta_mapas.mkdir(parents=True, exist_ok=True)

    arquivo_mapa = pasta_mapas / "chapeco.html"


    arquivo_configuracao = (
        raiz_projeto / "data" / "configuracao" / "mapa_atual.json"
    )

    salvar_mapa_com_configuracao(
        mapa,
        configuracao,
        arquivo_mapa,
        arquivo_configuracao,
    )

    print(f"Configuração salva em: {arquivo_configuracao}")

    print(f"Limite utilizado: {arquivo_raw}")
    print(f"Mapa salvo em: {arquivo_mapa}")