from src.config import IDS_CULTURAS_ELEGIVEIS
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

METODO_ACESSOU_PROPRIEDADE = "acessou propriedade (sefaz)"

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
    resultado["UNIDADE_FAMILIAR"] = 1 if tem_uf else 0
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
        erros.append("Nenhum atendimento (SEFAZ) encontrado para esta UC")
        resultado["OBSERVAÇÃO"] = _consolidar_observacao(None, erros)
        resultado["MOTIVO_QUARENTENA"] = " | ".join(erros)
        resultado["aprovado"] = False
        return resultado

    # 3. Preenche dados do atendimento encontrado
    resultado["COD_ATENDIMENTO"] = limpar_id(atendimento_alvo.get("codigo_atendimento"))
    data_atend = parse_data(atendimento_alvo.get("data_atendimento"))
    if data_atend:
        resultado[f"MES_{data_atend.month:02d}"] = 1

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
    resultado["OBSERVAÇÃO"] = _consolidar_observacao(atendimento_alvo.get("observacao"), erros)
    resultado["MOTIVO_QUARENTENA"] = " | ".join(erros)
    resultado["aprovado"] = len(erros) == 0

    return resultado

def aplicar_regra_duplicidade_uf(registros_auditados: list[dict]) -> list[dict]:
    """
    Percorre o lote em ordem: se o mesmo CPF/CNPJ aparecer mais de uma vez e tiver UF,
    mantém UNIDADE_FAMILIAR = 1 apenas na primeira ocorrência e marca as demais com 0
    e '_pintar_uf_azul = True'. Beneficiários sem UF mantêm 0 sem pintura azul.
    """
    cpfs_com_uf_vistos: set[str] = set()
    saida: list[dict] = []

    for reg in registros_auditados:
        item = dict(reg)
        cpf = limpar_cpf_cnpj(item.get("CPF/CNPJ"))
        tem_uf = bool(item.get("_tem_uf", item.get("UNIDADE_FAMILIAR") == 1))

        if tem_uf and cpf:
            if cpf in cpfs_com_uf_vistos:
                item["UNIDADE_FAMILIAR"] = 0
                item["_pintar_uf_azul"] = True
            else:
                cpfs_com_uf_vistos.add(cpf)
                item["UNIDADE_FAMILIAR"] = 1
                item["_pintar_uf_azul"] = False
        else:
            item["UNIDADE_FAMILIAR"] = 0
            item["_pintar_uf_azul"] = False

        saida.append(item)

    return saida