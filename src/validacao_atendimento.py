import re
from src.config import (
    CAMPOS_OBRIGATORIOS_ATENDIMENTO,
    CAMPOS_OBRIGATORIOS_SIMPLIFICADO,
    CAMPOS_SIM_NAO,
    DATA_CORTE_CONTA_ENERGIA,
    IDS_CULTURAS_ELEGIVEIS,
    METODO_BENEFICIARIO_NAO_ENCONTRADO,
    METODOS_VALIDOS_SEFAZ,
    VALORES_VALIDOS_SIM_NAO
)
from src.higienizacao import limpar_id, normalizar_texto, parse_data

def eh_metodo_sefaz(metodo: str) -> bool:
    """Verifica se o método do atendimento pertence à whitelist (SEFAZ)."""
    return normalizar_texto(metodo) in METODOS_VALIDOS_SEFAZ

def eh_metodo_simplificado(metodo: str) -> bool:
    """Verifica se o atendimento é do tipo simplificado (Beneficiário não encontrado)."""
    return normalizar_texto(metodo) == METODO_BENEFICIARIO_NAO_ENCONTRADO

def auditar_campos_obrigatorios(atendimento: dict) -> list[str]:
    """Verifica se todos os campos exigidos pelo GOPAS conforme o método estão preenchidos."""
    campos_exigidos = (
        CAMPOS_OBRIGATORIOS_SIMPLIFICADO
        if eh_metodo_simplificado(atendimento.get("metodo", ""))
        else CAMPOS_OBRIGATORIOS_ATENDIMENTO
    )

    erros = []
    for campo in campos_exigidos:
        valor = atendimento.get(campo)
        if valor is None or str(valor).strip() == "":
            erros.append(f"Campo obrigatório '{campo}' em branco")
    return erros

def auditar_campos_sim_nao(atendimento: dict) -> list[str]:
    """Verifica se os campos (S/N) contêm apenas variações válidas de Sim ou Não."""
    if eh_metodo_simplificado(atendimento.get("metodo", "")):
        return []

    erros = []
    for campo in CAMPOS_SIM_NAO:
        valor = atendimento.get(campo)
        if valor is None or str(valor).strip() == "":
            continue  # Já capturado pelos campos obrigatórios
        if normalizar_texto(valor) not in VALORES_VALIDOS_SIM_NAO:
            erros.append(f"Valor inválido no campo '{campo}' ({valor}); esperado Sim ou Não")
    return erros

def auditar_atividade_produtiva(atendimento: dict, culturas_validas: set[str] = IDS_CULTURAS_ELEGIVEIS) -> list[str]:
    """
    Valida se a atividade produtiva foi informada e se todos os IDs informados existem na tabela
    de culturas elegíveis (IDS_CULTURAS_ELEGIVEIS). Suporta múltiplos IDs separados por espaço,
    vírgula, barra ou ponto-e-vírgula (ex.: '15 255 210').
    Nota: O valor '0' é preenchido quando o beneficiário não possui atividade produtiva e é válido.
    """
    if eh_metodo_simplificado(atendimento.get("metodo", "")):
        return []

    atividade = atendimento.get("atividade_produtiva")
    if atividade is None or str(atividade).strip() == "":
        return []  # Já capturado pelos campos obrigatórios

    texto_limpo = str(atividade).strip()
    if texto_limpo.endswith(".0"):
        texto_limpo = texto_limpo[:-2]

    ids_encontrados = re.findall(r"\d+", texto_limpo)
    if not ids_encontrados:
        return [f"Atividade produtiva inválida ({atividade})"]

    if ids_encontrados == ["0"]:
        return []

    erros = []
    for raw_id in ids_encontrados:
        id_limpo = limpar_id(raw_id)
        if id_limpo == "0" or id_limpo not in culturas_validas:
            erros.append(f"ID de cultura inexistente ou não elegível ({id_limpo or raw_id})")

    return erros

def auditar_evidencias(atendimento: dict) -> list[str]:
    """
    Valida a quantidade e tipo de anexos conforme a data do atendimento:
    - Antes de 01/02/2026: exige foto do medidor.
    - A partir de 01/02/2026: exige foto do medidor + foto da conta de energia.
    - No atendimento simplificado (Beneficiário não encontrado), não há exigência de fotos.
    """
    if eh_metodo_simplificado(atendimento.get("metodo", "")):
        return []

    erros = []
    data_atend = parse_data(atendimento.get("data_atendimento"))
    tem_foto_medidor = bool(atendimento.get("tem_foto_medidor"))
    tem_foto_conta = bool(atendimento.get("tem_foto_conta"))

    if not tem_foto_medidor:
        erros.append("Ausência da foto do medidor de energia")

    if data_atend and data_atend >= DATA_CORTE_CONTA_ENERGIA:
        if not tem_foto_conta:
            erros.append("Atendimento a partir de fev/2026 sem foto da conta de energia")

    return erros