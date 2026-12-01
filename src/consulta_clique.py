from branca.element import MacroElement, Template


class ConsultaPorClique(MacroElement):
    _template = Template("""
        {% macro script(this, kwargs) %}
        const mapaConsulta = {{ this._parent.get_name() }};
        let marcadorConsulta = null;

        mapaConsulta.on("click", async function (evento) {
            const latitude = evento.latlng.lat;
            const longitude = evento.latlng.lng;

            if (marcadorConsulta !== null) {
                mapaConsulta.removeLayer(marcadorConsulta);
            }

            marcadorConsulta = L.marker([latitude, longitude])
                .addTo(mapaConsulta)
                .bindPopup("Consultando ponto...", { minWidth: 220 })
                .openPopup();

            const marcadorDesteClique = marcadorConsulta;

            const parametros = new URLSearchParams({
                latitude: latitude,
                longitude: longitude,
                id_mapa: {{ this.id_mapa | tojson }}
            });

            try {
                const resposta = await fetch(
                    "/api/ponto?" + parametros.toString()
                );

                if (resposta.status === 409) {
                    throw new Error("configuracao_diferente");
                }

                if (!resposta.ok) {
                    throw new Error("Falha na consulta");
                }

                const dados = await resposta.json();

                if (marcadorDesteClique !== marcadorConsulta) {
                    return;
                }

                const conteudo = document.createElement("div");
                conteudo.style.whiteSpace = "pre-line";

                const textoNdvi = dados.ndvi === null
                    ? "Indisponível neste ponto"
                    : dados.ndvi.toFixed(4);

                const textoElevacao = dados.elevacao === null
                    ? "Indisponível neste ponto"
                    : dados.elevacao.toFixed(2) + " m";

                const textoInclinacao = dados.inclinacao === null
                    ? "Indisponível neste ponto"
                    : dados.inclinacao.toFixed(2) + " graus";

                let linhasSolo;

                if (dados.solo === null) {
                    linhasSolo = ["Solo: arquivo não informado"];
                } else if (dados.solo.length === 0) {
                    linhasSolo = ["Solo: nenhuma unidade encontrada"];
                } else {
                    linhasSolo = dados.solo.map(function (unidade) {
                        return "Solo: " + unidade.categoria + " — " + unidade.legenda;
                    });
                }

                let linhasClima;
                if (dados.clima_indisponivel) {
                    linhasClima = ["Clima: consulta indisponível"];
                } else if (dados.clima.length === 0) {
                    linhasClima = ["Clima: sem observações para as coordenadas exatas"];
                } else {
                    const nomes = {
                        T2M: "Temperatura do ar",
                        RH2M: "Umidade relativa do ar",
                        PRECTOTCORR: "Precipitação"
                    };
                    linhasClima = dados.clima.map(function (observacao) {
                        const nome = nomes[observacao.variavel] || observacao.variavel;
                        const valor = observacao.valor === null
                            ? "Sem medição"
                            : observacao.valor.toFixed(2) + " " + observacao.unidade;
                        return nome + ": " + valor;
                    });
                }

                conteudo.textContent = [
                    "Ponto selecionado",
                    "Latitude: " + dados.latitude.toFixed(4),
                    "Longitude: " + dados.longitude.toFixed(4),
                    "NDVI: " + textoNdvi,
                    "Data informada no NDVI (UTC): " + (dados.data_ndvi || "não informada"),
                    "Elevação: " + textoElevacao,
                    "Inclinação: " + textoInclinacao,
                    ...linhasSolo,
                    "Clima (NASA POWER, UTC): " + dados.data_clima,
                    ...linhasClima
                ].join(String.fromCharCode(10));

                marcadorConsulta.setPopupContent(conteudo);

            } catch (erro) {

                if (marcadorDesteClique !== marcadorConsulta) {
                    return;
                }

                if (erro.message === "configuracao_diferente") {
                    marcadorConsulta.setPopupContent(
                        "O mapa e o servidor estão em versões diferentes. " +
                        "Reinicie o servidor e atualize a página."
                    );
                } else {
                    marcadorConsulta.setPopupContent(
                        "Não foi possível consultar o ponto."
                    );
                }
            }
        });
        {% endmacro %}
    """)

    def __init__(self, id_mapa):
        super().__init__()
        self._name = "ConsultaPorClique"
        self.id_mapa = id_mapa
