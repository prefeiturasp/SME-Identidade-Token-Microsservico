"""Move o catálogo sem recriar ou apagar seus registros."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("perfil", "0004_catalogo_permissoes_legado")]

    operations = [
        migrations.RemoveConstraint(
            model_name="codigopermissaolegado",
            name="codigo_permissao_legado_unico",
        ),
        migrations.AddConstraint(
            model_name="codigopermissaolegado",
            constraint=models.UniqueConstraint(
                fields=("sistema_id", "codigo"),
                name="codigo_permissao_sgp_unico",
            ),
        ),
        migrations.AlterModelTable(
            name="codigopermissaolegado",
            table="autorizacao_sgp_codigopermissaosgp",
        ),
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.DeleteModel(name="CodigoPermissaoLegado"),
            ],
        ),
    ]
