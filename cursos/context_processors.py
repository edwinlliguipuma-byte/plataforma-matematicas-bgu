def nee_estudiantes_context(request):
    try:
        path = getattr(request, "path", "") or ""
        if "generar" not in path and "modulo" not in path and "ia" not in path:
            return {}
        from cursos.views import _lista_estudiantes_ordenada_nee
        return {"estudiantes_nee_lista": _lista_estudiantes_ordenada_nee()}
    except Exception:
        return {}
