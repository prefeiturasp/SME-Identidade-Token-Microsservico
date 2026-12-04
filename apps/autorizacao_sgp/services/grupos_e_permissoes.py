"""Serviços de grupos e permissões SGP."""

from typing import Any

from apps.autorizacao_sgp.models import CodigoPermissaoSGP


def traduzir_permissoes_sgp(acessos: list[dict[str, Any]]) -> list[int]:
    """Relaciona os acessos normalizados aos códigos do catálogo local.

    Args:
        acessos: Pares de módulo e ação consultados pelo Gateway.

    Returns:
        Códigos únicos e ordenados. Pares sem correspondência são ignorados.
    """
    pares = {(item["modulo_id"], item["acao"]) for item in acessos}
    registros = CodigoPermissaoSGP.objects.filter(
        sistema_id=1000, modulo_id__in={modulo for modulo, _ in pares}
    )
    return sorted(
        {
            item.codigo
            for item in registros
            if (item.modulo_id, item.acao) in pares
        }
    )
