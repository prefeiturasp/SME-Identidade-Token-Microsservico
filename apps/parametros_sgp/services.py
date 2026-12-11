"""Sincronização dos parâmetros de APOIO para o SGP."""

from typing import Any

from django.db import transaction

from apps.parametros_sgp.models import ParametroSGP


@transaction.atomic
def sincronizar_parametros_sgp(
    parametros: list[dict[str, Any]],
) -> dict[str, int]:
    """Reconcilia o snapshot completo de parâmetros de APOIO.

    Args:
        parametros: Lista validada de nomes e valores de APOIO.

    Returns:
        Totais de parâmetros processados, criados, atualizados e removidos.

    Raises:
        django.db.DatabaseError: Se a sincronização dos parâmetros falhar.
    """
    nomes = [item["nome"] for item in parametros]
    existentes = set(
        ParametroSGP.objects.filter(nome__in=nomes).values_list(
            "nome", flat=True
        )
    )
    criados = sum(item["nome"] not in existentes for item in parametros)
    ParametroSGP.objects.bulk_create(
        [ParametroSGP(**item) for item in parametros],
        batch_size=500,
        update_conflicts=True,
        update_fields=["valor", "atualizado_em"],
        unique_fields=["nome"],
    )
    ausentes = ParametroSGP.objects.exclude(
        nome__in=[item["nome"] for item in parametros]
    )
    removidos = ausentes.count()
    ausentes.delete()
    return {
        "processados": len(parametros),
        "criados": criados,
        "atualizados": len(parametros) - criados,
        "removidos": removidos,
    }
