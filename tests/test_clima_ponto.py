from datetime import date

import clima_ponto


def test_consulta_e_formata_observacoes(monkeypatch):
    data = date(2024, 2, 1)
    conexao = object()
    parametros_recebidos = {}

    def consulta_falsa(conexao_recebida, **parametros):
        parametros_recebidos["conexao"] = conexao_recebida
        parametros_recebidos.update(parametros)

        return [{
            "data_observacao": data,
            "variavel": "T2M",
            "valor": 24.39,
            "unidade": "C",
            "fonte": "NASA_POWER",
            "referencia_temporal": "UTC",
        }]

    monkeypatch.setattr(
        clima_ponto,
        "consultar_observacoes",
        consulta_falsa,
    )

    resultado = clima_ponto.consultar_clima_ponto(
        conexao,
        data_clima=data,
        latitude=-27.1,
        longitude=-52.62,
    )

    assert parametros_recebidos == {
        "conexao": conexao,
        "data_observacao": data,
        "latitude": -27.1,
        "longitude": -52.62,
    }

    assert resultado == [{
        "variavel": "T2M",
        "valor": 24.39,
        "unidade": "C",
        "fonte": "NASA_POWER",
        "referencia_temporal": "UTC",
    }]


def test_retorna_lista_vazia_quando_nao_ha_observacoes(monkeypatch):
    def consulta_falsa(conexao, **parametros):
        return []

    monkeypatch.setattr(
        clima_ponto,
        "consultar_observacoes",
        consulta_falsa,
    )

    resultado = clima_ponto.consultar_clima_ponto(
        object(),
        data_clima=date(2024, 2, 1),
        latitude=-27.15,
        longitude=-52.65,
    )

    assert resultado == []