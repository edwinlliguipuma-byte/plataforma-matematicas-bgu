import re
import unicodedata

_CONGELAMIENTO_EJECUTADO = False

REGLAS_RETIRADOS = [
    ("2", "A", ["SANCHEZ"]),
    ("2", "B", ["MALAN", "MINIGUANO"]),
    ("3", "A", ["RODRIGUEZ", "ULLOA"]),
]

def _norm(s):
    s = unicodedata.normalize("NFD", str(s or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s.upper()).strip()

def _curso_match(nombre_curso, grado, paralelo):
    n = _norm(nombre_curso)
    if grado not in n or "CONT" not in n:
        return False
    tokens = re.split(r"[^A-Z0-9]+", n)
    return paralelo in tokens or n.endswith(paralelo)

def aplicar_congelamiento_retirados(verbose=False, forzar=False):
    global _CONGELAMIENTO_EJECUTADO
    if _CONGELAMIENTO_EJECUTADO and not forzar:
        return []
    try:
        from cursos import models as m
        EstPerfil = getattr(m, "EstudiantePerfil", None)
        if EstPerfil is None:
            return []

        campos_est = {f.name for f in EstPerfil._meta.get_fields()}
        procesados = []

        for est in EstPerfil.objects.select_related("curso").all():
            curso_nom = str(getattr(est, "curso", "") or "")
            nom_est = ""
            for c_nom in ("apellidos_nombres", "nombre_completo", "nombres"):
                if hasattr(est, c_nom):
                    val = getattr(est, c_nom, None)
                    if val:
                        nom_est = str(val)
                        break
            if not nom_est and getattr(est, "user", None):
                u = est.user
                nom_est = f"{getattr(u, 'last_name', '')} {getattr(u, 'first_name', '')}".strip()

            nom_norm = _norm(nom_est)
            primer_apellido = nom_norm.split(" ")[0] if nom_norm else ""

            es_objetivo = False
            for grado, par, apellidos in REGLAS_RETIRADOS:
                if _curso_match(curso_nom, grado, par):
                    if any(primer_apellido == ap or nom_norm.startswith(ap + " ") for ap in apellidos):
                        es_objetivo = True
                        break

            if not es_objetivo:
                continue

            # 1. Congelar perfil (mantiene historial pero excluye de vistas activas y .xlsm)
            update_fields = []
            if "retirado" in campos_est and not getattr(est, "retirado", False):
                est.retirado = True
                update_fields.append("retirado")
            if "activo" in campos_est and getattr(est, "activo", True):
                est.activo = False
                update_fields.append("activo")
            if "estado" in campos_est and getattr(est, "estado", "") != "RETIRADO":
                est.estado = "RETIRADO"
                update_fields.append("estado")
            if update_fields:
                est.save(update_fields=update_fields)

            # 2. Desactivar acceso del usuario
            usr = getattr(est, "user", None)
            if usr is not None and getattr(usr, "is_active", True):
                usr.is_active = False
                usr.save(update_fields=["is_active"])

            # 3. Limpiar registros de asistencia para no alterar porcentajes ni faltas
            asis_borradas = 0
            for nombre_mod in ("RegistroAsistencia", "AsistenciaEstudiante", "AsistenciaDetalle", "Asistencia"):
                ModAsis = getattr(m, nombre_mod, None)
                if ModAsis is not None:
                    f_asis = {f.name for f in ModAsis._meta.get_fields()}
                    if "estudiante" in f_asis:
                        deleted_cnt, _ = ModAsis.objects.filter(estudiante=est).delete()
                        asis_borradas += deleted_cnt

            # 4. Limpiar esquelas activas/pendientes
            esq_borradas = 0
            for nombre_esq in ("EsquelaIncumplimiento", "Esquela"):
                ModEsq = getattr(m, nombre_esq, None)
                if ModEsq is not None:
                    f_esq = {f.name for f in ModEsq._meta.get_fields()}
                    if "estudiante" in f_esq:
                        deleted_cnt, _ = ModEsq.objects.filter(estudiante=est).delete()
                        esq_borradas += deleted_cnt

            info = f"{nom_est} ({curso_nom}) -> CONGELADO | Asistencias limpiadas: {asis_borradas} | Esquelas limpiadas: {esq_borradas}"
            procesados.append(info)
            if verbose:
                print("[OK]", info)

        _CONGELAMIENTO_EJECUTADO = True
        return procesados
    except Exception as exc:
        if verbose:
            print("[AVISO] Ejecucion diferida:", exc)
        return []
