"""Assume o estado do catálogo cuja tabela foi preservada por perfil."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("perfil", "0005_mover_catalogo_autorizacao_sgp"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.CreateModel(
                    name="CodigoPermissaoSGP",
                    fields=[
                        ("id", models.BigAutoField(
                            auto_created=True, primary_key=True,
                            serialize=False, verbose_name="ID",
                        )),
                        ("sistema_id", models.PositiveIntegerField()),
                        ("codigo", models.IntegerField()),
                        ("modulo_id", models.IntegerField()),
                        ("acao", models.PositiveSmallIntegerField()),
                    ],
                    options={
                        "constraints": [
                            models.UniqueConstraint(
                                fields=("sistema_id", "codigo"),
                                name="codigo_permissao_sgp_unico",
                            ),
                        ],
                    },
                ),
            ],
        ),
    ]
