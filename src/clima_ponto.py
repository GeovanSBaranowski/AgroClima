from consultar_clima import consultar_observacoes


def consultar_clima_ponto(conexao, data_clima, latitude, longitude):
    registros = consultar_observacoes(
        conexao,
        data_observacao=data_clima,
        latitude=latitude,
        longitude=longitude,
    )

    observacoes = []

    for registro in registros:
        observacoes.append({
            "variavel": registro["variavel"],
            "valor": registro["valor"],
            "unidade": registro["unidade"],
            "fonte": registro["fonte"],
            "referencia_temporal": registro["referencia_temporal"],
        })

    return observacoes