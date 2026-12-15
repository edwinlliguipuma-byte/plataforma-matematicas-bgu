from django.db import migrations


def limpiar_notas_t1_t2(apps, schema_editor):
    Evaluacion = apps.get_model("cursos", "Evaluacion")
    Evaluacion.objects.filter(titulo__startswith="[Nota Manual T1]").delete()
    Evaluacion.objects.filter(titulo__startswith="[Nota Manual T2]").delete()


class Migration(migrations.Migration):

    dependencies = [
        ("cursos", "0029_restaurar_datos_tercer_trimestre"),
    ]

    operations = [
        migrations.RunPython(limpiar_notas_t1_t2, migrations.RunPython.noop),
    ]
