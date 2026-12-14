import json
import math
from functools import lru_cache
from pathlib import Path
from src.config import (
    CAMINHO_ESCRITORIOS_JSON,
    PB_LAT_MAX,
    PB_LAT_MIN,
    PB_LON_MAX,
    PB_LON_MIN,
    RAIO_ESCRITORIO_METROS,
    RAIO_TOLERANCIA_METROS,
)

def calcular_distancia_metros(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calcula a distância geodésica em metros entre dois pontos (fórmula de Haversine)."""
    # Raio médio da Terra em metros (6.371 km)
    raio_terra_m = 6_371_000.0

    # Converte as latitudes de graus decimais para radianos (exigido por math.sin e math.cos)
    phi1, phi2 = math.radians(lat1), math.radians(lat2)

    # Calcula a variação (delta) de latitude e longitude entre os dois pontos em radianos
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    # Equação de Haversine: calcula o quadrado da metade do comprimento da corda entre os pontos na esfera
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )

    # Converte o valor 'a' no ângulo central (via arco-tangente) e multiplica pelo raio da Terra para obter metros
    return 2 * raio_terra_m * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def coordenada_dentro_paraiba(coord: tuple[float, float] | None) -> bool:
    """Verifica se a coordenada (latitude, longitude) está dentro do bounding box da Paraíba."""
    if not coord or len(coord) != 2:
        return False
    lat, lon = coord[0], coord[1]
    if lat is None or lon is None:
        return False
    return (PB_LAT_MIN <= lat <= PB_LAT_MAX) and (PB_LON_MIN <= lon <= PB_LON_MAX)

@lru_cache(maxsize=1)
def carregar_escritorios_empaer(
    caminho: str | Path = CAMINHO_ESCRITORIOS_JSON,
) -> tuple[dict, ...]:
    """Carrega e mantém em cache os escritórios e regionais com coordenadas válidas."""
    arquivo = Path(caminho)
    if not arquivo.exists():
        return ()

    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    validos = [
        item for item in dados
        if item.get("latitude") is not None and item.get("longitude") is not None
    ]
    return tuple(validos)

def verificar_proximidade_escritorio(
    coord: tuple[float, float] | None,
    escritorios: tuple[dict, ...] | list[dict] | None = None,
    raio_escritorio: float = RAIO_ESCRITORIO_METROS,
) -> dict | None:
    """
    Retorna o escritório/regional mais próximo se a coordenada estiver dentro
    do raio_escritorio (em metros); caso contrário, retorna None.
    """
    if not coord:
        return None

    lista_escritorios = (
        carregar_escritorios_empaer() if escritorios is None else escritorios
    )

    mais_proximo: dict | None = None
    menor_distancia = float("inf")

    for esc in lista_escritorios:
        lat_esc = esc.get("latitude")
        lon_esc = esc.get("longitude")
        if lat_esc is None or lon_esc is None:
            continue

        dist = calcular_distancia_metros(coord[0], coord[1], lat_esc, lon_esc)
        if dist <= raio_escritorio and dist < menor_distancia:
            menor_distancia = dist
            mais_proximo = {**esc, "distancia_metros": dist}

    return mais_proximo

def auditar_geolocalizacao(
    coord_propriedade: tuple[float, float] | None,
    coord_atendimento: tuple[float, float] | None,
    raio_tolerancia: float = RAIO_TOLERANCIA_METROS,
    raio_escritorio: float = RAIO_ESCRITORIO_METROS,
    escritorios: tuple[dict, ...] | list[dict] | None = None,
) -> list[str]:
    """
    Valida a geolocalização da propriedade e do atendimento:
    1. Exige que o atendimento possua coordenadas válidas dentro do território da Paraíba.
    2. Caso haja propriedade cadastrada, valida se sua coordenada está dentro da Paraíba.
    3. Verifica se o atendimento ou a propriedade coincidem com um escritório/regional da EMPAER.
    4. Caso o beneficiário possua propriedade cadastrada, verifica se o atendimento ocorreu
       dentro do raio de tolerância da propriedade.
    """
    inconsistencias: list[str] = []

    if not coord_atendimento:
        inconsistencias.append("Atendimento registrado sem coordenadas geográficas")
        atendimento_valido = False
    elif not coordenada_dentro_paraiba(coord_atendimento):
        inconsistencias.append(
            f"Coordenada do atendimento fora dos limites geográficos da Paraíba "
            f"({coord_atendimento[0]}, {coord_atendimento[1]})"
        )
        atendimento_valido = False
    else:
        atendimento_valido = True

    if coord_propriedade and not coordenada_dentro_paraiba(coord_propriedade):
        inconsistencias.append(
            f"Coordenada da propriedade fora dos limites geográficos da Paraíba "
            f"({coord_propriedade[0]}, {coord_propriedade[1]})"
        )
        propriedade_valida = False
    else:
        propriedade_valida = bool(coord_propriedade)

    if atendimento_valido:
        esc_atendimento = verificar_proximidade_escritorio(
            coord_atendimento, escritorios=escritorios, raio_escritorio=raio_escritorio
        )
        if esc_atendimento:
            rotulo_tipo = "Regional" if esc_atendimento.get("tipo") == "regional" else "Escritório"
            inconsistencias.append(
                f"Atendimento registrado próximo a unidade da EMPAER "
                f"({rotulo_tipo} {esc_atendimento['nome_escritorio']}: "
                f"{esc_atendimento['distancia_metros']:.0f}m, limite: {raio_escritorio:.0f}m)"
            )

    if propriedade_valida:
        esc_propriedade = verificar_proximidade_escritorio(
            coord_propriedade, escritorios=escritorios, raio_escritorio=raio_escritorio
        )
        if esc_propriedade:
            rotulo_tipo = "Regional" if esc_propriedade.get("tipo") == "regional" else "Escritório"
            inconsistencias.append(
                f"Propriedade cadastrada próxima a unidade da EMPAER "
                f"({rotulo_tipo} {esc_propriedade['nome_escritorio']}: "
                f"{esc_propriedade['distancia_metros']:.0f}m, limite: {raio_escritorio:.0f}m)"
            )

    if not propriedade_valida or not atendimento_valido:
        return inconsistencias

    distancia = calcular_distancia_metros(
        coord_propriedade[0], coord_propriedade[1],
        coord_atendimento[0], coord_atendimento[1],
    )

    if distancia > raio_tolerancia:
        inconsistencias.append(
            f"Divergência de geolocalização: {distancia:.0f}m da propriedade "
            f"(limite: {raio_tolerancia:.0f}m)"
        )

    return inconsistencias