from django.db import migrations


def restaurar_tercer_trimestre(apps, schema_editor):
    for model_name in ("Tarea", "RegistroAsistencia", "RegistroPizarra", "ModuloInteractivo"):
        try:
            Model = apps.get_model("cursos", model_name)
            if any(f.name == "trimestre" for f in Model._meta.fields):
                Model.objects.exclude(trimestre="III").update(trimestre="III")
        except Exception:
            pass

    try:
        Evaluacion = apps.get_model("cursos", "Evaluacion")
        if any(f.name == "trimestre" for f in Evaluacion._meta.fields):
            (
                Evaluacion.objects
                .exclude(titulo__startswith="[Nota Manual T1]")
                .exclude(titulo__startswith="[Nota Manual T2]")
                .exclude(trimestre="III")
                .update(trimestre="III")
            )
    except Exception:
        pass

    try:
        ConfiguracionAcademica = apps.get_model("cursos", "ConfiguracionAcademica")
        for cfg in ConfiguracionAcademica.objects.all():
            cfg.trimestre_activo = "III"
            cfg.save(update_fields=["trimestre_activo"])
    except Exception:
        pass


class Migration(migrations.Migration):

    dependencies = [
        ("cursos", "0028_configuracionacademica_evaluacion_trimestre_and_more"),
    ]

    operations = [
        migrations.RunPython(restaurar_tercer_trimestre, migrations.RunPython.noop),
    ]
