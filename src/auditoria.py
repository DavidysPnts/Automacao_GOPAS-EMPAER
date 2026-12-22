from src.extrator_pdf import preencher_coordenadas_atendimentos
from collections.abc import Callable
from src.config import IDS_CULTURAS_ELEGIVEIS
from src.extracao_substituicao import extrair_dados_substituto
from src.higienizacao import limpar_cpf_cnpj, limpar_id, normalizar_texto, parse_data
from src.validacao_atendimento import (
    auditar_atividade_produtiva,
    auditar_campos_obrigatorios,
    auditar_campos_sim_nao,
    auditar_evidencias,
    eh_metodo_sefaz,
)
from src.validacao_geolocalizacao import auditar_geolocalizacao
from src.validacao_uc import validar_uc

METODO_ACESSOU_PROPRIEDADE = "acessou a propriedade (sefaz)"
MSG_ATENDIMENTO_NAO_ENCONTRADO = "Nenhum atendimento (SEFAZ) encontrado para esta UC"
MSG_COORDENADA_DUPLICADA = "Coordenada de atendimento duplicada entre beneficiários distintos"

def _consolidar_observacao(obs_original: str | None, erros: list[str]) -> str:
    """Preserva a observação original do atendimento e concatena os erros encontrados."""
    partes = []
    if obs_original and str(obs_original).strip():
        partes.append(str(obs_original).strip())
    if erros:
        partes.append(" | ".join(erros))
    return " - ".join(partes)

def auditar_registro(
    linha_planilha: dict,
    dados_uf: dict,
    dados_beneficiario: dict,
    atendimentos: list[dict],
    culturas_validas: set[str] = IDS_CULTURAS_ELEGIVEIS,
) -> dict:
    """
    Executa a esteira completa de auditoria para uma linha da planilha SEFAZ.
    Retorna o dicionário atualizado com os campos preenchidos e metadados de controle.
    """
    resultado = dict(linha_planilha)
    erros = []

    # 1. Aba Unidade Familiar
    tem_uf = bool(dados_uf.get("existe"))
    resultado["CADASTRO UNIDADE FAMILIAR"] = 1 if tem_uf else 0
    resultado["EXTENSIONISTA"] = dados_uf.get("extensionista", "")
    resultado["_tem_uf"] = tem_uf
    resultado["_pintar_uf_azul"] = False

    # 2. Filtra atendimentos (SEFAZ) compatíveis com a UC da linha
    uc_planilha = linha_planilha.get("UC DO CLIENTE")
    atendimento_alvo = None

    for atend in atendimentos:
        if eh_metodo_sefaz(atend.get("metodo", "")) and validar_uc(uc_planilha, atend.get("codigo_cliente", "")):
            atendimento_alvo = atend
            break

    if not atendimento_alvo:
        erros.append(MSG_ATENDIMENTO_NAO_ENCONTRADO)
        resultado["ATENDIMENTO"] = resultado.get("ATENDIMENTO", "")
        resultado["OBSERVAÇÃO"] = _consolidar_observacao(None, erros)
        resultado["MOTIVO_QUARENTENA"] = " | ".join(erros)
        resultado["aprovado"] = False
        return resultado

    # 3. Preenche dados do atendimento encontrado
    resultado["ATENDIMENTO"] = limpar_id(atendimento_alvo.get("codigo_atendimento"))
    resultado["_coord_atendimento"] = atendimento_alvo.get("coordenadas")
    data_atend = parse_data(atendimento_alvo.get("data_atendimento"))
    if data_atend:
        resultado["_mes_atendimento"] = f"{data_atend.year}-{data_atend.month:02d}"

    # 4. Executa validações de conformidade em cascata
    erros.extend(auditar_campos_obrigatorios(atendimento_alvo))
    erros.extend(auditar_campos_sim_nao(atendimento_alvo))
    erros.extend(auditar_atividade_produtiva(atendimento_alvo, culturas_validas))
    erros.extend(auditar_evidencias(atendimento_alvo))
    erros.extend(
        auditar_geolocalizacao(
            coord_propriedade=dados_beneficiario.get("coordenadas"),
            coord_atendimento=atendimento_alvo.get("coordenadas"),
        )
    )

    # 5. Justificativa automática quando não há UF e o extensionista deixou observação vazia
    obs_bruta = atendimento_alvo.get("observacao")
    obs_limpa = str(obs_bruta).strip() if obs_bruta is not None else ""
    if not tem_uf and not obs_limpa and normalizar_texto(atendimento_alvo.get("metodo", "")) == METODO_ACESSOU_PROPRIEDADE:
        obs_limpa = "Falta UF."

    # 6. Consolida observação e define roteamento
    resultado["_obs_base"] = obs_limpa
    resultado["_erros"] = list(erros)
    resultado["OBSERVAÇÃO"] = _consolidar_observacao(obs_limpa, erros)
    resultado["MOTIVO_QUARENTENA"] = " | ".join(erros)
    resultado["aprovado"] = len(erros) == 0

    return resultado

def gerar_registro_substituto(
    linha_titular: dict,
    dados_substituto_extraidos: dict,
    dados_uf_substituto: dict,
    dados_beneficiario_substituto: dict,
    atendimentos_substituto: list[dict],
    culturas_validas: set[str] = IDS_CULTURAS_ELEGIVEIS,
) -> dict | None:
    """
    Cria e audita a linha do substituto quando há atendimento (SEFAZ) registrado
    para o CPF extraído na MESMA UC do titular falecido.
    Caso o atendimento do substituto seja em outra UC (ou inexistente), retorna None.
    """
    cpf_substituto = limpar_cpf_cnpj(dados_substituto_extraidos.get("cpf"))
    if not cpf_substituto:
        return None

    uc_titular = linha_titular.get("UC DO CLIENTE")
    tem_atendimento_mesma_uc = any(
        eh_metodo_sefaz(atend.get("metodo", "")) and validar_uc(uc_titular, atend.get("codigo_cliente", ""))
        for atend in atendimentos_substituto
    )
    if not tem_atendimento_mesma_uc:
        return None

    nome_substituto = (
        dados_substituto_extraidos.get("nome")
        or str(dados_beneficiario_substituto.get("nome", "")).strip().upper()
    )

    linha_base_substituto = {
        "UC DO CLIENTE": uc_titular,
        "NOME/RAZÃO SOCIAL": nome_substituto,
        "TIPO PESSOA": "FÍSICA",
        "CPF/CNPJ": cpf_substituto,
        "REGIONAL": linha_titular.get("REGIONAL", ""),
        "MUNICÍPIO": linha_titular.get("MUNICÍPIO", ""),
    }

    registro_substituto = auditar_registro(
        linha_planilha=linha_base_substituto,
        dados_uf=dados_uf_substituto,
        dados_beneficiario=dados_beneficiario_substituto,
        atendimentos=atendimentos_substituto,
        culturas_validas=culturas_validas,
    )
    registro_substituto["_eh_substituto"] = True
    return registro_substituto

def processar_lote_auditoria(
    itens_lote: list[dict],
    consultar_substituto_fn: Callable[[str], tuple[dict, dict, list[dict]] | None] | None = None,
    culturas_validas: set[str] = IDS_CULTURAS_ELEGIVEIS,
    mapa_coords: dict[str, tuple[float, float]] | None = None,
) -> list[dict]:
    """
    Executa a auditoria em lote:
    1. Audita cada linha original;
    2. Se a observação indicar falecimento/substituição e o substituto possuir atendimento
       na mesma UC, insere a linha auditada do substituto logo abaixo do titular;
    3. Aplica a regra de deduplicação de Unidade Familiar no lote expandido;
    4. Detecta coordenadas de atendimento repetidas entre beneficiários (CPFs) distintos.
    """
    registros_expandidos: list[dict] = []

    for item in itens_lote:
        linha = item["linha_planilha"]
        atendimentos_titular = item.get("atendimentos", [])
        if mapa_coords:
            preencher_coordenadas_atendimentos(atendimentos_titular, mapa_coords)

        registro_titular = auditar_registro(
            linha_planilha=linha,
            dados_uf=item.get("dados_uf", {}),
            dados_beneficiario=item.get("dados_beneficiario", {}),
            atendimentos=atendimentos_titular,
            culturas_validas=culturas_validas,
        )
        registros_expandidos.append(registro_titular)

        if consultar_substituto_fn is None:
            continue

        dados_sub = extrair_dados_substituto(
            observacao=registro_titular.get("OBSERVAÇÃO", ""),
            cpf_titular=linha.get("CPF/CNPJ", ""),
        )
        if not dados_sub:
            continue

        contexto_sub = consultar_substituto_fn(dados_sub["cpf"])
        if not contexto_sub:
            continue

        dados_uf_sub, dados_benef_sub, atendimentos_sub = contexto_sub
        if mapa_coords:
            preencher_coordenadas_atendimentos(atendimentos_sub, mapa_coords)

        registro_sub = gerar_registro_substituto(
            linha_titular=registro_titular,
            dados_substituto_extraidos=dados_sub,
            dados_uf_substituto=dados_uf_sub,
            dados_beneficiario_substituto=dados_benef_sub,
            atendimentos_substituto=atendimentos_sub,
            culturas_validas=culturas_validas,
        )
        if registro_sub is not None:
            registros_expandidos.append(registro_sub)

    registros_com_uf = aplicar_regra_duplicidade_uf(registros_expandidos)
    return aplicar_regra_coordenadas_duplicadas(registros_com_uf)

def aplicar_regra_duplicidade_uf(registros_auditados: list[dict]) -> list[dict]:
    """
    Percorre o lote em ordem: se o mesmo CPF/CNPJ aparecer mais de uma vez e tiver UF,
    mantém CADASTRO UNIDADE FAMILIAR = 1 apenas na primeira ocorrência e marca as demais com 0
    e '_pintar_uf_azul = True'. Beneficiários sem UF mantêm 0 sem pintura azul.
    """
    cpfs_com_uf_vistos: set[str] = set()
    saida: list[dict] = []

    for reg in registros_auditados:
        item = dict(reg)
        cpf = limpar_cpf_cnpj(item.get("CPF/CNPJ"))
        tem_uf = bool(item.get("_tem_uf", item.get("CADASTRO UNIDADE FAMILIAR") == 1))

        if tem_uf and cpf:
            if cpf in cpfs_com_uf_vistos:
                item["CADASTRO UNIDADE FAMILIAR"] = 0
                item["_pintar_uf_azul"] = True
            else:
                cpfs_com_uf_vistos.add(cpf)
                item["CADASTRO UNIDADE FAMILIAR"] = 1
                item["_pintar_uf_azul"] = False
        else:
            item["CADASTRO UNIDADE FAMILIAR"] = 0
            item["_pintar_uf_azul"] = False

        saida.append(item)

    return saida

def aplicar_regra_coordenadas_duplicadas(registros_auditados: list[dict]) -> list[dict]:
    """
    Identifica coordenadas de atendimento idênticas (arredondadas a 5 casas decimais, ~1m)
    registradas para CPFs/CNPJs distintos no mesmo lote e sinaliza inconsistência em todos os envolvidos.
    """
    cpfs_por_coord: dict[tuple[float, float], set[str]] = {}

    for reg in registros_auditados:
        coord = reg.get("_coord_atendimento")
        cpf = limpar_cpf_cnpj(reg.get("CPF/CNPJ"))
        if coord and len(coord) == 2 and coord[0] is not None and coord[1] is not None and cpf:
            chave_coord = (round(float(coord[0]), 5), round(float(coord[1]), 5))
            cpfs_por_coord.setdefault(chave_coord, set()).add(cpf)

    coords_duplicadas = {
        chave for chave, cpfs in cpfs_por_coord.items() if len(cpfs) > 1
    }

    if not coords_duplicadas:
        return [dict(reg) for reg in registros_auditados]

    saida: list[dict] = []
    for reg in registros_auditados:
        item = dict(reg)
        coord = item.get("_coord_atendimento")
        if coord and len(coord) == 2 and coord[0] is not None and coord[1] is not None:
            chave_coord = (round(float(coord[0]), 5), round(float(coord[1]), 5))
            if chave_coord in coords_duplicadas:
                erros = list(item.get("_erros", []))
                if MSG_COORDENADA_DUPLICADA not in erros:
                    erros.append(MSG_COORDENADA_DUPLICADA)
                item["_erros"] = erros
                item["OBSERVAÇÃO"] = _consolidar_observacao(item.get("_obs_base"), erros)
                item["MOTIVO_QUARENTENA"] = " | ".join(erros)
                item["aprovado"] = False
        saida.append(item)

    return saida