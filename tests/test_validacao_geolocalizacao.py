from src.validacao_geolocalizacao import (
    auditar_geolocalizacao,
    calcular_distancia_metros,
    carregar_escritorios_empaer,
    coordenada_dentro_paraiba,
    verificar_proximidade_escritorio,
)

ESCRITORIOS_TESTE = [
    {
        "tipo": "escritorio",
        "nome_escritorio": "ESCRITÓRIO LOCAL DE AREIA",
        "regiao": "CAMPINA GRANDE",
        "municipio": "AREIA",
        "latitude": -6.9630,
        "longitude": -35.6980,
    },
    {
        "tipo": "regional",
        "nome_escritorio": "GERÊNCIA REGIONAL DE JOÃO PESSOA",
        "regiao": "JOÃO PESSOA",
        "municipio": "JOÃO PESSOA",
        "latitude": -7.1195,
        "longitude": -34.8450,
    },
]

def test_calcular_distancia_metros():
    # Mesmo ponto -> 0 metros
    assert calcular_distancia_metros(-7.1195, -34.8450, -7.1195, -34.8450) == 0.0

    # Deslocamento aproximado de ~111m na latitude
    dist = calcular_distancia_metros(-7.1195, -34.8450, -7.1205, -34.8450)
    assert 100 < dist < 120

def test_coordenada_dentro_paraiba():
    assert coordenada_dentro_paraiba((-7.1195, -34.8450)) is True
    assert coordenada_dentro_paraiba((-6.8890, -38.5610)) is True
    assert coordenada_dentro_paraiba((0.0, 0.0)) is False
    assert coordenada_dentro_paraiba((7.1195, 34.8450)) is False  # Sinais invertidos
    assert coordenada_dentro_paraiba((-34.8450, -7.1195)) is False  # Lat/lon invertidos
    assert coordenada_dentro_paraiba(None) is False

def test_auditar_geolocalizacao():
    # Atendimento sem coordenadas -> sempre reprova, mesmo sem propriedade
    erros_sem_coord = auditar_geolocalizacao(None, None, escritorios=[])
    assert erros_sem_coord == ["Atendimento registrado sem coordenadas geográficas"]

    # Sem propriedade cadastrada, mas com coordenada válida na Paraíba -> aprovado
    assert auditar_geolocalizacao(None, (-7.1200, -34.8452), escritorios=[]) == []

    # Com propriedade cadastrada, mas atendimento sem GPS -> erro
    erros_sem_gps = auditar_geolocalizacao((-7.1195, -34.8450), None, escritorios=[])
    assert len(erros_sem_gps) == 1
    assert "sem coordenadas" in erros_sem_gps[0]

    # Coordenada fora dos limites da Paraíba -> erro
    erros_fora_pb = auditar_geolocalizacao(None, (0.0, 0.0), escritorios=[])
    assert len(erros_fora_pb) == 1
    assert "fora dos limites geográficos da Paraíba" in erros_fora_pb[0]

    # Dentro do raio padrão de 1000m -> aprovado
    assert (
        auditar_geolocalizacao(
            (-7.1195, -34.8450),
            (-7.1200, -34.8452),
            raio_tolerancia=1000.0,
            escritorios=[],
        )
        == []
    )

    # Fora do raio de tolerância -> erro
    erros_fora_raio = auditar_geolocalizacao(
        (-7.1195, -34.8450),
        (-7.1500, -34.8450),
        raio_tolerancia=1000.0,
        escritorios=[],
    )
    assert len(erros_fora_raio) == 1
    assert "Divergência de geolocalização" in erros_fora_raio[0]

def test_proximidade_escritorio_atendimento():
    # Atendimento registrado a ~33m do escritório local (mesmo sem propriedade cadastrada)
    erros = auditar_geolocalizacao(
        coord_propriedade=None,
        coord_atendimento=(-6.9633, -35.6980),
        raio_escritorio=100.0,
        escritorios=ESCRITORIOS_TESTE,
    )
    assert len(erros) == 1
    assert "Atendimento registrado próximo a unidade da EMPAER" in erros[0]
    assert "Escritório ESCRITÓRIO LOCAL DE AREIA" in erros[0]

def test_proximidade_regional_propriedade():
    # Propriedade cadastrada na mesma coordenada da Gerência Regional e atendimento no campo
    erros = auditar_geolocalizacao(
        coord_propriedade=(-7.1195, -34.8450),
        coord_atendimento=(-7.1500, -34.8450),
        raio_tolerancia=1000.0,
        raio_escritorio=100.0,
        escritorios=ESCRITORIOS_TESTE,
    )
    assert len(erros) == 2
    assert "Propriedade cadastrada próxima a unidade da EMPAER" in erros[0]
    assert "Regional GERÊNCIA REGIONAL DE JOÃO PESSOA" in erros[0]
    assert "Divergência de geolocalização" in erros[1]

def test_fora_raio_escritorio():
    # ~220m de distância do escritório -> fora do raio de 100m -> None
    resultado = verificar_proximidade_escritorio(
        coord=(-6.9650, -35.6980),
        escritorios=ESCRITORIOS_TESTE,
        raio_escritorio=100.0,
    )
    assert resultado is None

def test_carregar_escritorios_empaer_json_real():
    unidades = carregar_escritorios_empaer()
    assert len(unidades) == 178
    assert all("latitude" in u and "longitude" in u for u in unidades)