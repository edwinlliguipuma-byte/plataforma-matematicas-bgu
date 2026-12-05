from django.db import migrations

def forwards_func(apps, schema_editor):
    from cursos.retirados_helper import aplicar_congelamiento_retirados
    aplicar_congelamiento_retirados(verbose=False, forzar=True)

class Migration(migrations.Migration):
    dependencies = [("cursos", "0020_modulointeractivo_estudiante_nee_and_more")]
    operations = [
        migrations.RunPython(forwards_func, migrations.RunPython.noop),
    ]
