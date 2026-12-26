from django.db import migrations


def activar(apps, schema_editor):
    Empresa = apps.get_model('usuarios', 'Empresa')

    Empresa.objects.filter(
        usa_venta_por_caja=True
    ).update(
        usa_presupuestos=True
    )


class Migration(migrations.Migration):

    dependencies = [
        ('usuarios', '0016_empresa_presupuesto_encabezado_and_more'),
    ]

    operations = [
        migrations.RunPython(
            activar,
            migrations.RunPython.noop
        ),
    ]