from src.validacao_geolocalizacao import auditar_geolocalizacao, calcular_distancia_metros


def test_calcular_distancia_metros():
    # Mesmo ponto -> 0 metros
    assert calcular_distancia_metros(-7.1195, -34.8450, -7.1195, -34.8450) == 0.0

    # Deslocamento aproximado de ~111m no equador/latitude
    dist = calcular_distancia_metros(-7.1195, -34.8450, -7.1205, -34.8450)
    assert 100 < dist < 120


def test_auditar_geolocalizacao():
    # Sem propriedade cadastrada -> ignora regra
    assert auditar_geolocalizacao(None, None) == []

    # Com propriedade cadastrada, mas atendimento sem GPS -> erro
    erros_sem_gps = auditar_geolocalizacao((-7.1195, -34.8450), None)
    assert len(erros_sem_gps) == 1
    assert "sem coordenadas" in erros_sem_gps[0]

    # Dentro do raio padrão de 1000m -> aprovado
    assert auditar_geolocalizacao((-7.1195, -34.8450), (-7.1200, -34.8452), raio_tolerancia=1000.0) == []

    # Fora do raio de tolerância -> erro
    erros_fora_raio = auditar_geolocalizacao((-7.1195, -34.8450), (-7.1500, -34.8450), raio_tolerancia=1000.0)
    assert len(erros_fora_raio) == 1
    assert "Divergência de geolocalização" in erros_fora_raio[0]