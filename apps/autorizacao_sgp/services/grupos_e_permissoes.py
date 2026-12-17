"""Serviços de grupos e permissões SGP."""

from typing import Any

from apps.autorizacao_sgp.models import CodigoPermissaoSGP

_MODULOS_SONDAGEM = frozenset({16, 17})
_ACOES_LEGADAS = {"consultar": 1, "inserir": 2, "excluir": 3, "alterar": 4}


def _atributo_recurso(recurso: dict[str, Any], nome: str) -> str:
    """Obtém um identificador de origem sem aceitar valores ambíguos.

    Args:
        recurso: Identificador e atributos do recurso.
        nome: Nome do atributo de origem.

    Returns:
        Valor único do atributo.

    Raises:
        ValueError: Se o atributo estiver ausente ou tiver vários valores.
    """
    valores = recurso["atributos"].get(nome, [])
    if not isinstance(valores, list) or len(valores) != 1:
        raise ValueError("Recurso sem atributo de origem único.")
    return str(valores[0])


def _pares_recurso(acesso: dict[str, Any]) -> set[tuple[int, int]]:
    """Relaciona atributos do recurso e nomes de ações ao contrato SGP.

    Args:
        acesso: Recurso e ações concedidas pelo provedor de autorização.

    Returns:
        Módulos e ações numéricas, ou conjunto vazio para módulos filhos.

    Raises:
        ValueError: Se o sistema, os atributos ou as ações forem inválidos.
    """
    recurso = acesso["recurso"]
    if _atributo_recurso(recurso, "coresso_sis_id") != "1000":
        raise ValueError("Recurso não pertence ao sistema SGP.")
    if _atributo_recurso(recurso, "modulo_raiz") != "true":
        return set()
    try:
        modulo = int(_atributo_recurso(recurso, "coresso_mod_id"))
        return {(modulo, _ACOES_LEGADAS[acao]) for acao in acesso["acoes"]}
    except (KeyError, TypeError, ValueError) as erro:
        raise ValueError(
            "Recurso ou ação sem equivalência SGP válida."
        ) from erro


def _traduzir_acessos(
    acessos: list[dict[str, Any]],
    modulos: frozenset[int] | None = None,
    *,
    exigir_acessos: bool = False,
) -> list[int]:
    """Aplica as equivalências e consulta os códigos do catálogo.

    Args:
        acessos: Concessões por recurso ou acessos numéricos.
        modulos: Módulos elegíveis. None permite todos os
            módulos raiz.
        exigir_acessos: Indica se deve existir pelo menos
            um par de módulo e ação elegível.

    Returns:
        Códigos legados únicos e ordenados.

    Raises:
        ValueError: Se não for possível aplicar as equivalências
            ou se não houver acessos elegíveis quando exigidos.
    """
    pares: set[tuple[int, int]] = set()

    for acesso in acessos:
        if "recurso" in acesso:
            pares.update(_pares_recurso(acesso))
        else:
            pares.add((acesso["modulo_id"], acesso["acao"]))

    if modulos is not None:
        pares = {par for par in pares if par[0] in modulos}

    if exigir_acessos and not pares:
        raise ValueError("Perfil sem acessos elegíveis.")

    registros = CodigoPermissaoSGP.objects.filter(
        sistema_id=1000,
        modulo_id__in={modulo for modulo, _ in pares},
    )

    return sorted(
        {
            item.codigo
            for item in registros
            if (item.modulo_id, item.acao) in pares
        }
    )


def traduzir_permissoes_sondagem(acessos: list[dict[str, Any]]) -> list[int]:
    """Traduz os acessos concedidos às telas e relatórios do Sondagem.

    Args:
        acessos: Recursos, atributos de origem e nomes das ações concedidas
            pelo provedor de autorização. Também aceita módulo e ação
            numéricos para compatibilidade com consumidores existentes.

    Returns:
        Códigos legados únicos e ordenados dos módulos 16 (telas) e 17
        (relatórios). Retorna lista vazia quando não há correspondências.

    Raises:
        ValueError: Se um recurso ou ação não permitir equivalência válida.
    """
    return _traduzir_acessos(acessos, _MODULOS_SONDAGEM)


def traduzir_permissoes_sgp(
    acessos: list[dict[str, Any]],
    *,
    exigir_acessos: bool = False,
) -> list[int]:
    """Traduz os acessos para os códigos legados do SGP.

    Relaciona os recursos aos módulos do sistema 1000 e
    converte as ações consultar, inserir, excluir e alterar
    para os valores legados 1, 2, 3 e 4.

    Considera somente módulos raiz no formato de recursos.

    Args:
        acessos: Recursos, atributos de origem e nomes das
            ações concedidas pelo provedor de autorização.
            Também aceita módulo e ação numéricos.
        exigir_acessos: Indica se deve existir pelo menos
            um acesso elegível antes da consulta ao catálogo.

    Returns:
        Códigos legados únicos e ordenados. Permissões
        sem correspondência no catálogo são ignoradas.

    Raises:
        ValueError: Se um recurso ou ação não permitir
            equivalência válida ou se não houver acessos
            elegíveis quando exigidos.
    """
    return _traduzir_acessos(
        acessos,
        exigir_acessos=exigir_acessos,
    )
