import csv
import difflib
import io
import re
import unicodedata
import urllib.request
from decimal import Decimal

from django.contrib.admin.views.decorators import staff_member_required
from django.core.management.base import BaseCommand
from django.http import HttpResponse
from django.utils.html import escape

from cursos.models import CursoBGU, EstudiantePerfil, Evaluacion, ResultadoEvaluacion

CEDULA_EXCLUIDA = "0912457215"

HOJAS_SHEETS = [
    {
        "nombre": "actividades-2do-BGU",
        "sheet_ids": [
            "1mH44ekkNuQ5zqrFVbH-AarlrMWHd30el3246x-XOTjg",
            "1mH44ekkNuQ5zqrFVbH-AarIrMWHd30el3246x-XOTjg",
            "1mH44ekkNuQ5zqrFVbH-AarlrMWHd30eI3246x-XOTjg",
            "1mH44ekkNuQ5zqrFVbH-AarIrMWHd30eI3246x-XOTjg",
        ],
        "gid": "0",
        "nivel_default": "2",
        "escala_default": 20.0,
        "tema_default": "Actividad Online 2do BGU",
    },
    {
        "nombre": "ACTIV-3ERO BGU",
        "sheet_ids": [
            "19qAML1vsKrMyvbJHhy9bc6N99gcNJLBcuhb49o5eb1c",
        ],
        "gid": "0",
        "nivel_default": "3",
        "escala_default": 10.0,
        "tema_default": "Actividad Online 3ro BGU",
    },
]


def _norm(txt):
    if not txt:
        return ""
    s = unicodedata.normalize("NFKD", str(txt))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^A-Za-z0-9\s]", " ", s).upper()
    return " ".join(s.split())


def _fonetico_es(token):
    t = _norm(token)
    t = t.replace("H", "")
    t = t.replace("Z", "S").replace("C", "S").replace("X", "S")
    t = t.replace("V", "B").replace("Y", "I").replace("LL", "I")
    t = re.sub(r"(.)\1+", r"\1", t)
    return t


def _extraer_nivel(txt):
    n = _norm(txt)
    if re.search(r"\b(3|3RO|3ER|TERCER|TERCERO)\b", n):
        return "3"
    if re.search(r"\b(2|2DO|SEGUNDO)\b", n):
        return "2"
    if re.search(r"\b(1|1RO|1ER|PRIMER|PRIMERO)\b", n):
        return "1"
    return ""


def _extraer_paralelo(txt):
    if not txt:
        return ""
    m = re.search(r"[\"']\s*([A-Za-z])\s*[\"']", str(txt))
    if m:
        return m.group(1).upper()
    n = _norm(txt)
    tokens = n.split()
    if tokens and len(tokens[-1]) == 1 and tokens[-1] in "ABCDEF":
        return tokens[-1]
    return ""


def _extraer_especialidad(txt):
    n = _norm(txt)
    for esp in ("CONTABILIDAD", "INFORMATICA", "CIENCIAS", "ELECTROMECANICA", "PRODUCCION"):
        if esp in n:
            return esp
    return ""


def _parsear_nota_sobre_10(nota_raw, escala_default=10.0):
    if not nota_raw:
        return None, None
    s = str(nota_raw).strip().replace(",", ".")
    m = re.search(r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)", s)
    if m:
        num = float(m.group(1))
        den = float(m.group(2))
        if den <= 0:
            return None, None
        nota_10 = round((num / den) * 10.0, 2)
        return min(max(nota_10, 0.0), 10.0), round(num, 2)
    m2 = re.search(r"(\d+(?:\.\d+)?)", s)
    if m2:
        val = float(m2.group(1))
        if val > 10.0 and escala_default > 10.0:
            nota_10 = round((val / escala_default) * 10.0, 2)
        elif val > 10.0:
            nota_10 = round((val / 20.0) * 10.0, 2)
        else:
            nota_10 = round(val, 2)
        return min(max(nota_10, 0.0), 10.0), round(val, 2)
    return None, None


def _descargar_csv_sheet(sheet_ids, gid="0"):
    ultimo_error = "No se pudo descargar la hoja"
    for sid in sheet_ids:
        urls = [
            f"https://docs.google.com/spreadsheets/d/{sid}/gviz/tq?tqx=out:csv&gid={gid}",
            f"https://docs.google.com/spreadsheets/d/{sid}/export?format=csv&gid={gid}",
            f"https://docs.google.com/spreadsheets/d/{sid}/gviz/tq?tqx=out:csv",
            f"https://docs.google.com/spreadsheets/d/{sid}/export?format=csv",
        ]
        for url in urls:
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
                )
                with urllib.request.urlopen(req, timeout=20) as resp:
                    raw_bytes = resp.read()
                texto = raw_bytes.decode("utf-8-sig", errors="replace")
                if "<html" in texto.lower()[:500]:
                    ultimo_error = "Google Sheets devolvio HTML (verifica 'Cualquier usuario con el vinculo -> Lector')."
                    continue
                if texto.strip():
                    return texto, None
            except Exception as exc:
                ultimo_error = str(exc)
    return None, ultimo_error


def _resolver_curso(curso_raw, esp_raw, nivel_default, cursos_lista):
    nivel = _extraer_nivel(curso_raw) or nivel_default
    par = _extraer_paralelo(curso_raw)
    esp = _extraer_especialidad(esp_raw) or _extraer_especialidad(curso_raw)

    mejor = None
    mejor_pts = -1
    for c in cursos_lista:
        cn = _norm(c.nombre)
        c_niv = _extraer_nivel(cn)
        c_par = _extraer_paralelo(c.nombre)
        c_esp = _extraer_especialidad(cn)

        if nivel and c_niv and nivel != c_niv:
            continue
        pts = 0
        if nivel and c_niv == nivel:
            pts += 10
        if esp and c_esp == esp:
            pts += 6
        if par and c_par == par:
            pts += 5
        if pts > mejor_pts:
            mejor_pts = pts
            mejor = c
    return mejor if mejor_pts >= 10 else None


def _buscar_estudiante(nombre_raw, curso_obj, nivel_default, todos_estudiantes):
    nom_norm = _norm(nombre_raw)
    if not nom_norm or len(nom_norm) < 4:
        return None
    tokens_q = [t for t in nom_norm.split() if len(t) >= 2]
    if not tokens_q:
        return None
    fon_q = [_fonetico_es(t) for t in tokens_q]
    set_q = set(tokens_q)
    set_fon_q = set(fon_q)
    sorted_q = " ".join(sorted(tokens_q))

    def _evaluar_lista(lista):
        if not lista:
            return None
        exactos = []
        subconjuntos = []
        for est in lista:
            if (est.cedula or "").strip() == CEDULA_EXCLUIDA:
                continue
            e_norm = _norm(est.apellidos_nombres)
            if e_norm == nom_norm:
                exactos.append(est)
                continue
            tokens_e = [t for t in e_norm.split() if len(t) >= 2]
            set_e = set(tokens_e)
            if len(set_q) >= 2 and set_q.issubset(set_e):
                subconjuntos.append((len(set_q), est))
        if exactos:
            return exactos[0]
        if len(subconjuntos) == 1:
            return subconjuntos[0][1]
        if subconjuntos:
            subconjuntos.sort(key=lambda x: x[0], reverse=True)
            return subconjuntos[0][1]

        fon_matches = []
        for est in lista:
            if (est.cedula or "").strip() == CEDULA_EXCLUIDA:
                continue
            tokens_e = [t for t in _norm(est.apellidos_nombres).split() if len(t) >= 2]
            set_fon_e = set(_fonetico_es(t) for t in tokens_e)
            inter = len(set_fon_q.intersection(set_fon_e))
            if inter >= min(len(set_fon_q), 2) and inter >= 2:
                ratio = inter / max(len(set_fon_q), 1)
                if ratio >= 0.66:
                    fon_matches.append((inter, ratio, est))
        if len(fon_matches) == 1:
            return fon_matches[0][2]
        if fon_matches:
            fon_matches.sort(key=lambda x: (x[0], x[1]), reverse=True)
            if fon_matches[0][0] > fon_matches[1][0] or fon_matches[0][1] >= 0.99:
                return fon_matches[0][2]

        mejor_est = None
        mejor_sim = 0.0
        segundo_sim = 0.0
        for est in lista:
            if (est.cedula or "").strip() == CEDULA_EXCLUIDA:
                continue
            tokens_e = [t for t in _norm(est.apellidos_nombres).split() if len(t) >= 2]
            sorted_e = " ".join(sorted(tokens_e))
            sim = difflib.SequenceMatcher(None, sorted_q, sorted_e).ratio()
            if sim > mejor_sim:
                segundo_sim = mejor_sim
                mejor_sim = sim
                mejor_est = est
            elif sim > segundo_sim:
                segundo_sim = sim
        if mejor_est and mejor_sim >= 0.78 and (mejor_sim - segundo_sim) >= 0.04:
            return mejor_est
        return None

    if curso_obj:
        candidatos_curso = [e for e in todos_estudiantes if e.curso_id == curso_obj.id]
        res = _evaluar_lista(candidatos_curso)
        if res:
            return res

    candidatos_nivel = [
        e for e in todos_estudiantes
        if e.curso and _extraer_nivel(e.curso.nombre) == nivel_default
    ]
    res_niv = _evaluar_lista(candidatos_nivel)
    if res_niv:
        return res_niv

    return _evaluar_lista(todos_estudiantes)


def _obtener_evaluacion_curso(curso_obj, tema_default):
    ev_existente = Evaluacion.objects.filter(curso=curso_obj).order_by("-id").first()
    if ev_existente:
        return ev_existente
    ev, _ = Evaluacion.objects.get_or_create(
        curso=curso_obj,
        titulo=tema_default,
        defaults={"descripcion": "Sincronizado desde Google Sheets"},
    )
    return ev


def ejecutar_sincronizacion_sheets():
    ResultadoEvaluacion.objects.filter(estudiante__cedula=CEDULA_EXCLUIDA).delete()

    cursos_lista = list(CursoBGU.objects.all().order_by("id"))
    todos_estudiantes = list(
        EstudiantePerfil.objects.select_related("curso").exclude(cedula=CEDULA_EXCLUIDA)
    )

    resumen = {
        "hojas": [],
        "nuevos": 0,
        "ya_existian": 0,
        "no_encontrados": [],
        "errores": [],
        "cursos_info": [],
    }

    for c in cursos_lista:
        ests_c = [e for e in todos_estudiantes if e.curso_id == c.id]
        muestra = ", ".join(e.apellidos_nombres for e in ests_c[:3])
        extra = f" (ej: {muestra})" if muestra else ""
        resumen["cursos_info"].append(f"{c.nombre}: {len(ests_c)} estudiantes en nomina{extra}")

    for hoja in HOJAS_SHEETS:
        texto, err_descarga = _descargar_csv_sheet(hoja["sheet_ids"], hoja["gid"])
        if err_descarga or not texto:
            resumen["errores"].append(f"{hoja['nombre']}: {err_descarga}")
            continue

        filas_leidas = 0
        nuevos_hoja = 0
        try:
            reader = csv.reader(io.StringIO(texto))
            mejores_por_estudiante = {}
            for row in reader:
                if len(row) < 7:
                    continue
                nombre_col = (row[3] or "").strip()
                esp_col = (row[4] or "").strip()
                curso_col = (row[5] or "").strip()
                nota_col = (row[6] or "").strip()

                if not nombre_col or _norm(nombre_col) in ("APELLIDOS Y NOMBRES", "APELLIDOS Y NOMBRE", "ESTUDIANTE", "NOMBRE"):
                    continue

                nota_10, nota_orig = _parsear_nota_sobre_10(nota_col, hoja["escala_default"])
                if nota_10 is None:
                    continue

                filas_leidas += 1
                curso_obj = _resolver_curso(
                    curso_col, esp_col, hoja["nivel_default"], cursos_lista
                )
                est = _buscar_estudiante(
                    nombre_col, curso_obj, hoja["nivel_default"], todos_estudiantes
                )
                if not est:
                    etiqueta = f"{nombre_col} ({curso_col} - {esp_col})"
                    if etiqueta not in resumen["no_encontrados"]:
                        resumen["no_encontrados"].append(etiqueta)
                    continue

                if (est.cedula or "").strip() == CEDULA_EXCLUIDA:
                    continue

                prev = mejores_por_estudiante.get(est.id)
                if prev is None or nota_10 > prev["nota_10"]:
                    mejores_por_estudiante[est.id] = {
                        "est": est,
                        "nota_10": nota_10,
                        "nota_orig": nota_orig,
                    }

            for item in mejores_por_estudiante.values():
                est = item["est"]
                ev_obj = _obtener_evaluacion_curso(est.curso, hoja["tema_default"])
                nota_dec = Decimal(str(round(item["nota_10"], 2)))
                orig_dec = (
                    Decimal(str(round(item["nota_orig"], 2)))
                    if item["nota_orig"] is not None
                    else nota_dec
                )

                obj, created = ResultadoEvaluacion.objects.get_or_create(
                    evaluacion=ev_obj,
                    estudiante=est,
                    defaults={
                        "nota_obtenida": nota_dec,
                        "nota_original": orig_dec,
                    },
                )
                if created:
                    resumen["nuevos"] += 1
                    nuevos_hoja += 1
                else:
                    resumen["ya_existian"] += 1

            resumen["hojas"].append(
                f"{hoja['nombre']}: {filas_leidas} filas validas, {nuevos_hoja} notas nuevas importadas"
            )
        except Exception as exc:
            resumen["errores"].append(f"{hoja['nombre']}: {exc}")

    return resumen


class Command(BaseCommand):
    help = "Importa calificaciones historicas de 2do y 3ro BGU desde Google Sheets a Evaluaciones Online."

    def handle(self, *args, **options):
        res = ejecutar_sincronizacion_sheets()
        for h in res["hojas"]:
            self.stdout.write(self.style.SUCCESS(f"[OK] {h}"))
        self.stdout.write(
            self.style.SUCCESS(
                f"Total nuevos: {res['nuevos']} | Ya existian: {res['ya_existian']}"
            )
        )
        for err in res["errores"]:
            self.stdout.write(self.style.ERROR(f"[ERROR] {err}"))
        if res["no_encontrados"]:
            self.stdout.write(
                f"Sin coincidencia exacta ({len(res['no_encontrados'])}): "
                + ", ".join(res["no_encontrados"][:15])
            )


@staff_member_required
def vista_sincronizar_sheets_admin(request):
    res = ejecutar_sincronizacion_sheets()
    items_hojas = "".join(f"<li>{escape(h)}</li>" for h in res["hojas"])
    items_err = "".join(f"<li style='color:#dc2626;'>{escape(e)}</li>" for e in res["errores"])
    items_no = "".join(f"<li>{escape(n)}</li>" for n in res["no_encontrados"][:50])
    items_cursos = "".join(f"<li>{escape(ci)}</li>" for ci in res["cursos_info"])
    html = f"""<!DOCTYPE html>
<html lang="es">
<head><meta charset="utf-8"><title>Sincronizacion Google Sheets</title></head>
<body style="font-family:system-ui,sans-serif;max-width:780px;margin:32px auto;padding:20px;background:#f8fafc;color:#0f172a;">
  <div style="background:#fff;border:1px solid #cbd5e1;border-radius:14px;padding:24px;">
    <h2 style="margin-top:0;color:#065f46;">Sincronizaci&oacute;n de Evaluaciones Online (2do y 3ro BGU)</h2>
    <p><strong>Notas nuevas importadas:</strong> {res['nuevos']} &nbsp;|&nbsp; <strong>Ya registradas previamente:</strong> {res['ya_existian']}</p>
    <ul>{items_hojas}</ul>
    {f'<h4>Avisos:</h4><ul>{items_err}</ul>' if items_err else ''}
    <details open style="margin:12px 0;font-size:13px;color:#334155;">
      <summary style="cursor:pointer;font-weight:600;">Cursos cargados en la plataforma ({len(res['cursos_info'])})</summary>
      <ul>{items_cursos}</ul>
    </details>
    {f'<h4>Filas sin coincidencia en nomina ({len(res["no_encontrados"])}):</h4><ul style="font-size:13px;color:#475569;">{items_no}</ul>' if items_no else ''}
    <div style="margin-top:20px;">
      <a href="/admin/cursos/resultadoevaluacion/" style="display:inline-block;padding:10px 16px;background:#059669;color:#fff;text-decoration:none;border-radius:8px;font-weight:700;">Ver Evaluaciones Online ahora &rarr;</a>
    </div>
  </div>
</body>
</html>"""
    return HttpResponse(html)
