"""Serviços de compatibilidade dos códigos de permissão do legado."""

from typing import Any

from django.db import transaction

from apps.perfil.models import CodigoPermissaoLegado


@transaction.atomic
def sincronizar_codigos_permissoes_sgp(
    codigos: list[dict[str, Any]],
) -> dict[str, int]:
    """Substitui somente o catálogo do sistema 1000 enviado pelo ETL.

    Args:
        codigos: Catálogo completo do EOL DB APOIO, sem vínculo com perfis.

    Returns:
        Totais de códigos processados, criados, atualizados e removidos.
    """
    criados = 0
    ids = [item["codigo"] for item in codigos]
    for item in codigos:
        _, novo = CodigoPermissaoLegado.objects.update_or_create(
            sistema_id=1000,
            codigo=item["codigo"],
            defaults={"modulo_id": item["modulo_id"], "acao": item["acao"]},
        )
        criados += int(novo)
    removidos, _ = (
        CodigoPermissaoLegado.objects.filter(sistema_id=1000)
        .exclude(codigo__in=ids)
        .delete()
    )
    return {
        "processados": len(codigos),
        "criados": criados,
        "atualizados": len(codigos) - criados,
        "removidos": removidos,
    }


def traduzir_permissoes_sgp(acessos: list[dict[str, Any]]) -> list[int]:
    """Relaciona os acessos normalizados aos códigos do catálogo local.

    Args:
        acessos: Pares de módulo e ação consultados pelo Gateway.

    Returns:
        Códigos únicos e ordenados. Pares sem correspondência são ignorados.
    """
    pares = {(item["modulo_id"], item["acao"]) for item in acessos}
    registros = CodigoPermissaoLegado.objects.filter(
        sistema_id=1000, modulo_id__in={modulo for modulo, _ in pares}
    )
    return sorted(
        {
            item.codigo
            for item in registros
            if (item.modulo_id, item.acao) in pares
        }
    )
