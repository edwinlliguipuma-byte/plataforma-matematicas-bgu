import ast
import os
import py_compile
import re
import shutil

BAK_EXT = ".bak_5tabs"


def read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        return f.read().replace("\r\n", "\n")


def backup_once(path):
    bak = path + BAK_EXT
    if os.path.exists(path) and not os.path.exists(bak):
        shutil.copy2(path, bak)
    return bak


def write_text(path, content, is_py=False):
    bak = backup_once(path)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    if is_py:
        try:
            py_compile.compile(path, doraise=True)
        except Exception:
            if os.path.exists(bak):
                shutil.copy2(bak, path)
            raise
    print("[OK] Actualizado: " + path + " (respaldo: " + bak + ")")


MODELS_TAIL = r'''PARCIAL_CHOICES = [
    ("P1", "Parcial 1"),
    ("P2", "Parcial 2"),
    ("P3", "Parcial 3"),
]

DEBER_LETRAS_CHOICES = [
    ("A", "A - Excelente (10)"),
    ("B", "B - Muy Buena (9)"),
    ("C", "C - Buena (8)"),
    ("D", "D - Alcanza (7)"),
    ("E", "E - Regular (5)"),
    ("NP", "NP - No Present\u00f3 (0)"),
]

TALLER_IND_CHOICES = [
    ("HA", "HA - Hizo en aula (10)"),
    ("AT", "AT - Afuera / atrasado (7)"),
    ("NA", "NA - No hizo en aula (2)"),
    ("NH", "NH - No hizo / no pres. (0)"),
]

ESCALA_DEBERES = {
    "A": 10.0,
    "B": 9.0,
    "C": 8.0,
    "D": 7.0,
    "E": 5.0,
    "NP": 0.0,
}

ESCALA_TALLER_IND = {
    "HA": 10.0,
    "AT": 7.0,
    "NA": 2.0,
    "NH": 0.0,
}


class RegistroDeberOffline(models.Model):
    trimestre = models.CharField(
        max_length=5,
        choices=TRIMESTRE_CHOICES,
        default=trimestre_actual_default,
        db_index=True,
        verbose_name="Trimestre",
    )
    parcial = models.CharField(
        max_length=4,
        choices=PARCIAL_CHOICES,
        default="P1",
        db_index=True,
        verbose_name="Parcial",
    )
    estudiante = models.ForeignKey(
        EstudiantePerfil,
        on_delete=models.CASCADE,
        related_name="deberes_offline",
        verbose_name="Estudiante",
    )
    fecha = models.DateField(default=timezone.localdate, verbose_name="Fecha")
    titulo = models.CharField(
        max_length=200, blank=True, default="", verbose_name="T\u00edtulo del Deber"
    )
    letra = models.CharField(
        max_length=4,
        choices=DEBER_LETRAS_CHOICES,
        default="A",
        verbose_name="Calificaci\u00f3n (Letra)",
    )
    nota = models.DecimalField(
        max_digits=4, decimal_places=2, default=0, verbose_name="Calificaci\u00f3n"
    )
    clave = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_index=True,
        verbose_name="Clave de Actividad",
    )
    observacion = models.TextField(
        blank=True, default="", verbose_name="Observaci\u00f3n"
    )
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Registro de Deber Offline"
        verbose_name_plural = "Registros de Deberes Offline"
        ordering = ["-fecha", "-id"]

    def save(self, *args, **kwargs):
        l_up = (self.letra or "").strip().upper()
        if l_up in ESCALA_DEBERES:
            self.letra = l_up
            from decimal import Decimal as _Dec
            self.nota = _Dec(f"{ESCALA_DEBERES[l_up]:.2f}")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.estudiante.nombre_completo} - {self.titulo or self.fecha}: {self.letra} ({self.nota})"


class RegistroTallerIndividualOffline(models.Model):
    trimestre = models.CharField(
        max_length=5,
        choices=TRIMESTRE_CHOICES,
        default=trimestre_actual_default,
        db_index=True,
        verbose_name="Trimestre",
    )
    parcial = models.CharField(
        max_length=4,
        choices=PARCIAL_CHOICES,
        default="P1",
        db_index=True,
        verbose_name="Parcial",
    )
    estudiante = models.ForeignKey(
        EstudiantePerfil,
        on_delete=models.CASCADE,
        related_name="talleres_individuales_offline",
        verbose_name="Estudiante",
    )
    fecha = models.DateField(default=timezone.localdate, verbose_name="Fecha")
    titulo = models.CharField(
        max_length=200, blank=True, default="", verbose_name="T\u00edtulo del Taller"
    )
    estado = models.CharField(
        max_length=4,
        choices=TALLER_IND_CHOICES,
        default="HA",
        verbose_name="Cumplimiento",
    )
    nota = models.DecimalField(
        max_digits=4, decimal_places=2, default=0, verbose_name="Calificaci\u00f3n"
    )
    clave = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_index=True,
        verbose_name="Clave de Actividad",
    )
    observacion = models.TextField(
        blank=True, default="", verbose_name="Observaci\u00f3n"
    )
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Registro de Taller Individual Offline"
        verbose_name_plural = "Registros de Talleres Individuales Offline"
        ordering = ["-fecha", "-id"]

    def save(self, *args, **kwargs):
        st = (self.estado or "").strip().upper()
        if st in ESCALA_TALLER_IND:
            self.estado = st
            from decimal import Decimal as _Dec
            self.nota = _Dec(f"{ESCALA_TALLER_IND[st]:.2f}")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.estudiante.nombre_completo} - {self.titulo or self.fecha}: {self.estado} ({self.nota})"


class RegistroTallerGrupalOffline(models.Model):
    trimestre = models.CharField(
        max_length=5,
        choices=TRIMESTRE_CHOICES,
        default=trimestre_actual_default,
        db_index=True,
        verbose_name="Trimestre",
    )
    parcial = models.CharField(
        max_length=4,
        choices=PARCIAL_CHOICES,
        default="P1",
        db_index=True,
        verbose_name="Parcial",
    )
    estudiante = models.ForeignKey(
        EstudiantePerfil,
        on_delete=models.CASCADE,
        related_name="talleres_grupales_offline",
        verbose_name="Estudiante",
    )
    grupo = models.CharField(
        max_length=100, blank=True, default="", verbose_name="Grupo / Equipo"
    )
    fecha = models.DateField(default=timezone.localdate, verbose_name="Fecha")
    titulo = models.CharField(
        max_length=200, blank=True, default="", verbose_name="T\u00edtulo del Taller"
    )
    nota_grupal = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="Nota base del grupo",
    )
    nota = models.DecimalField(
        max_digits=4, decimal_places=2, default=0, verbose_name="Calificaci\u00f3n"
    )
    editada_individual = models.BooleanField(
        default=False, verbose_name="Ajuste individual"
    )
    clave = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_index=True,
        verbose_name="Clave de Actividad",
    )
    observacion = models.TextField(
        blank=True, default="", verbose_name="Observaci\u00f3n"
    )
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Registro de Taller Grupal Offline"
        verbose_name_plural = "Registros de Talleres Grupales Offline"
        ordering = ["-fecha", "-id"]

    def __str__(self):
        return f"{self.estudiante.nombre_completo} - G{self.grupo} {self.titulo or self.fecha}: {self.nota}"
'''


def build_admin_tail(search_tuple_str):
    return (
        "from .models import (\n"
        "    RegistroDeberOffline,\n"
        "    RegistroTallerIndividualOffline,\n"
        "    RegistroTallerGrupalOffline,\n"
        ")\n\n\n"
        "@admin.register(RegistroDeberOffline)\n"
        "class RegistroDeberOfflineAdmin(admin.ModelAdmin):\n"
        "    list_display = (\n"
        '        "estudiante", "curso_nombre", "trimestre", "parcial",\n'
        '        "fecha", "titulo", "letra", "nota", "actualizado_en",\n'
        "    )\n"
        '    list_filter = ("trimestre", "parcial", "letra", "estudiante__curso", "fecha")\n'
        "    search_fields = " + search_tuple_str + "\n"
        '    ordering = ("-fecha", "-id")\n\n'
        "    def curso_nombre(self, obj):\n"
        "        return obj.estudiante.curso.nombre\n"
        '    curso_nombre.short_description = "Curso"\n\n\n'
        "@admin.register(RegistroTallerIndividualOffline)\n"
        "class RegistroTallerIndividualOfflineAdmin(admin.ModelAdmin):\n"
        "    list_display = (\n"
        '        "estudiante", "curso_nombre", "trimestre", "parcial",\n'
        '        "fecha", "titulo", "estado", "nota", "actualizado_en",\n'
        "    )\n"
        '    list_filter = ("trimestre", "parcial", "estado", "estudiante__curso", "fecha")\n'
        "    search_fields = " + search_tuple_str + "\n"
        '    ordering = ("-fecha", "-id")\n\n'
        "    def curso_nombre(self, obj):\n"
        "        return obj.estudiante.curso.nombre\n"
        '    curso_nombre.short_description = "Curso"\n\n\n'
        "@admin.register(RegistroTallerGrupalOffline)\n"
        "class RegistroTallerGrupalOfflineAdmin(admin.ModelAdmin):\n"
        "    list_display = (\n"
        '        "estudiante", "curso_nombre", "trimestre", "parcial", "fecha",\n'
        '        "titulo", "grupo", "nota_grupal", "nota", "editada_individual", "actualizado_en",\n'
        "    )\n"
        '    list_filter = ("trimestre", "parcial", "editada_individual", "estudiante__curso", "fecha")\n'
        "    search_fields = " + search_tuple_str[:-1] + ', "grupo")\n'
        '    ordering = ("-fecha", "-id")\n\n'
        "    def curso_nombre(self, obj):\n"
        "        return obj.estudiante.curso.nombre\n"
        '    curso_nombre.short_description = "Curso"\n'
    )


VIEWS_ASISTENCIA_CODE = r'''import csv
import json
import re
import unicodedata
from datetime import datetime
from decimal import Decimal
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from .models import (
    CursoBGU,
    EstudiantePerfil,
    RegistroAsistencia,
    RegistroPizarra,
    EsquelaIncumplimiento,
    RegistroDeberOffline,
    RegistroTallerIndividualOffline,
    RegistroTallerGrupalOffline,
    trimestre_actual_default,
    ESCALA_DEBERES,
    ESCALA_TALLER_IND,
)

TRIMESTRES_VALIDOS = ("I", "II", "III")
PARCIALES_VALIDOS = ("P1", "P2", "P3")
TRIMESTRE_LABELS = {"I": "I Trimestre", "II": "II Trimestre", "III": "III Trimestre"}


def _clave_orden(est):
    txt = (est.nombre_completo or "").strip().upper()
    return "".join(c for c in unicodedata.normalize("NFD", txt) if unicodedata.category(c) != "Mn")


def _trimestre_default_seguro():
    try:
        val = str(trimestre_actual_default() or "III").strip().upper()
        return val if val in TRIMESTRES_VALIDOS else "III"
    except Exception:
        return "III"


def _norm_trimestre(val):
    v = str(val or "").strip().upper()
    return v if v in TRIMESTRES_VALIDOS else _trimestre_default_seguro()


def _norm_parcial(val, permitir_todos=False):
    v = str(val or "").strip().upper()
    if permitir_todos and v in ("", "TODOS", "ALL"):
        return "TODOS"
    if v in PARCIALES_VALIDOS:
        return v
    return "TODOS" if permitir_todos else "P1"


def _fmt_num(val):
    num = float(val)
    if abs(num) < 1e-9:
        return "0"
    if abs(num - round(num)) < 1e-9:
        return str(int(round(num)))
    return f"{num:.2f}".rstrip("0").rstrip(".")


def _fmt_grupo(raw):
    txt = str(raw or "").strip()
    m = re.match(r"^(?:G|GRUPO\s*)?(\d+)$", txt, flags=re.IGNORECASE)
    return m.group(1) if m else (txt or "?")


def _slug_corto(txt):
    sin_ac = "".join(
        c for c in unicodedata.normalize("NFD", str(txt or "").strip().lower())
        if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"[^a-z0-9]+", "-", sin_ac).strip("-") or "act"


def _construir_clave(trimestre, parcial, fecha_obj, titulo, raw_clave=""):
    rc = str(raw_clave or "").strip()
    if rc:
        return rc[:64]
    return f"{trimestre}|{parcial}|{fecha_obj.isoformat()}|{_slug_corto(titulo)}"[:64]


def _col_key_registro(reg):
    ck = (reg.clave or "").strip()
    return ck if ck else f"{reg.parcial}|{reg.fecha.isoformat()}|{_slug_corto(reg.titulo)}"


def _obtener_trimestre_sabana(request):
    tri_get = (request.GET.get("trimestre") or "").strip().upper()
    if tri_get in TRIMESTRES_VALIDOS:
        return tri_get
    try:
        from .etapa2_trimestres import obtener_trimestre_vista
        return _norm_trimestre(obtener_trimestre_vista(request, permitir_todos=False))
    except Exception:
        return _trimestre_default_seguro()


@staff_member_required(login_url="/admin/login/")
def app_asistencia_offline(request):
    cursos = CursoBGU.objects.all().order_by("nombre")
    cursos_data = []
    for c in cursos:
        estudiantes = sorted(
            EstudiantePerfil.objects.filter(curso=c, retirado=False),
            key=_clave_orden,
        )
        cursos_data.append({
            "id": c.id,
            "nombre": c.nombre,
            "estudiantes": [
                {
                    "id": e.id,
                    "nombre": e.nombre_completo,
                    "cedula": e.cedula,
                    "telefono": (e.telefono_representante or "").strip(),
                }
                for e in estudiantes
            ],
        })
    return render(request, "cursos/asistencia_offline.html", {
        "cursos": cursos,
        "cursos_json": json.dumps(cursos_data, ensure_ascii=False),
        "trimestre_activo": _trimestre_default_seguro(),
        "hoy": timezone.localdate().isoformat(),
    })


def service_worker_asistencia(request):
    sw_code = """
const CACHE_NAME = 'control-clase-bgu-v11';
const URLS_TO_CACHE = ['/docente/asistencia-offline/'];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(cache => cache.addAll(URLS_TO_CACHE))
  );
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET') return;
  event.respondWith(
    fetch(event.request)
      .then(response => {
        const clone = response.clone();
        caches.open(CACHE_NAME).then(cache => cache.put(event.request, clone));
        return response;
      })
      .catch(() => caches.match(event.request))
  );
});
"""
    return HttpResponse(sw_code, content_type="application/javascript")


def _codigo_cuali_desde_nota(nota_num):
    entero = int(round(nota_num))
    if abs(nota_num - entero) < 0.01 and str(entero) in ("10", "9", "8", "7", "6", "5", "2"):
        return str(entero)
    if nota_num >= 9.0:
        return "EP"
    if nota_num >= 7.5:
        return "BP"
    if nota_num >= 5.5:
        return "DP"
    return "NP"


@csrf_exempt
def api_sincronizar_asistencia(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "mensaje": "M\u00e9todo no permitido"}, status=405)

    try:
        data = json.loads(request.body.decode("utf-8"))
        tri_global = _norm_trimestre(data.get("trimestre"))
        parcial_global = _norm_parcial(data.get("parcial"), permitir_todos=False)

        asistencias = data.get("asistencias", []) or []
        pizarras = data.get("pizarras", []) or []
        deberes = data.get("deberes", []) or []
        talleres_ind = data.get("talleres_ind", []) or []
        talleres_grp = data.get("talleres_grp", []) or []

        total_asist = total_piz = total_deb = total_tind = total_tgrp = total_fugas_esquela = 0

        for item in asistencias:
            est_id = item.get("estudiante_id")
            fecha_str = (item.get("fecha") or "").strip()
            estado = (item.get("estado") or "").strip().upper()
            tri_item = _norm_trimestre(item.get("trimestre") or tri_global)
            if est_id and fecha_str and estado in ("P", "F", "A", "J", "FG"):
                fecha_obj = datetime.strptime(fecha_str[:10], "%Y-%m-%d").date()
                RegistroAsistencia.objects.update_or_create(
                    estudiante_id=int(est_id),
                    fecha=fecha_obj,
                    defaults={"estado": estado, "trimestre": tri_item},
                )
                total_asist += 1
                if estado == "FG":
                    detalle_fuga = (
                        f"El estudiante registr\u00f3 FUGA de clases en la fecha "
                        f"{fecha_obj.strftime('%d/%m/%Y')}."
                    )
                    esquela_obj, creada = EsquelaIncumplimiento.objects.get_or_create(
                        estudiante_id=int(est_id),
                        motivo_principal="Fuga de Clases / Abandono de Hora Clase",
                        detalle_incumplimiento=detalle_fuga,
                        defaults={
                            "plazo_entrega": "Inmediato (24 horas h\u00e1biles)",
                            "enviada_whatsapp": bool(item.get("esquela_enviada", False)),
                        },
                    )
                    if not creada and item.get("esquela_enviada") and not esquela_obj.enviada_whatsapp:
                        esquela_obj.enviada_whatsapp = True
                        esquela_obj.save(update_fields=["enviada_whatsapp"])
                    total_fugas_esquela += 1

        for item in pizarras:
            est_id = item.get("estudiante_id")
            fecha_str = (item.get("fecha") or "").strip()
            tri_item = _norm_trimestre(item.get("trimestre") or tri_global)
            notas_lista = item.get("notas")
            nota_raw = item.get("nota_cuanti")
            nota_num = None
            if isinstance(notas_lista, list) and len(notas_lista) > 0:
                validas = [float(n) for n in notas_lista if n is not None and str(n).strip() != ""]
                if validas:
                    nota_num = round(sum(validas) / len(validas), 2)
            elif nota_raw is not None and str(nota_raw).strip() != "":
                nota_num = round(float(nota_raw), 2)
            if est_id and fecha_str and nota_num is not None:
                nota_num = max(0.0, min(10.0, nota_num))
                fecha_obj = datetime.strptime(fecha_str[:10], "%Y-%m-%d").date()
                RegistroPizarra.objects.update_or_create(
                    estudiante_id=int(est_id),
                    fecha=fecha_obj,
                    defaults={
                        "codigo_cuali": _codigo_cuali_desde_nota(nota_num),
                        "nota_cuanti": Decimal(f"{nota_num:.2f}"),
                        "trimestre": tri_item,
                    },
                )
                total_piz += 1

        for item in deberes:
            est_id = item.get("estudiante_id")
            fecha_str = (item.get("fecha") or "").strip()
            letra = (item.get("letra") or "").strip().upper()
            if est_id and fecha_str and letra in ESCALA_DEBERES:
                fecha_obj = datetime.strptime(fecha_str[:10], "%Y-%m-%d").date()
                tri_item = _norm_trimestre(item.get("trimestre") or tri_global)
                par_item = _norm_parcial(item.get("parcial") or parcial_global, permitir_todos=False)
                titulo = (item.get("titulo") or f"Deber {fecha_obj.strftime('%d/%m')}").strip()[:200]
                clave = _construir_clave(tri_item, par_item, fecha_obj, titulo, item.get("clave") or item.get("referencia"))
                RegistroDeberOffline.objects.update_or_create(
                    estudiante_id=int(est_id),
                    trimestre=tri_item,
                    clave=clave,
                    defaults={
                        "parcial": par_item,
                        "fecha": fecha_obj,
                        "titulo": titulo,
                        "letra": letra,
                        "nota": Decimal(f"{ESCALA_DEBERES[letra]:.2f}"),
                        "observacion": (item.get("observacion") or "").strip(),
                    },
                )
                total_deb += 1

        for item in talleres_ind:
            est_id = item.get("estudiante_id")
            fecha_str = (item.get("fecha") or "").strip()
            estado = (item.get("estado") or "").strip().upper()
            if est_id and fecha_str and estado in ESCALA_TALLER_IND:
                fecha_obj = datetime.strptime(fecha_str[:10], "%Y-%m-%d").date()
                tri_item = _norm_trimestre(item.get("trimestre") or tri_global)
                par_item = _norm_parcial(item.get("parcial") or parcial_global, permitir_todos=False)
                titulo = (item.get("titulo") or f"Taller Ind. {fecha_obj.strftime('%d/%m')}").strip()[:200]
                clave = _construir_clave(tri_item, par_item, fecha_obj, titulo, item.get("clave") or item.get("referencia"))
                RegistroTallerIndividualOffline.objects.update_or_create(
                    estudiante_id=int(est_id),
                    trimestre=tri_item,
                    clave=clave,
                    defaults={
                        "parcial": par_item,
                        "fecha": fecha_obj,
                        "titulo": titulo,
                        "estado": estado,
                        "nota": Decimal(f"{ESCALA_TALLER_IND[estado]:.2f}"),
                        "observacion": (item.get("observacion") or "").strip(),
                    },
                )
                total_tind += 1

        for item in talleres_grp:
            est_id = item.get("estudiante_id")
            fecha_str = (item.get("fecha") or "").strip()
            nota_raw = item.get("nota")
            if nota_raw is None:
                nota_raw = item.get("nota_cuanti")
            if est_id and fecha_str and nota_raw is not None and str(nota_raw).strip() != "":
                fecha_obj = datetime.strptime(fecha_str[:10], "%Y-%m-%d").date()
                tri_item = _norm_trimestre(item.get("trimestre") or tri_global)
                par_item = _norm_parcial(item.get("parcial") or parcial_global, permitir_todos=False)
                titulo = (item.get("titulo") or f"T. Grupal {fecha_obj.strftime('%d/%m')}").strip()[:200]
                clave = _construir_clave(tri_item, par_item, fecha_obj, titulo, item.get("clave") or item.get("referencia"))
                grupo_txt = _fmt_grupo(item.get("grupo") or item.get("grupo_num"))
                nota_num = max(0.0, min(10.0, round(float(nota_raw), 2)))
                ng_raw = item.get("nota_grupal")
                if ng_raw is not None and str(ng_raw).strip() != "":
                    nota_grp_num = max(0.0, min(10.0, round(float(ng_raw), 2)))
                else:
                    nota_grp_num = nota_num
                if "editada_individual" in item:
                    editada = bool(item.get("editada_individual"))
                elif "es_excepcion_individual" in item:
                    editada = bool(item.get("es_excepcion_individual"))
                else:
                    editada = abs(nota_num - nota_grp_num) > 0.001
                RegistroTallerGrupalOffline.objects.update_or_create(
                    estudiante_id=int(est_id),
                    trimestre=tri_item,
                    clave=clave,
                    defaults={
                        "parcial": par_item,
                        "fecha": fecha_obj,
                        "titulo": titulo,
                        "grupo": grupo_txt,
                        "nota_grupal": Decimal(f"{nota_grp_num:.2f}"),
                        "nota": Decimal(f"{nota_num:.2f}"),
                        "editada_individual": editada,
                        "observacion": (item.get("observacion") or "").strip(),
                    },
                )
                total_tgrp += 1

        partes = []
        if total_asist:
            partes.append(f"{total_asist} asistencias")
        if total_piz:
            partes.append(f"{total_piz} pizarra(s)")
        if total_deb:
            partes.append(f"{total_deb} deber(es)")
        if total_tind:
            partes.append(f"{total_tind} taller(es) ind.")
        if total_tgrp:
            partes.append(f"{total_tgrp} taller(es) grup.")
        if total_fugas_esquela:
            partes.append(f"{total_fugas_esquela} esquela(s) de fuga")
        resumen = ", ".join(partes) if partes else "0 registros"
        return JsonResponse({"ok": True, "mensaje": f"Sincronizado correctamente: {resumen}."})
    except Exception as e:
        return JsonResponse({"ok": False, "mensaje": f"Error al sincronizar: {str(e)}"}, status=400)


def _construir_datos_offline_curso(curso_actual, estudiantes, trimestre_sel, parcial_sel):
    deb_all = list(
        RegistroDeberOffline.objects.filter(
            estudiante__curso=curso_actual, trimestre=trimestre_sel
        ).order_by("fecha", "parcial", "titulo", "id")
    )
    deb_cols, deb_vals, deb_par = {}, {}, {}
    for r in deb_all:
        ck = _col_key_registro(r)
        val_n = float(r.nota)
        deb_par.setdefault((r.estudiante_id, r.parcial), []).append(val_n)
        if parcial_sel != "TODOS" and r.parcial != parcial_sel:
            continue
        deb_cols.setdefault(ck, {
            "clave": ck,
            "fecha": r.fecha,
            "titulo": r.titulo or f"Deber {r.fecha.strftime('%d/%m')}",
            "parcial": r.parcial,
        })
        deb_vals[(r.estudiante_id, ck)] = {
            "letra": (r.letra or "").strip().upper(),
            "nota": _fmt_num(val_n),
            "nota_num": val_n,
        }
    columnas_deberes = sorted(deb_cols.values(), key=lambda c: (c["fecha"], c["parcial"], c["titulo"].lower(), c["clave"]))
    filas_deberes, proms_d = [], []
    for idx, est in enumerate(estudiantes, 1):
        celdas, notas = [], []
        for col in columnas_deberes:
            cel = deb_vals.get((est.id, col["clave"]))
            if cel:
                notas.append(cel["nota_num"])
                celdas.append({"letra": cel["letra"], "nota": cel["nota"]})
            else:
                celdas.append(None)
        tiene = bool(notas)
        prom = round(sum(notas) / len(notas), 2) if tiene else 0.0
        if tiene:
            proms_d.append(prom)
        pv = {
            p: (f"{round(sum(deb_par[(est.id, p)]) / len(deb_par[(est.id, p)]), 2):.2f}" if deb_par.get((est.id, p)) else "-")
            for p in PARCIALES_VALIDOS
        }
        filas_deberes.append({
            "num": idx, "estudiante": est, "celdas": celdas,
            "prom_p1": pv["P1"], "prom_p2": pv["P2"], "prom_p3": pv["P3"],
            "cantidad": len(notas), "tiene_notas": tiene,
            "promedio": f"{prom:.2f}" if tiene else "-", "promedio_num": prom,
        })
    pg_deb = round(sum(proms_d) / len(proms_d), 2) if proms_d else 0.0

    ti_qs = RegistroTallerIndividualOffline.objects.filter(
        estudiante__curso=curso_actual, trimestre=trimestre_sel
    )
    if parcial_sel != "TODOS":
        ti_qs = ti_qs.filter(parcial=parcial_sel)
    ti_cols, ti_vals = {}, {}
    for r in ti_qs.order_by("fecha", "parcial", "titulo", "id"):
        ck = _col_key_registro(r)
        val_n = float(r.nota)
        ti_cols.setdefault(ck, {
            "clave": ck,
            "fecha": r.fecha,
            "titulo": r.titulo or f"Taller Ind. {r.fecha.strftime('%d/%m')}",
            "parcial": r.parcial,
        })
        ti_vals[(r.estudiante_id, ck)] = {
            "estado": (r.estado or "").strip().upper(),
            "nota": _fmt_num(val_n),
            "nota_num": val_n,
        }
    columnas_taller_ind = sorted(ti_cols.values(), key=lambda c: (c["fecha"], c["parcial"], c["titulo"].lower(), c["clave"]))
    filas_taller_ind, proms_ti = [], []
    for idx, est in enumerate(estudiantes, 1):
        celdas, notas = [], []
        cnt = {"HA": 0, "AT": 0, "NA": 0, "NH": 0}
        suma = 0.0
        for col in columnas_taller_ind:
            cel = ti_vals.get((est.id, col["clave"]))
            if cel:
                notas.append(cel["nota_num"])
                suma += cel["nota_num"]
                if cel["estado"] in cnt:
                    cnt[cel["estado"]] += 1
                celdas.append({"estado": cel["estado"], "nota": cel["nota"]})
            else:
                celdas.append(None)
        tiene = bool(notas)
        prom = round(sum(notas) / len(notas), 2) if tiene else 0.0
        if tiene:
            proms_ti.append(prom)
        filas_taller_ind.append({
            "num": idx, "estudiante": est, "celdas": celdas,
            "cnt_ha": cnt["HA"], "cnt_at": cnt["AT"], "cnt_na": cnt["NA"], "cnt_nh": cnt["NH"],
            "suma_puntos": _fmt_num(suma), "cantidad": len(notas), "tiene_notas": tiene,
            "promedio": f"{prom:.2f}" if tiene else "-", "promedio_num": prom,
        })
    pg_ti = round(sum(proms_ti) / len(proms_ti), 2) if proms_ti else 0.0

    tg_qs = RegistroTallerGrupalOffline.objects.filter(
        estudiante__curso=curso_actual, trimestre=trimestre_sel
    )
    if parcial_sel != "TODOS":
        tg_qs = tg_qs.filter(parcial=parcial_sel)
    tg_cols, tg_vals = {}, {}
    for r in tg_qs.order_by("fecha", "parcial", "titulo", "id"):
        ck = _col_key_registro(r)
        val_n = float(r.nota)
        ng_n = float(r.nota_grupal) if r.nota_grupal is not None else val_n
        editada = bool(r.editada_individual) or (abs(val_n - ng_n) > 0.001)
        tg_cols.setdefault(ck, {
            "clave": ck,
            "fecha": r.fecha,
            "titulo": r.titulo or f"T. Grupal {r.fecha.strftime('%d/%m')}",
            "parcial": r.parcial,
        })
        tg_vals[(r.estudiante_id, ck)] = {
            "grupo": _fmt_grupo(r.grupo),
            "nota": _fmt_num(val_n),
            "nota_num": val_n,
            "nota_grupal": _fmt_num(ng_n),
            "editada": editada,
        }
    columnas_taller_grup = sorted(tg_cols.values(), key=lambda c: (c["fecha"], c["parcial"], c["titulo"].lower(), c["clave"]))
    filas_taller_grup, proms_tg = [], []
    for idx, est in enumerate(estudiantes, 1):
        celdas, notas = [], []
        for col in columnas_taller_grup:
            cel = tg_vals.get((est.id, col["clave"]))
            if cel:
                notas.append(cel["nota_num"])
                celdas.append(cel)
            else:
                celdas.append(None)
        tiene = bool(notas)
        prom = round(sum(notas) / len(notas), 2) if tiene else 0.0
        if tiene:
            proms_tg.append(prom)
        filas_taller_grup.append({
            "num": idx, "estudiante": est, "celdas": celdas,
            "cantidad": len(notas), "tiene_notas": tiene,
            "promedio": f"{prom:.2f}" if tiene else "-", "promedio_num": prom,
        })
    pg_tg = round(sum(proms_tg) / len(proms_tg), 2) if proms_tg else 0.0

    return {
        "columnas_deberes": columnas_deberes, "filas_deberes": filas_deberes,
        "promedio_general_deberes": f"{pg_deb:.2f}",
        "columnas_taller_ind": columnas_taller_ind, "filas_taller_ind": filas_taller_ind,
        "promedio_general_taller_ind": f"{pg_ti:.2f}",
        "columnas_taller_grup": columnas_taller_grup, "filas_taller_grup": filas_taller_grup,
        "promedio_general_taller_grup": f"{pg_tg:.2f}",
    }


@staff_member_required(login_url="/admin/login/")
def sabana_asistencia_pizarra(request):
    cursos = CursoBGU.objects.all().order_by("nombre")
    curso_id = request.GET.get("curso", "").strip()
    trimestre_sel = _obtener_trimestre_sabana(request)
    parcial_sel = _norm_parcial(request.GET.get("parcial", "TODOS"), permitir_todos=True)

    curso_actual = cursos.filter(id=int(curso_id)).first() if curso_id.isdigit() else None
    if not curso_actual and cursos.exists():
        curso_actual = cursos.first()

    fechas_asistencia = []
    fechas_pizarra = []
    filas_asistencia = []
    filas_pizarra = []
    promedio_general_asistencia = 0.0
    promedio_general_pizarra = 0.0
    extra_offline = {
        "columnas_deberes": [], "filas_deberes": [], "promedio_general_deberes": "0.00",
        "columnas_taller_ind": [], "filas_taller_ind": [], "promedio_general_taller_ind": "0.00",
        "columnas_taller_grup": [], "filas_taller_grup": [], "promedio_general_taller_grup": "0.00",
    }

    if curso_actual:
        estudiantes = sorted(EstudiantePerfil.objects.filter(curso=curso_actual, retirado=False), key=_clave_orden)
        fechas_asistencia = list(
            RegistroAsistencia.objects.filter(estudiante__curso=curso_actual, trimestre=trimestre_sel)
            .values_list("fecha", flat=True).distinct().order_by("fecha")
        )
        mapa_asist = {
            (a.estudiante_id, a.fecha): a.estado
            for a in RegistroAsistencia.objects.filter(estudiante__curso=curso_actual, trimestre=trimestre_sel)
        }
        porcentajes_curso = []
        for idx, est in enumerate(estudiantes, 1):
            celdas = []
            cnt_p = cnt_f = cnt_a = cnt_j = cnt_fg = 0
            for f in fechas_asistencia:
                val = mapa_asist.get((est.id, f), "-")
                celdas.append(val)
                if val == "P":
                    cnt_p += 1
                elif val == "F":
                    cnt_f += 1
                elif val == "A":
                    cnt_a += 1
                elif val == "J":
                    cnt_j += 1
                elif val == "FG":
                    cnt_fg += 1
            marcadas = cnt_p + cnt_f + cnt_a + cnt_j + cnt_fg
            asistidas = cnt_p * 1.0 + cnt_j * 0.9 + cnt_a * 0.7
            pct = round((asistidas / marcadas) * 100, 1) if marcadas > 0 else 0.0
            if marcadas > 0:
                porcentajes_curso.append(pct)
            filas_asistencia.append({
                "num": idx, "estudiante": est, "retirado": est.retirado, "celdas": celdas,
                "cnt_p": cnt_p, "cnt_f": cnt_f, "cnt_a": cnt_a, "cnt_j": cnt_j, "cnt_fg": cnt_fg,
                "marcadas": marcadas, "porcentaje": pct,
            })
        if porcentajes_curso:
            promedio_general_asistencia = round(sum(porcentajes_curso) / len(porcentajes_curso), 1)

        fechas_pizarra = list(
            RegistroPizarra.objects.filter(estudiante__curso=curso_actual, trimestre=trimestre_sel)
            .values_list("fecha", flat=True).distinct().order_by("fecha")
        )
        mapa_piz = {
            (p.estudiante_id, p.fecha): p
            for p in RegistroPizarra.objects.filter(estudiante__curso=curso_actual, trimestre=trimestre_sel)
        }
        promedios_curso = []
        for idx, est in enumerate(estudiantes, 1):
            celdas, notas = [], []
            for f in fechas_pizarra:
                reg = mapa_piz.get((est.id, f))
                if reg:
                    val = float(reg.nota_cuanti)
                    notas.append(val)
                    celdas.append(_fmt_num(val))
                else:
                    celdas.append(None)
            tiene = bool(notas)
            prom = round(sum(notas) / len(notas), 2) if tiene else 0.0
            if tiene:
                promedios_curso.append(prom)
            filas_pizarra.append({
                "num": idx, "estudiante": est, "retirado": est.retirado, "celdas": celdas,
                "cantidad_notas": len(notas), "tiene_notas": tiene,
                "promedio": f"{prom:.2f}" if tiene else "-", "promedio_num": prom,
            })
        if promedios_curso:
            promedio_general_pizarra = round(sum(promedios_curso) / len(promedios_curso), 2)

        extra_offline = _construir_datos_offline_curso(curso_actual, estudiantes, trimestre_sel, parcial_sel)

    context = {
        "cursos": cursos,
        "curso_actual": curso_actual,
        "trimestre_sel": trimestre_sel,
        "trimestre_label": TRIMESTRE_LABELS.get(trimestre_sel, f"{trimestre_sel} Trimestre"),
        "parcial_sel": parcial_sel,
        "fechas_asistencia": fechas_asistencia,
        "filas_asistencia": filas_asistencia,
        "fechas_pizarra": fechas_pizarra,
        "filas_pizarra": filas_pizarra,
        "promedio_general_asistencia": promedio_general_asistencia,
        "promedio_general_pizarra": f"{promedio_general_pizarra:.2f}",
    }
    context.update(extra_offline)
    return render(request, "cursos/sabana_asistencia.html", context)


@staff_member_required(login_url="/admin/login/")
def exportar_sabana_csv(request):
    curso_id = request.GET.get("curso", "").strip()
    tipo = request.GET.get("tipo", "consolidado").strip().lower()
    curso = CursoBGU.objects.filter(id=int(curso_id)).first() if curso_id.isdigit() else None
    trimestre_sel = _obtener_trimestre_sabana(request)
    parcial_sel = _norm_parcial(request.GET.get("parcial", "TODOS"), permitir_todos=True)

    response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    nombre_curso = curso.nombre.replace(" ", "_").replace('"', "") if curso else "Curso"
    suf_par = f"_{parcial_sel}" if parcial_sel != "TODOS" and tipo in ("deberes", "talleres_ind", "talleres_grup", "consolidado") else ""
    response["Content-Disposition"] = f'attachment; filename="{trimestre_sel}_Trimestre{suf_par}_{tipo.upper()}_{nombre_curso}.csv"'
    writer = csv.writer(response, delimiter=";")
    if not curso:
        return response

    estudiantes = sorted(EstudiantePerfil.objects.filter(curso=curso, retirado=False), key=_clave_orden)
    fechas_asist = list(
        RegistroAsistencia.objects.filter(estudiante__curso=curso, trimestre=trimestre_sel)
        .values_list("fecha", flat=True).distinct().order_by("fecha")
    )
    mapa_asist = {
        (a.estudiante_id, a.fecha): a.estado
        for a in RegistroAsistencia.objects.filter(estudiante__curso=curso, trimestre=trimestre_sel)
    }
    fechas_piz = list(
        RegistroPizarra.objects.filter(estudiante__curso=curso, trimestre=trimestre_sel)
        .values_list("fecha", flat=True).distinct().order_by("fecha")
    )
    mapa_piz = {
        (p.estudiante_id, p.fecha): float(p.nota_cuanti)
        for p in RegistroPizarra.objects.filter(estudiante__curso=curso, trimestre=trimestre_sel)
    }

    if tipo == "asistencia":
        writer.writerow(
            ["N\u00b0", "Apellidos y Nombres", "C\u00e9dula"]
            + [f.strftime("%d/%m/%Y") for f in fechas_asist]
            + ["P", "F", "A", "J", "FG (Fuga)", "% Asistencia Trimestral"]
        )
        for idx, est in enumerate(estudiantes, 1):
            fila = [idx, est.nombre_completo, est.cedula]
            cnt_p = cnt_f = cnt_a = cnt_j = cnt_fg = 0
            for f in fechas_asist:
                val = mapa_asist.get((est.id, f), "-")
                fila.append(val)
                if val == "P":
                    cnt_p += 1
                elif val == "F":
                    cnt_f += 1
                elif val == "A":
                    cnt_a += 1
                elif val == "J":
                    cnt_j += 1
                elif val == "FG":
                    cnt_fg += 1
            marcadas = cnt_p + cnt_f + cnt_a + cnt_j + cnt_fg
            asistidas = cnt_p * 1.0 + cnt_j * 0.9 + cnt_a * 0.7
            pct = round((asistidas / marcadas) * 100, 1) if marcadas > 0 else 0.0
            fila.extend([cnt_p, cnt_f, cnt_a, cnt_j, cnt_fg, f"{pct}%".replace(".", ",")])
            writer.writerow(fila)

    elif tipo == "pizarra":
        writer.writerow(
            ["N\u00b0", "Apellidos y Nombres", "C\u00e9dula"]
            + [f.strftime("%d/%m/%Y") for f in fechas_piz]
            + ["N\u00b0 Lecciones", "Promedio Pizarra Trimestral"]
        )
        for idx, est in enumerate(estudiantes, 1):
            fila = [idx, est.nombre_completo, est.cedula]
            notas = []
            for f in fechas_piz:
                if (est.id, f) in mapa_piz:
                    n = mapa_piz[(est.id, f)]
                    notas.append(n)
                    fila.append(f"{n:.2f}".replace(".", ","))
                else:
                    fila.append("-")
            prom = round(sum(notas) / len(notas), 2) if notas else 0.0
            fila.extend([len(notas), f"{prom:.2f}".replace(".", ",") if notas else "-"])
            writer.writerow(fila)

    elif tipo == "deberes":
        datos = _construir_datos_offline_curso(curso, estudiantes, trimestre_sel, parcial_sel)
        cols = datos["columnas_deberes"]
        enc = ["N\u00b0", "Apellidos y Nombres", "C\u00e9dula"]
        enc += [f"{c['fecha'].strftime('%d/%m/%Y')} - {c['titulo']} ({c['parcial']})" for c in cols]
        if parcial_sel == "TODOS":
            enc += ["Prom P1", "Prom P2", "Prom P3"]
        enc += ["N\u00b0 Deberes", f"Promedio ({trimestre_sel if parcial_sel == 'TODOS' else parcial_sel})"]
        writer.writerow(enc)
        for f in datos["filas_deberes"]:
            row = [f["num"], f["estudiante"].nombre_completo, f["estudiante"].cedula]
            row += [f"{c['letra']} ({c['nota']})" if c else "-" for c in f["celdas"]]
            if parcial_sel == "TODOS":
                row += [f["prom_p1"].replace(".", ","), f["prom_p2"].replace(".", ","), f["prom_p3"].replace(".", ",")]
            row += [f["cantidad"], f["promedio"].replace(".", ",")]
            writer.writerow(row)

    elif tipo == "talleres_ind":
        datos = _construir_datos_offline_curso(curso, estudiantes, trimestre_sel, parcial_sel)
        cols = datos["columnas_taller_ind"]
        enc = ["N\u00b0", "Apellidos y Nombres", "C\u00e9dula"]
        enc += [f"{c['fecha'].strftime('%d/%m/%Y')} - {c['titulo']} ({c['parcial']})" for c in cols]
        enc += ["HA", "AT", "NA", "NH", "Suma", f"Promedio ({trimestre_sel if parcial_sel == 'TODOS' else parcial_sel})"]
        writer.writerow(enc)
        for f in datos["filas_taller_ind"]:
            row = [f["num"], f["estudiante"].nombre_completo, f["estudiante"].cedula]
            row += [f"{c['estado']} ({c['nota']})" if c else "-" for c in f["celdas"]]
            row += [f["cnt_ha"], f["cnt_at"], f["cnt_na"], f["cnt_nh"], f["suma_puntos"].replace(".", ","), f["promedio"].replace(".", ",")]
            writer.writerow(row)

    elif tipo == "talleres_grup":
        datos = _construir_datos_offline_curso(curso, estudiantes, trimestre_sel, parcial_sel)
        cols = datos["columnas_taller_grup"]
        enc = ["N\u00b0", "Apellidos y Nombres", "C\u00e9dula"]
        enc += [f"{c['fecha'].strftime('%d/%m/%Y')} - {c['titulo']} ({c['parcial']})" for c in cols]
        enc += ["N\u00b0 Talleres", f"Promedio ({trimestre_sel if parcial_sel == 'TODOS' else parcial_sel})"]
        writer.writerow(enc)
        for f in datos["filas_taller_grup"]:
            row = [f["num"], f["estudiante"].nombre_completo, f["estudiante"].cedula]
            for c in f["celdas"]:
                if c:
                    row.append(f"G{c['grupo']} {c['nota'].replace('.', ',')}{'*' if c['editada'] else ''}")
                else:
                    row.append("-")
            row += [f["cantidad"], f["promedio"].replace(".", ",")]
            writer.writerow(row)

    else:
        datos = _construir_datos_offline_curso(curso, estudiantes, trimestre_sel, parcial_sel)
        deb_by_est = {f["estudiante"].id: f for f in datos["filas_deberes"]}
        ti_by_est = {f["estudiante"].id: f for f in datos["filas_taller_ind"]}
        tg_by_est = {f["estudiante"].id: f for f in datos["filas_taller_grup"]}
        eti = trimestre_sel if parcial_sel == "TODOS" else f"{trimestre_sel}-{parcial_sel}"
        writer.writerow([
            "N\u00b0", "Apellidos y Nombres", "C\u00e9dula",
            "P", "F", "A", "J", "FG", "% Asistencia Trimestral",
            "N\u00b0 Pizarras", "Promedio Pizarra Trimestral",
            f"N\u00b0 Deberes ({eti})", f"Promedio Deberes ({eti})",
            f"T. Ind HA/AT/NA/NH ({eti})", f"Promedio T. Ind ({eti})",
            f"N\u00b0 T. Grupales ({eti})", f"Promedio T. Grup ({eti})",
        ])
        for idx, est in enumerate(estudiantes, 1):
            cnt_p = cnt_f = cnt_a = cnt_j = cnt_fg = 0
            for f in fechas_asist:
                val = mapa_asist.get((est.id, f))
                if val == "P":
                    cnt_p += 1
                elif val == "F":
                    cnt_f += 1
                elif val == "A":
                    cnt_a += 1
                elif val == "J":
                    cnt_j += 1
                elif val == "FG":
                    cnt_fg += 1
            marcadas = cnt_p + cnt_f + cnt_a + cnt_j + cnt_fg
            asistidas = cnt_p * 1.0 + cnt_j * 0.9 + cnt_a * 0.7
            pct = round((asistidas / marcadas) * 100, 1) if marcadas > 0 else 0.0
            notas = [mapa_piz[(est.id, f)] for f in fechas_piz if (est.id, f) in mapa_piz]
            prom_piz = round(sum(notas) / len(notas), 2) if notas else 0.0
            fd = deb_by_est[est.id]
            ft = ti_by_est[est.id]
            fg = tg_by_est[est.id]
            writer.writerow([
                idx, est.nombre_completo, est.cedula,
                cnt_p, cnt_f, cnt_a, cnt_j, cnt_fg, f"{pct}%".replace(".", ","),
                len(notas), f"{prom_piz:.2f}".replace(".", ",") if notas else "-",
                fd["cantidad"], fd["promedio"].replace(".", ","),
                f"{ft['cnt_ha']}/{ft['cnt_at']}/{ft['cnt_na']}/{ft['cnt_nh']}",
                ft["promedio"].replace(".", ","),
                fg["cantidad"], fg["promedio"].replace(".", ","),
            ])

    return response
'''

HTML_OFFLINE_CODE = r'''<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>Control de Clase (Offline) - U.E. Dr. Enrique Noboa</title>
<link rel="preconnect" href="https://cdn.tailwindcss.com" crossorigin>
<script src="https://cdn.tailwindcss.com"></script>
<style>
  html, body { max-width: 100vw; overflow-x: hidden; -webkit-text-size-adjust: 100%; font-size: 16px; }
  html, body, input, select, textarea, button { touch-action: manipulation; }
  button { min-height: 44px; }
  select, input[type="text"], input[type="date"], input[type="number"] { min-height: 42px; transition: none !important; }
  .tab-btn { min-height: 52px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; line-height: 1.05; }
  .asist-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 0.45rem; }
  .asist-grid > button:nth-child(1),
  .asist-grid > button:nth-child(2),
  .asist-grid > button:nth-child(3) { grid-column: span 2 / span 2; }
  .asist-grid > button:nth-child(4),
  .asist-grid > button:nth-child(5) { grid-column: span 3 / span 3; }
  @media (min-width: 640px) {
    .asist-grid { grid-template-columns: repeat(5, minmax(0, 1fr)); }
    .asist-grid > button:nth-child(n) { grid-column: auto; }
  }
  .btn-touch-lg { min-height: 50px; display: inline-flex; flex-direction: column; align-items: center; justify-content: center; line-height: 1.1; }
  .nom-1fila { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  @media (max-width: 768px) {
    [class*="backdrop-blur"] { -webkit-backdrop-filter: none !important; backdrop-filter: none !important; }
  }
</style>
</head>
<body class="bg-slate-950 text-slate-100 min-h-screen pb-32">
  <div class="max-w-3xl mx-auto px-2.5 sm:px-4 py-3 sm:py-4">
    <div class="bg-gradient-to-r from-slate-900 via-blue-950 to-slate-900 border border-blue-800/60 rounded-2xl p-3 sm:p-4 mb-3 shadow-xl">
      <div class="flex items-center justify-between gap-2">
        <div class="min-w-0">
          <p class="text-[10px] font-extrabold tracking-widest text-amber-400 uppercase truncate">U.E. T&eacute;cnica &ldquo;Dr. Enrique Noboa&rdquo;</p>
          <h1 class="text-base sm:text-lg font-black text-white leading-tight">&#128241; Control de Clase <span class="text-cyan-300 font-bold text-xs sm:text-sm">Offline</span></h1>
        </div>
        <span id="badgeConexion" class="shrink-0 px-2.5 py-1 rounded-full text-[11px] font-extrabold bg-emerald-950 text-emerald-300 border border-emerald-700 whitespace-nowrap">&#128994; En l&iacute;nea</span>
      </div>

      <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 mt-3">
        <div class="col-span-2 sm:col-span-1">
          <label class="block text-[10px] font-bold uppercase text-slate-400 mb-0.5">Curso</label>
          <select id="selectCurso" onchange="alCambiarContexto()" class="w-full bg-slate-950 border border-slate-700 rounded-xl px-2.5 py-1.5 text-sm font-bold text-white"></select>
        </div>
        <div>
          <label class="block text-[10px] font-bold uppercase text-slate-400 mb-0.5">Fecha</label>
          <input type="date" id="inputFecha" onchange="alCambiarContexto()" class="w-full bg-slate-950 border border-slate-700 rounded-xl px-2.5 py-1.5 text-sm font-bold text-white">
        </div>
        <div>
          <label class="block text-[10px] font-bold uppercase text-slate-400 mb-0.5">Trimestre</label>
          <select id="selectTrimestre" onchange="alCambiarContexto()" class="w-full bg-slate-950 border border-cyan-700/80 rounded-xl px-2 py-1.5 text-sm font-bold text-cyan-200">
            <option value="I">I Trim.</option>
            <option value="II">II Trim.</option>
            <option value="III">III Trim.</option>
          </select>
        </div>
        <div class="col-span-2 sm:col-span-1">
          <label class="block text-[10px] font-bold uppercase text-slate-400 mb-0.5">Parcial</label>
          <select id="selectParcial" onchange="alCambiarContexto()" class="w-full bg-slate-950 border border-indigo-600/80 rounded-xl px-2.5 py-1.5 text-sm font-bold text-indigo-200">
            <option value="P1">Parcial 1 (P1)</option>
            <option value="P2">Parcial 2 (P2)</option>
            <option value="P3">Parcial 3 (P3)</option>
          </select>
        </div>
      </div>

      <div class="grid grid-cols-5 gap-1.5 mt-3">
        <button type="button" id="tab_asistencia" onclick="cambiarModo('asistencia')" class="tab-btn rounded-xl text-[11px] font-extrabold bg-cyan-600 text-white shadow cursor-pointer"><span class="text-base leading-none">&#128203;</span><span>Asist.</span></button>
        <button type="button" id="tab_pizarra" onclick="cambiarModo('pizarra')" class="tab-btn rounded-xl text-[11px] font-extrabold bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer"><span class="text-base leading-none">&#9999;&#65039;</span><span>Pizarra</span></button>
        <button type="button" id="tab_deberes" onclick="cambiarModo('deberes')" class="tab-btn rounded-xl text-[11px] font-extrabold bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer"><span class="text-base leading-none">&#128218;</span><span>Deberes</span></button>
        <button type="button" id="tab_taller_ind" onclick="cambiarModo('taller_ind')" class="tab-btn rounded-xl text-[11px] font-extrabold bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer"><span class="text-base leading-none">&#128221;</span><span>T. Ind.</span></button>
        <button type="button" id="tab_taller_grp" onclick="cambiarModo('taller_grp')" class="tab-btn rounded-xl text-[11px] font-extrabold bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer"><span class="text-base leading-none">&#128101;</span><span>T. Grup.</span></button>
      </div>
    </div>

    <div class="flex items-center gap-2 mb-2.5">
      <input type="text" id="buscarAlumno" oninput="filtrarConDebounce()" autocorrect="off" spellcheck="false" placeholder="Filtrar estudiante por nombre..." class="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-sm text-white flex-1 min-w-0">
      <button type="button" id="btnTodosP" onclick="alternarTodosPresentes()" class="bg-emerald-700 hover:bg-emerald-600 text-white font-extrabold px-3 py-2 rounded-xl text-xs whitespace-nowrap cursor-pointer shrink-0">&#9989; Todos (P)</button>
      <button type="button" id="btnTodosHA" onclick="alternarTodosHA()" class="hidden bg-teal-700 hover:bg-teal-600 text-white font-extrabold px-3 py-2 rounded-xl text-xs whitespace-nowrap cursor-pointer shrink-0">&#9989; Todos (HA)</button>
    </div>

    <div id="ayuda_asistencia" class="bg-cyan-950/35 border border-cyan-800/60 rounded-xl px-3 py-2 mb-3 text-xs text-cyan-200 leading-snug">
      &#128161; Toca <strong>P</strong> (Presente), <strong>A</strong> (Atraso), <strong>J</strong> (Justificado), <strong>F</strong> (Falta) o <strong>FG</strong> (Fuga). Al marcar <strong>FG</strong> se activa la <strong>Esquela de Fuga</strong> para enviar al Tutor.
    </div>

    <div id="ayuda_pizarra" class="hidden bg-amber-950/40 border border-amber-700/60 rounded-xl px-3 py-2 mb-3 text-xs text-amber-200 leading-snug">
      &#128161; <strong>Varias notas el mismo d&iacute;a:</strong> toca botones r&aacute;pidos o digita (0&ndash;10) y pulsa <strong>OK</strong>. El promedio se calcula solo sin internet.
    </div>

    <div id="ayuda_deberes" class="hidden bg-indigo-950/40 border border-indigo-700/70 rounded-xl p-3 mb-3 text-xs text-indigo-100 space-y-2">
      <div class="flex flex-wrap items-center gap-2">
        <input type="text" id="tituloDeber" oninput="alEditarTituloAct()" placeholder="Ej: Deber #1" class="flex-1 min-w-[140px] bg-slate-950 border border-indigo-600/80 rounded-xl px-2.5 py-1.5 text-sm font-bold text-white">
        <button type="button" onclick="nuevaActividad('deberes')" class="px-3 py-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-black text-xs whitespace-nowrap cursor-pointer">+ Nuevo</button>
      </div>
      <div id="wrapHistDeberes" class="hidden"><select id="histDeberes" onchange="seleccionarActividadHist('deberes', this.value)" class="w-full bg-slate-950 border border-slate-700 rounded-xl px-2.5 py-1 text-xs font-bold text-indigo-200"></select></div>
      <div class="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <span class="text-indigo-200"><strong>A</strong>=10 &middot; <strong>B</strong>=9 &middot; <strong>C</strong>=8 &middot; <strong>D</strong>=7 &middot; <strong>E</strong>=5 &middot; <strong>NP</strong>=0</span>
        <span id="resumenDeberes" class="font-black text-indigo-200 bg-indigo-900/60 px-2 py-0.5 rounded-lg">0 / 0</span>
      </div>
    </div>

    <div id="ayuda_taller_ind" class="hidden bg-teal-950/40 border border-teal-700/70 rounded-xl p-3 mb-3 text-xs text-teal-100 space-y-2">
      <div class="flex flex-wrap items-center gap-2">
        <input type="text" id="tituloTI" oninput="alEditarTituloAct()" placeholder="Ej: Taller Ind. #1" class="flex-1 min-w-[140px] bg-slate-950 border border-teal-600/80 rounded-xl px-2.5 py-1.5 text-sm font-bold text-white">
        <button type="button" onclick="nuevaActividad('taller_ind')" class="px-3 py-1.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white font-black text-xs whitespace-nowrap cursor-pointer">+ Nuevo</button>
      </div>
      <div id="wrapHistTI" class="hidden"><select id="histTI" onchange="seleccionarActividadHist('taller_ind', this.value)" class="w-full bg-slate-950 border border-slate-700 rounded-xl px-2.5 py-1 text-xs font-bold text-teal-200"></select></div>
      <div class="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <span class="text-teal-200"><strong>HA</strong>=10 &middot; <strong>AT</strong>=7 &middot; <strong>NA</strong>=2 &middot; <strong>NH</strong>=0</span>
        <div id="resumenTI" class="flex flex-wrap gap-1 font-extrabold"></div>
      </div>
    </div>

    <div id="ayuda_taller_grp" class="hidden bg-pink-950/40 border border-pink-700/70 rounded-xl p-3 mb-3 text-xs text-pink-100 space-y-2">
      <div class="flex flex-wrap items-center gap-2">
        <input type="text" id="tituloTG" oninput="alEditarTituloAct()" placeholder="Ej: T. Grupal #1" class="flex-1 min-w-[140px] bg-slate-950 border border-pink-600/80 rounded-xl px-2.5 py-1.5 text-sm font-bold text-white">
        <button type="button" onclick="nuevaActividad('taller_grp')" class="px-3 py-1.5 rounded-xl bg-pink-600 hover:bg-pink-500 text-white font-black text-xs whitespace-nowrap cursor-pointer">+ Nuevo</button>
      </div>
      <div id="wrapHistTG" class="hidden"><select id="histTG" onchange="seleccionarActividadHist('taller_grp', this.value)" class="w-full bg-slate-950 border border-slate-700 rounded-xl px-2.5 py-1 text-xs font-bold text-pink-200"></select></div>
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex items-center gap-1.5">
          <span class="font-bold text-pink-200 text-[11px]">De:</span>
          <button type="button" id="btnTam2" onclick="setTamanoGrupo(2)" class="px-3 py-1 rounded-lg bg-slate-900 border border-pink-700 font-black text-white cursor-pointer">2</button>
          <button type="button" id="btnTam3" onclick="setTamanoGrupo(3)" class="px-3 py-1 rounded-lg bg-pink-600 border border-pink-300 font-black text-white cursor-pointer">3</button>
          <button type="button" id="btnTam4" onclick="setTamanoGrupo(4)" class="px-3 py-1 rounded-lg bg-slate-900 border border-pink-700 font-black text-white cursor-pointer">4</button>
        </div>
        <button type="button" onclick="generarGruposTaller()" class="px-3.5 py-1.5 rounded-xl bg-pink-600 hover:bg-pink-500 text-white font-black text-xs cursor-pointer shadow">&#127922; Agrupar al azar</button>
      </div>
      <label class="flex items-center gap-2 text-[11px] font-bold text-pink-100 cursor-pointer">
        <input type="checkbox" id="chkSoloPA" checked class="w-4 h-4 accent-pink-500">
        Solo P/A de hoy (si no tomaste lista, usa todos)
      </label>
      <div id="infoTG" class="text-[11px] text-pink-200/90">Escribe la nota sobre 10 en el grupo y se replica sola. Usa <strong>Indiv.</strong> para ajustar a un estudiante puntual.</div>
    </div>

    <div id="contenedorEstudiantes" class="space-y-2.5"></div>

    <div id="bloque-institucional-esquela" class="mt-5 p-3.5 rounded-2xl bg-slate-900/70 border border-slate-800 text-xs text-slate-300 leading-relaxed space-y-1">
      <p><strong class="text-slate-100">Asignatura:</strong> Matem&aacute;tica &nbsp;|&nbsp; <strong class="text-slate-100">Docente:</strong> MSc. Edwin Lliguipuma</p>
      <p><strong class="text-slate-100">Canal de notificaci&oacute;n (Fuga):</strong> Env&iacute;o v&iacute;a Docente Tutor/a para remitir al Representante Legal / Estudiante.</p>
      <p><strong class="text-slate-100">Horario de atenci&oacute;n a padres de familia:</strong> Siempre los d&iacute;as martes de 13:30 a 14:30 p.m.</p>
    </div>
  </div>

  <div class="fixed bottom-0 inset-x-0 bg-slate-900/95 backdrop-blur border-t border-slate-800 px-3 py-2.5 z-40">
    <div class="max-w-3xl mx-auto flex flex-wrap items-center justify-between gap-2">
      <div class="text-xs leading-tight"><span class="text-slate-400">Pendientes:</span><strong id="contadorPendientes" class="text-amber-400 ml-1">0 registros</strong></div>
      <div class="flex items-center gap-1.5">
        <a id="linkControlTrimestral" href="/docente/sabana-asistencia/" class="bg-slate-800 hover:bg-slate-700 text-cyan-300 font-bold px-2.5 py-2.5 rounded-xl text-xs border border-slate-700 whitespace-nowrap">S&aacute;bana</a>
        <a href="/docente/" class="bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold px-2.5 py-2.5 rounded-xl text-xs border border-slate-700 whitespace-nowrap">Panel</a>
        <button type="button" onclick="sincronizarTodo()" id="btnSync" class="bg-emerald-600 hover:bg-emerald-500 text-white font-extrabold px-3.5 py-2.5 rounded-xl text-xs shadow-lg cursor-pointer whitespace-nowrap">&#128260; Sincronizar</button>
      </div>
    </div>
  </div>

<script>
const CURSOS_DATA = {{ cursos_json|safe }};
const TRIMESTRE_ACTIVO_SRV = "{{ trimestre_activo|default:'III' }}";
const HOY_SRV = "{{ hoy|default:'' }}";

const KEY_ASIST = 'bgu_offline_asistencia_v2';
const KEY_PIZ = 'bgu_offline_pizarra_multi_v2';
const KEY_DEB = 'bgu_offline_deberes_v1';
const KEY_TIND = 'bgu_offline_taller_ind_v1';
const KEY_TGRP = 'bgu_offline_taller_grp_v1';
const KEY_PREFS = 'bgu_offline_prefs_v1';

const ESCALA_DEBERES = { 'A': 10, 'B': 9, 'C': 8, 'D': 7, 'E': 5, 'NP': 0 };
const ORDEN_DEBERES = ['A', 'B', 'C', 'D', 'E', 'NP'];
const CLS_DEBER_ACT = {
  'A': 'bg-emerald-600 text-white border-emerald-300',
  'B': 'bg-green-700 text-white border-green-300',
  'C': 'bg-blue-600 text-white border-blue-300',
  'D': 'bg-amber-500 text-slate-950 border-amber-300',
  'E': 'bg-orange-600 text-white border-orange-300',
  'NP': 'bg-red-600 text-white border-red-300',
};
const ESCALA_TI = { 'HA': 10, 'AT': 7, 'NA': 2, 'NH': 0 };
const DEFS_TI = [
  { cod: 'HA', sub: 'Aula 10', act: 'bg-emerald-600 text-white border-emerald-300' },
  { cod: 'AT', sub: 'Atras. 7', act: 'bg-amber-500 text-slate-950 border-amber-300' },
  { cod: 'NA', sub: 'No hizo 2', act: 'bg-orange-600 text-white border-orange-300' },
  { cod: 'NH', sub: 'No pres. 0', act: 'bg-red-600 text-white border-red-300' },
];

function leerJSON(k, defVal) {
  try { return JSON.parse(localStorage.getItem(k) || JSON.stringify(defVal)); }
  catch (e) { return defVal; }
}

let colaAsistencia = leerJSON(KEY_ASIST, {});
let colaPizarra = leerJSON(KEY_PIZ, {});
let colaDeberes = leerJSON(KEY_DEB, {});
let colaTI = leerJSON(KEY_TIND, {});
let colaTG = leerJSON(KEY_TGRP, {});
let prefs = leerJSON(KEY_PREFS, {});
let modoActual = 'asistencia';
let tamanoGrupoTG = prefs.tamanoGrupoTG || 3;
let timerFiltro = null;

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw-asistencia.js').catch(() => {});
}

function escHtml(s) {
  return String(s === undefined || s === null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function slugCorto(txt) {
  return String(txt || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'act';
}

function ctxActual() {
  const cursoId = parseInt(document.getElementById('selectCurso').value, 10) || 0;
  const fecha = document.getElementById('inputFecha').value || HOY_SRV;
  const trimestre = document.getElementById('selectTrimestre').value || TRIMESTRE_ACTIVO_SRV;
  const parcial = document.getElementById('selectParcial').value || 'P1';
  return { cursoId, fecha, trimestre, parcial, curso: CURSOS_DATA.find(c => c.id === cursoId) || null };
}

function tituloActual(tipo) {
  if (tipo === 'deberes') return (document.getElementById('tituloDeber').value || '').trim() || 'Deber #1';
  if (tipo === 'taller_ind') return (document.getElementById('tituloTI').value || '').trim() || 'Taller Ind. #1';
  return (document.getElementById('tituloTG').value || '').trim() || 'T. Grupal #1';
}

function claveAct(tipo) {
  const { fecha, trimestre, parcial } = ctxActual();
  const tit = tituloActual(tipo);
  return { titulo: tit, clave: `${trimestre}|${parcial}|${fecha}|${slugCorto(tit)}`.slice(0, 64) };
}

function guardarPrefs() {
  const { cursoId, trimestre, parcial } = ctxActual();
  prefs = {
    cursoId, trimestre, parcial, tamanoGrupoTG,
    titDeb: (document.getElementById('tituloDeber').value || '').trim(),
    titTI: (document.getElementById('tituloTI').value || '').trim(),
    titTG: (document.getElementById('tituloTG').value || '').trim(),
  };
  localStorage.setItem(KEY_PREFS, JSON.stringify(prefs));
}

function actualizarLinksBarra() {
  const { cursoId, trimestre, parcial } = ctxActual();
  const lnk = document.getElementById('linkControlTrimestral');
  if (lnk) lnk.href = `/docente/sabana-asistencia/?curso=${cursoId}&trimestre=${encodeURIComponent(trimestre)}&parcial=${encodeURIComponent(parcial)}`;
}

function contarPendientesTG() {
  let n = 0;
  Object.values(colaTG).forEach(ses => {
    if (!ses || !ses.pendiente_sync || !Array.isArray(ses.grupos)) return;
    ses.grupos.forEach(g => (g.miembros || []).forEach(m => { if (m.nota !== null && m.nota !== undefined && m.nota !== '') n++; }));
  });
  return n;
}

function actualizarContador() {
  const total = Object.keys(colaAsistencia).length + Object.keys(colaPizarra).length + Object.keys(colaDeberes).length + Object.keys(colaTI).length + contarPendientesTG();
  const el = document.getElementById('contadorPendientes');
  if (el) el.textContent = `${total} registro${total === 1 ? '' : 's'}`;
}

function guardarStorage() {
  localStorage.setItem(KEY_ASIST, JSON.stringify(colaAsistencia));
  localStorage.setItem(KEY_PIZ, JSON.stringify(colaPizarra));
  localStorage.setItem(KEY_DEB, JSON.stringify(colaDeberes));
  localStorage.setItem(KEY_TIND, JSON.stringify(colaTI));
  localStorage.setItem(KEY_TGRP, JSON.stringify(colaTG));
  actualizarContador();
}

function actualizarEstadoRed() {
  const b = document.getElementById('badgeConexion');
  if (!b) return;
  if (navigator.onLine) {
    b.className = 'shrink-0 px-2.5 py-1 rounded-full text-[11px] font-extrabold bg-emerald-950 text-emerald-300 border border-emerald-700 whitespace-nowrap';
    b.innerHTML = '&#128994; En l&iacute;nea';
  } else {
    b.className = 'shrink-0 px-2.5 py-1 rounded-full text-[11px] font-extrabold bg-amber-950 text-amber-300 border border-amber-700 whitespace-nowrap';
    b.innerHTML = '&#128244; Sin internet';
  }
}
window.addEventListener('online', actualizarEstadoRed);
window.addEventListener('offline', actualizarEstadoRed);

function inicializar() {
  const selC = document.getElementById('selectCurso');
  CURSOS_DATA.forEach(c => {
    const o = document.createElement('option');
    o.value = c.id;
    o.textContent = c.nombre;
    selC.appendChild(o);
  });
  if (prefs.cursoId && CURSOS_DATA.some(c => c.id === prefs.cursoId)) selC.value = String(prefs.cursoId);
  let fInit = HOY_SRV;
  if (!fInit) {
    const h = new Date();
    fInit = `${h.getFullYear()}-${String(h.getMonth() + 1).padStart(2, '0')}-${String(h.getDate()).padStart(2, '0')}`;
  }
  document.getElementById('inputFecha').value = fInit;
  document.getElementById('selectTrimestre').value = ['I', 'II', 'III'].includes(prefs.trimestre) ? prefs.trimestre : (['I', 'II', 'III'].includes(TRIMESTRE_ACTIVO_SRV) ? TRIMESTRE_ACTIVO_SRV : 'III');
  document.getElementById('selectParcial').value = ['P1', 'P2', 'P3'].includes(prefs.parcial) ? prefs.parcial : 'P1';
  document.getElementById('tituloDeber').value = prefs.titDeb || 'Deber #1';
  document.getElementById('tituloTI').value = prefs.titTI || 'Taller Ind. #1';
  document.getElementById('tituloTG').value = prefs.titTG || 'T. Grupal #1';
  setTamanoGrupo(tamanoGrupoTG, true);
  actualizarEstadoRed();
  actualizarLinksBarra();
  actualizarContador();
  actualizarHistoriales();
  renderLista();
}

function alCambiarContexto() { guardarPrefs(); actualizarLinksBarra(); actualizarHistoriales(); renderLista(); }
function alEditarTituloAct() { guardarPrefs(); renderLista(); }
function filtrarConDebounce() { clearTimeout(timerFiltro); timerFiltro = setTimeout(renderLista, 120); }

function cambiarModo(nuevoModo) {
  modoActual = nuevoModo;
  const activos = {
    asistencia: 'tab-btn rounded-xl text-[11px] font-extrabold bg-cyan-600 text-white shadow cursor-pointer',
    pizarra: 'tab-btn rounded-xl text-[11px] font-extrabold bg-amber-500 text-slate-950 shadow cursor-pointer',
    deberes: 'tab-btn rounded-xl text-[11px] font-extrabold bg-indigo-600 text-white shadow cursor-pointer',
    taller_ind: 'tab-btn rounded-xl text-[11px] font-extrabold bg-teal-600 text-white shadow cursor-pointer',
    taller_grp: 'tab-btn rounded-xl text-[11px] font-extrabold bg-pink-600 text-white shadow cursor-pointer',
  };
  const inact = 'tab-btn rounded-xl text-[11px] font-extrabold bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer';
  Object.keys(activos).forEach(k => {
    document.getElementById('tab_' + k).className = (k === nuevoModo) ? activos[k] : inact;
    document.getElementById('ayuda_' + k).classList.toggle('hidden', k !== nuevoModo);
  });
  document.getElementById('btnTodosP').classList.toggle('hidden', nuevoModo !== 'asistencia');
  document.getElementById('btnTodosHA').classList.toggle('hidden', nuevoModo !== 'taller_ind');
  actualizarHistoriales();
  renderLista();
}

function listarActividadesGuardadas(tipo) {
  const { curso, trimestre, parcial } = ctxActual();
  if (!curso) return [];
  const estIds = new Set(curso.estudiantes.map(e => e.id));
  const map = new Map();
  if (tipo === 'deberes' || tipo === 'taller_ind') {
    const cola = (tipo === 'deberes') ? colaDeberes : colaTI;
    Object.values(cola).forEach(it => {
      if (!it || !estIds.has(it.estudiante_id) || it.trimestre !== trimestre || it.parcial !== parcial) return;
      if (!map.has(it.clave)) map.set(it.clave, { clave: it.clave, titulo: it.titulo, fecha: it.fecha });
    });
  } else {
    Object.values(colaTG).forEach(ses => {
      if (!ses || ses.curso_id !== curso.id || ses.trimestre !== trimestre || ses.parcial !== parcial) return;
      if (!map.has(ses.clave)) map.set(ses.clave, { clave: ses.clave, titulo: ses.titulo, fecha: ses.fecha });
    });
  }
  return Array.from(map.values()).sort((a, b) => (b.fecha + b.titulo).localeCompare(a.fecha + a.titulo));
}

function actualizarHistoriales() {
  [
    { tipo: 'deberes', wrap: 'wrapHistDeberes', sel: 'histDeberes' },
    { tipo: 'taller_ind', wrap: 'wrapHistTI', sel: 'histTI' },
    { tipo: 'taller_grp', wrap: 'wrapHistTG', sel: 'histTG' },
  ].forEach(c => {
    const wrap = document.getElementById(c.wrap), sel = document.getElementById(c.sel);
    const lista = listarActividadesGuardadas(c.tipo);
    if (!lista.length) { wrap.classList.add('hidden'); sel.innerHTML = ''; return; }
    wrap.classList.remove('hidden');
    sel.innerHTML = '<option value="">-- Guardados en este parcial (' + lista.length + ') --</option>' +
      lista.map(it => `<option value="${escHtml(it.fecha + '||' + it.titulo)}">${escHtml(it.titulo)} (${escHtml(it.fecha)})</option>`).join('');
  });
}

function seleccionarActividadHist(tipo, val) {
  if (!val) return;
  const parts = val.split('||');
  if (parts[0]) document.getElementById('inputFecha').value = parts[0];
  const id = tipo === 'deberes' ? 'tituloDeber' : (tipo === 'taller_ind' ? 'tituloTI' : 'tituloTG');
  document.getElementById(id).value = parts.slice(1).join('||');
  guardarPrefs();
  renderLista();
}

function nuevaActividad(tipo) {
  const lista = listarActividadesGuardadas(tipo);
  const base = tipo === 'deberes' ? 'Deber' : (tipo === 'taller_ind' ? 'Taller Ind.' : 'T. Grupal');
  const inp = document.getElementById(tipo === 'deberes' ? 'tituloDeber' : (tipo === 'taller_ind' ? 'tituloTI' : 'tituloTG'));
  let maxN = lista.length;
  const mc = (inp.value || '').match(/#(\d+)/);
  if (mc) maxN = Math.max(maxN, parseInt(mc[1], 10));
  lista.forEach(it => { const m = String(it.titulo || '').match(/#(\d+)/); if (m) maxN = Math.max(maxN, parseInt(m[1], 10)); });
  inp.value = `${base} #${maxN + 1}`;
  guardarPrefs();
  renderLista();
  inp.focus();
}

function actualizarBotonTodosP() {
  const btn = document.getElementById('btnTodosP');
  const { curso, fecha } = ctxActual();
  if (!btn || !curso || !curso.estudiantes.length) return;
  const todosP = curso.estudiantes.every(e => (colaAsistencia[`${e.id}_${fecha}`] || {}).estado === 'P');
  btn.className = todosP
    ? 'bg-amber-500 hover:bg-amber-400 text-slate-950 font-black px-3 py-2 rounded-xl text-xs whitespace-nowrap cursor-pointer shrink-0 shadow'
    : 'bg-emerald-700 hover:bg-emerald-600 text-white font-extrabold px-3 py-2 rounded-xl text-xs whitespace-nowrap cursor-pointer shrink-0';
  btn.innerHTML = todosP ? '&#10006; Quitar (P)' : '&#9989; Todos (P)';
}

function alternarTodosPresentes() {
  const { curso, fecha, trimestre } = ctxActual();
  if (!curso || !curso.estudiantes.length) return;
  const todosP = curso.estudiantes.every(e => (colaAsistencia[`${e.id}_${fecha}`] || {}).estado === 'P');
  curso.estudiantes.forEach(e => {
    const k = `${e.id}_${fecha}`;
    if (todosP) { if (colaAsistencia[k] && colaAsistencia[k].estado === 'P') delete colaAsistencia[k]; }
    else colaAsistencia[k] = { estudiante_id: e.id, fecha, trimestre, estado: 'P', esquela_enviada: false };
  });
  guardarStorage();
  renderLista();
}

function setAsistencia(estId, estado) {
  const { fecha, trimestre } = ctxActual();
  const k = `${estId}_${fecha}`;
  if ((colaAsistencia[k] || {}).estado === estado) delete colaAsistencia[k];
  else {
    colaAsistencia[k] = { estudiante_id: estId, fecha, trimestre, estado, esquela_enviada: false };
    if (estado === 'FG' && navigator.onLine) registrarFugaInmediataServidor(estId, fecha, trimestre, false);
  }
  guardarStorage();
  renderLista();
}

function registrarFugaInmediataServidor(estId, fecha, trimestre, enviadaWa) {
  fetch('/api/sincronizar-asistencia/', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ trimestre, asistencias: [{ estudiante_id: estId, fecha, trimestre, estado: 'FG', esquela_enviada: enviadaWa }], pizarras: [] }),
  }).catch(() => {});
}

function construirUrlWhatsappFuga(est, cursoNombre, fecha) {
  const p = (fecha || '').split('-');
  const fFmt = p.length === 3 ? `${p[2]}/${p[1]}/${p[0]}` : fecha;
  const msg = 'UNIDAD EDUCATIVA T\u00c9CNICA "DR. ENRIQUE NOBOA" - LA TRONCAL\n'
    + 'ESQUELA DE NOTIFICACI\u00d3N URGENTE POR FUGA DE CLASES\n\n'
    + `Estimado/a Representante Legal de *${est.nombre}* (${cursoNombre}):\n`
    + `Le informamos de manera inmediata que su representado/a registr\u00f3 *FUGA DE CLASES* en la fecha *${fFmt}*.\n\n`
    + 'Solicitamos su presencia o comunicaci\u00f3n urgente con la instituci\u00f3n en un plazo m\u00e1ximo de 24 horas h\u00e1biles.\n'
    + 'Asignatura: Matem\u00e1tica | Docente: MSc. Edwin Lliguipuma.';
  return `https://api.whatsapp.com/send?text=${encodeURIComponent(msg)}`;
}

function marcarEsquelaEnviada(estId) {
  const { fecha, trimestre } = ctxActual();
  const k = `${estId}_${fecha}`;
  if (colaAsistencia[k]) { colaAsistencia[k].esquela_enviada = true; guardarStorage(); }
  if (navigator.onLine) registrarFugaInmediataServidor(estId, fecha, trimestre, true);
}

function agregarNotaPizarra(estId, nota) {
  const num = Number(nota);
  if (isNaN(num) || num < 0 || num > 10) return;
  const { fecha, trimestre } = ctxActual();
  const k = `${estId}_${fecha}`;
  if (!colaPizarra[k]) colaPizarra[k] = { estudiante_id: estId, fecha, trimestre, notas: [] };
  colaPizarra[k].trimestre = trimestre;
  colaPizarra[k].notas.push(Number(num.toFixed(2)));
  guardarStorage();
  renderLista();
}

function agregarNotaDigitada(estId) {
  const inp = document.getElementById(`inpNota_${estId}`);
  if (!inp) return;
  const val = (inp.value || '').replace(',', '.').trim();
  if (!val) return;
  const num = parseFloat(val);
  if (isNaN(num) || num < 0 || num > 10) { alert('Ingresa una nota v\u00e1lida entre 0 y 10.'); return; }
  agregarNotaPizarra(estId, num);
}

function quitarNotaPizarra(estId, idx) {
  const { fecha } = ctxActual();
  const k = `${estId}_${fecha}`;
  if (!colaPizarra[k]) return;
  colaPizarra[k].notas.splice(idx, 1);
  if (!colaPizarra[k].notas.length) delete colaPizarra[k];
  guardarStorage();
  renderLista();
}

function setDeber(estId, letra) {
  const { fecha, trimestre, parcial } = ctxActual();
  const { titulo, clave } = claveAct('deberes');
  const k = `${estId}_${clave}`;
  if (colaDeberes[k] && colaDeberes[k].letra === letra) delete colaDeberes[k];
  else colaDeberes[k] = { estudiante_id: estId, fecha, trimestre, parcial, titulo, clave, letra, nota: ESCALA_DEBERES[letra] };
  guardarStorage();
  actualizarHistoriales();
  renderLista();
}

function setTallerInd(estId, estado) {
  const { fecha, trimestre, parcial } = ctxActual();
  const { titulo, clave } = claveAct('taller_ind');
  const k = `${estId}_${clave}`;
  if (colaTI[k] && colaTI[k].estado === estado) delete colaTI[k];
  else colaTI[k] = { estudiante_id: estId, fecha, trimestre, parcial, titulo, clave, estado, nota: ESCALA_TI[estado] };
  guardarStorage();
  actualizarHistoriales();
  renderLista();
}

function actualizarBotonTodosHA() {
  const btn = document.getElementById('btnTodosHA');
  const { curso } = ctxActual();
  if (!btn || !curso || !curso.estudiantes.length) return;
  const { clave } = claveAct('taller_ind');
  const todosHA = curso.estudiantes.every(e => (colaTI[`${e.id}_${clave}`] || {}).estado === 'HA');
  btn.className = todosHA
    ? 'bg-amber-500 hover:bg-amber-400 text-slate-950 font-black px-3 py-2 rounded-xl text-xs whitespace-nowrap cursor-pointer shrink-0 shadow'
    : 'bg-teal-700 hover:bg-teal-600 text-white font-extrabold px-3 py-2 rounded-xl text-xs whitespace-nowrap cursor-pointer shrink-0';
  btn.innerHTML = todosHA ? '&#10006; Quitar (HA)' : '&#9989; Todos (HA)';
}

function alternarTodosHA() {
  const { curso, fecha, trimestre, parcial } = ctxActual();
  if (!curso || !curso.estudiantes.length) return;
  const { titulo, clave } = claveAct('taller_ind');
  const todosHA = curso.estudiantes.every(e => (colaTI[`${e.id}_${clave}`] || {}).estado === 'HA');
  curso.estudiantes.forEach(e => {
    const k = `${e.id}_${clave}`;
    if (todosHA) { if (colaTI[k] && colaTI[k].estado === 'HA') delete colaTI[k]; }
    else colaTI[k] = { estudiante_id: e.id, fecha, trimestre, parcial, titulo, clave, estado: 'HA', nota: ESCALA_TI['HA'] };
  });
  guardarStorage();
  actualizarHistoriales();
  renderLista();
}

function setTamanoGrupo(tam, noSave) {
  tamanoGrupoTG = tam;
  [2, 3, 4].forEach(n => {
    const b = document.getElementById('btnTam' + n);
    if (!b) return;
    b.className = n === tam
      ? 'px-3 py-1 rounded-lg bg-pink-600 border border-pink-300 font-black text-white cursor-pointer'
      : 'px-3 py-1 rounded-lg bg-slate-900 border border-pink-700 font-black text-white cursor-pointer';
  });
  if (!noSave) guardarPrefs();
}

function _sesKeyTG() {
  const { cursoId, fecha, trimestre, parcial } = ctxActual();
  const { titulo, clave } = claveAct('taller_grp');
  return { sesKey: `${cursoId}_${clave}`, cursoId, fecha, trimestre, parcial, titulo, clave };
}

function _calcularTamanosEquilibrados(total, tam) {
  if (total <= 0) return [];
  if (total <= tam) return [total];
  const sizes = Array(Math.floor(total / tam)).fill(tam);
  const rem = total % tam;
  if (rem === 1 && sizes.length > 0) {
    if (tam === 2) sizes[sizes.length - 1] = 3;
    else { sizes[sizes.length - 1] -= 1; sizes.push(2); }
  } else if (rem >= 2) sizes.push(rem);
  return sizes;
}

function _limpiarNota(val) {
  const s = String(val === undefined || val === null ? '' : val).replace(',', '.').trim();
  if (s === '') return null;
  const num = parseFloat(s);
  return isNaN(num) ? null : Number(Math.max(0, Math.min(10, num)).toFixed(2));
}

function generarGruposTaller() {
  const { curso } = ctxActual();
  if (!curso) return;
  const { sesKey, cursoId, fecha, trimestre, parcial, titulo, clave } = _sesKeyTG();
  const existing = colaTG[sesKey];
  if (existing && Array.isArray(existing.grupos) && existing.grupos.length > 0) {
    const tieneNotas = existing.grupos.some(g => (g.miembros || []).some(m => m.nota !== null && m.nota !== undefined && m.nota !== ''));
    if (tieneNotas && !confirm('Ya hay notas en estos grupos. \u00bfVolver a sortear y borrarlas?')) return;
  }
  let pool = curso.estudiantes.slice();
  let aviso = `${pool.length} est.`;
  if (document.getElementById('chkSoloPA').checked) {
    const hayAsist = pool.some(e => !!colaAsistencia[`${e.id}_${fecha}`]);
    if (hayAsist) {
      pool = pool.filter(e => { const est = (colaAsistencia[`${e.id}_${fecha}`] || {}).estado; return est === 'P' || est === 'A'; });
      aviso = `Solo P/A: ${pool.length} est.`;
    } else {
      aviso = `Sin lista hoy: todos (${pool.length} est.)`;
    }
  }
  if (!pool.length) { alert('No hay estudiantes presentes (P/A) hoy. Desmarca "Solo P/A" o toma asistencia primero.'); return; }
  for (let i = pool.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    const t = pool[i]; pool[i] = pool[j]; pool[j] = t;
  }
  const grupos = [];
  let cursor = 0;
  _calcularTamanosEquilibrados(pool.length, tamanoGrupoTG).forEach((sz, gIdx) => {
    const miembros = pool.slice(cursor, cursor + sz).map(e => ({ estudiante_id: e.id, nombre: e.nombre, nota: null, indiv: false }));
    cursor += sz;
    grupos.push({ num: gIdx + 1, nota_grupo: '', miembros });
  });
  colaTG[sesKey] = { curso_id: cursoId, fecha, trimestre, parcial, titulo, clave, tamano: tamanoGrupoTG, aviso, grupos, pendiente_sync: false };
  guardarStorage();
  actualizarHistoriales();
  renderLista();
}

function _badgeClsTG(notaNum) {
  if (notaNum === null) return 'px-2 py-0.5 rounded-md bg-slate-800 text-slate-400 border border-slate-700 text-xs font-bold shrink-0';
  return notaNum < 7
    ? 'px-2 py-0.5 rounded-md bg-red-950 text-red-300 border border-red-600 text-xs font-black shrink-0'
    : 'px-2 py-0.5 rounded-md bg-emerald-950 text-emerald-300 border border-emerald-600 text-xs font-black shrink-0';
}

function aplicarNotaGrupo(gIdx, rawVal, reRender) {
  const { sesKey } = _sesKeyTG();
  const ses = colaTG[sesKey];
  if (!ses || !ses.grupos[gIdx]) return;
  const g = ses.grupos[gIdx];
  g.nota_grupo = String(rawVal === undefined || rawVal === null ? '' : rawVal);
  const notaNum = _limpiarNota(g.nota_grupo);
  g.miembros.forEach((m, mIdx) => {
    if (!m.indiv) {
      m.nota = notaNum;
      const b = document.getElementById(`tgNota_${gIdx}_${mIdx}`);
      if (b) { b.textContent = notaNum !== null ? notaNum.toFixed(2) : '--'; b.className = _badgeClsTG(notaNum); }
    }
  });
  ses.pendiente_sync = true;
  guardarStorage();
  if (reRender) renderLista();
}

function toggleIndivTG(gIdx, mIdx) {
  const { sesKey } = _sesKeyTG();
  const ses = colaTG[sesKey];
  if (!ses || !ses.grupos[gIdx] || !ses.grupos[gIdx].miembros[mIdx]) return;
  const m = ses.grupos[gIdx].miembros[mIdx];
  m.indiv = !m.indiv;
  if (!m.indiv) m.nota = _limpiarNota(ses.grupos[gIdx].nota_grupo);
  ses.pendiente_sync = true;
  guardarStorage();
  renderLista();
}

function setNotaIndivTG(gIdx, mIdx, rawVal) {
  const { sesKey } = _sesKeyTG();
  const ses = colaTG[sesKey];
  if (!ses || !ses.grupos[gIdx] || !ses.grupos[gIdx].miembros[mIdx]) return;
  const m = ses.grupos[gIdx].miembros[mIdx];
  const notaNum = _limpiarNota(rawVal);
  m.nota = notaNum;
  const b = document.getElementById(`tgNota_${gIdx}_${mIdx}`);
  if (b) { b.textContent = notaNum !== null ? notaNum.toFixed(2) : '--'; b.className = _badgeClsTG(notaNum); }
  ses.pendiente_sync = true;
  guardarStorage();
}

function moverEstudianteTG(gIdx, mIdx, destIdxStr) {
  const destIdx = parseInt(destIdxStr, 10);
  if (isNaN(destIdx) || destIdx === gIdx) return;
  const { sesKey } = _sesKeyTG();
  const ses = colaTG[sesKey];
  if (!ses || !ses.grupos[gIdx] || !ses.grupos[destIdx]) return;
  const mov = ses.grupos[gIdx].miembros.splice(mIdx, 1)[0];
  if (!mov) return;
  if (!mov.indiv) mov.nota = _limpiarNota(ses.grupos[destIdx].nota_grupo);
  ses.grupos[destIdx].miembros.push(mov);
  ses.pendiente_sync = true;
  guardarStorage();
  renderLista();
}

function renderTalleresGrupales(filtro, cont) {
  const { sesKey } = _sesKeyTG();
  const ses = colaTG[sesKey];
  const infoEl = document.getElementById('infoTG');
  if (!ses || !Array.isArray(ses.grupos) || !ses.grupos.length) {
    if (infoEl) infoEl.innerHTML = 'Elige <strong>2, 3 o 4</strong> y toca <strong>Agrupar al azar</strong>. Funciona 100% sin internet.';
    cont.innerHTML = '<div class="bg-slate-900 border border-dashed border-pink-700/60 rounded-2xl p-6 text-center text-xs text-slate-300">A&uacute;n no hay grupos formados para este curso, parcial, fecha y t&iacute;tulo.</div>';
    return;
  }
  if (infoEl) {
    const tag = ses.pendiente_sync
      ? '<span class="text-amber-300 font-bold">&bull; Pendiente de sincronizar</span>'
      : '<span class="text-emerald-300 font-bold">&bull; Sincronizado</span>';
    infoEl.innerHTML = `${ses.grupos.length} grupos (${escHtml(ses.aviso || '')}) ${tag}`;
  }
  ses.grupos.forEach((g, gIdx) => {
    if (filtro && !g.miembros.some(m => m.nombre.toLowerCase().includes(filtro))) return;
    const card = document.createElement('div');
    card.className = 'bg-slate-900 border border-pink-800/70 rounded-2xl p-3 space-y-2.5';
    const quick = [10, 9, 8, 7, 6, 5, 2].map(n =>
      `<button type="button" onclick="aplicarNotaGrupo(${gIdx}, '${n}', true)" class="px-2.5 py-1 rounded-lg bg-slate-950 hover:bg-pink-600 border border-slate-700 text-xs font-black text-white cursor-pointer">${n}</button>`
    ).join('');
    const membersHtml = g.miembros.map((m, mIdx) => {
      if (filtro && !m.nombre.toLowerCase().includes(filtro)) return '';
      const hasNota = (m.nota !== null && m.nota !== undefined && m.nota !== '');
      const notaNum = hasNota ? Number(m.nota) : null;
      const notaTxt = hasNota ? notaNum.toFixed(2) : '--';
      const indCls = m.indiv
        ? 'px-2 py-1 rounded-lg bg-amber-500 text-slate-950 font-black text-[11px] cursor-pointer shrink-0'
        : 'px-2 py-1 rounded-lg bg-slate-800 text-slate-200 border border-slate-600 font-bold text-[11px] cursor-pointer shrink-0';
      const optsMov = ses.grupos.map((og, oIdx) => (oIdx === gIdx ? '' : `<option value="${oIdx}">G${og.num}</option>`)).join('');
      const editHtml = m.indiv
        ? `<div class="mt-1.5 flex flex-wrap items-center gap-1.5">
             <span class="text-[11px] text-amber-300 font-bold">Ajuste indiv.:</span>
             <input type="number" inputmode="decimal" step="0.1" min="0" max="10" value="${hasNota ? notaTxt : ''}" oninput="setNotaIndivTG(${gIdx}, ${mIdx}, this.value)" placeholder="0-10" class="w-20 px-2 py-1 rounded-lg bg-slate-950 border border-amber-500 text-xs font-black text-white text-center">
             <button type="button" onclick="setNotaIndivTG(${gIdx}, ${mIdx}, '0'); renderLista();" class="px-2.5 py-1 rounded-lg bg-red-900 text-red-200 border border-red-600 text-[11px] font-black cursor-pointer">0</button>
             ${g.nota_grupo ? `<span class="text-[10px] text-slate-400">Base: ${escHtml(g.nota_grupo)}</span>` : ''}
           </div>` : '';
      return `<div class="bg-slate-950/75 border border-slate-800 rounded-xl px-2.5 py-2">
        <div class="flex items-center justify-between gap-1.5">
          <span class="text-xs sm:text-sm font-bold text-white nom-1fila flex-1 min-w-0">${escHtml(m.nombre)}</span>
          <span id="tgNota_${gIdx}_${mIdx}" class="${_badgeClsTG(notaNum)}">${notaTxt}</span>
          <button type="button" onclick="toggleIndivTG(${gIdx}, ${mIdx})" class="${indCls}" style="min-height:36px;">${m.indiv ? 'Lock*' : 'Indiv.'}</button>
          ${ses.grupos.length > 1 ? `<select onchange="moverEstudianteTG(${gIdx}, ${mIdx}, this.value)" title="Mover" class="bg-slate-900 border border-slate-700 rounded-lg px-1 text-[11px] text-slate-200" style="min-height:36px;"><option value="">&rarr;</option>${optsMov}</select>` : ''}
        </div>${editHtml}</div>`;
    }).join('');
    card.innerHTML = `<div class="flex flex-wrap items-center justify-between gap-2">
      <div class="flex items-center gap-2"><span class="px-2.5 py-1 rounded-xl bg-pink-700 text-white text-xs font-black">GRUPO ${g.num}</span><span class="text-[11px] text-slate-400 font-bold">${g.miembros.length} est.</span></div>
      <div class="flex items-center gap-1.5"><input type="number" inputmode="decimal" step="0.1" min="0" max="10" value="${escHtml(g.nota_grupo || '')}" oninput="aplicarNotaGrupo(${gIdx}, this.value, false)" placeholder="0-10" class="w-20 px-2.5 py-1 rounded-xl bg-slate-950 border-2 border-pink-500 text-sm font-black text-white text-center focus:outline-none"><span class="text-xs text-slate-400 font-bold">/10</span></div>
    </div><div class="flex flex-wrap items-center gap-1.5">${quick}</div><div class="space-y-1.5 pt-1 border-t border-slate-800/80">${membersHtml}</div>`;
    cont.appendChild(card);
  });
}

function renderLista() {
  const { curso, fecha } = ctxActual();
  const filtro = (document.getElementById('buscarAlumno').value || '').trim().toLowerCase();
  const cont = document.getElementById('contenedorEstudiantes');
  cont.innerHTML = '';
  if (!curso) { cont.innerHTML = '<div class="bg-slate-900 border border-slate-800 rounded-2xl p-6 text-center text-sm text-slate-400">No hay cursos disponibles.</div>'; return; }
  if (modoActual === 'asistencia') actualizarBotonTodosP();
  if (modoActual === 'taller_grp') { renderTalleresGrupales(filtro, cont); return; }

  const infoDeb = claveAct('deberes');
  const infoTI = claveAct('taller_ind');
  if (modoActual === 'deberes') {
    const rev = curso.estudiantes.filter(e => !!colaDeberes[`${e.id}_${infoDeb.clave}`]).length;
    document.getElementById('resumenDeberes').textContent = `Revisados: ${rev} / ${curso.estudiantes.length}`;
  }
  if (modoActual === 'taller_ind') {
    actualizarBotonTodosHA();
    const c = { HA: 0, AT: 0, NA: 0, NH: 0 };
    curso.estudiantes.forEach(e => { const st = (colaTI[`${e.id}_${infoTI.clave}`] || {}).estado; if (st && st in c) c[st]++; });
    document.getElementById('resumenTI').innerHTML =
      `<span class="px-1.5 py-0.5 rounded bg-emerald-900 text-emerald-200 border border-emerald-600">HA:${c.HA}</span>` +
      `<span class="px-1.5 py-0.5 rounded bg-amber-900 text-amber-200 border border-amber-600">AT:${c.AT}</span>` +
      `<span class="px-1.5 py-0.5 rounded bg-orange-900 text-orange-200 border border-orange-600">NA:${c.NA}</span>` +
      `<span class="px-1.5 py-0.5 rounded bg-red-900 text-red-200 border border-red-600">NH:${c.NH}</span>`;
  }

  const etiqAsist = {
    'P': { txt: 'Presente', badge: 'bg-emerald-950 text-emerald-300 border-emerald-600' },
    'A': { txt: 'Atraso', badge: 'bg-amber-950 text-amber-300 border-amber-600' },
    'J': { txt: 'Justif.', badge: 'bg-blue-950 text-blue-300 border-blue-600' },
    'F': { txt: 'Falta', badge: 'bg-red-950 text-red-300 border-red-600' },
    'FG': { txt: 'FUGA', badge: 'bg-rose-950 text-rose-200 border-rose-500 animate-pulse' },
  };

  curso.estudiantes.forEach((est, idx) => {
    if (filtro && !est.nombre.toLowerCase().includes(filtro) && !String(est.cedula || '').includes(filtro)) return;
    const card = document.createElement('div');
    card.className = 'bg-slate-900 border border-slate-800 rounded-2xl p-3';

    if (modoActual === 'asistencia') {
      const actual = (colaAsistencia[`${est.id}_${fecha}`] || {}).estado || '';
      const infoB = etiqAsist[actual];
      const botones = [
        { cod: 'P', sub: 'Pres.', color: 'bg-emerald-600 text-white border-emerald-300' },
        { cod: 'A', sub: 'Atraso', color: 'bg-amber-500 text-slate-950 border-amber-300' },
        { cod: 'J', sub: 'Just.', color: 'bg-blue-600 text-white border-blue-300' },
        { cod: 'F', sub: 'Falta', color: 'bg-red-600 text-white border-red-300' },
        { cod: 'FG', sub: 'Fuga', color: 'bg-rose-600 text-white border-rose-300' },
      ].map(b => `<button type="button" onclick="setAsistencia(${est.id}, '${b.cod}')" class="btn-touch-lg rounded-xl border text-center cursor-pointer ${actual === b.cod ? b.color + ' font-black shadow-lg' : 'bg-slate-950 text-slate-200 border-slate-700 hover:bg-slate-800'}"><div class="text-base font-black">${b.cod}</div><div class="text-[10px] opacity-85 mt-0.5">${b.sub}</div></button>`).join('');
      const fugaHtml = actual === 'FG'
        ? `<div class="mt-2.5 p-2.5 rounded-xl bg-rose-950/60 border border-rose-600/80 space-y-2">
            <div class="flex flex-wrap items-center justify-between gap-1"><span class="text-xs font-black text-rose-200">&#128680; ESQUELA ACTIVADA POR FUGA</span><span class="text-[10px] text-rose-300">${est.telefono ? 'Rep: ' + escHtml(est.telefono) : 'Enviar al Tutor'}</span></div>
            <div class="grid grid-cols-2 gap-2">
              <a href="${construirUrlWhatsappFuga(est, curso.nombre, fecha)}" target="_blank" onclick="marcarEsquelaEnviada(${est.id})" class="text-center bg-emerald-600 hover:bg-emerald-500 text-white font-extrabold py-2 px-2 rounded-xl text-xs shadow">&#128242; Enviar WhatsApp</a>
              <a href="/docente/esquela/imprimir/${est.id}/" target="_blank" onclick="marcarEsquelaEnviada(${est.id})" class="text-center bg-slate-800 hover:bg-slate-700 text-white font-bold py-2 px-2 rounded-xl text-xs border border-slate-600">&#128424; Esquela Oficial</a>
            </div></div>` : '';
      card.innerHTML = `<div class="flex items-center justify-between gap-2"><div class="min-w-0 flex-1"><p class="text-sm sm:text-base font-black text-white nom-1fila">${idx + 1}. ${escHtml(est.nombre)}</p><p class="hidden sm:block text-[11px] font-mono text-slate-400">${escHtml(est.cedula)}</p></div>${infoB ? `<span class="px-2 py-0.5 rounded-full border text-[11px] font-black shrink-0 ${infoB.badge}">${infoB.txt}</span>` : '<span class="text-[11px] text-slate-500 shrink-0">--</span>'}</div><div class="asist-grid mt-2.5 pt-2 border-t border-slate-800/80">${botones}</div>${fugaHtml}`;
    } else if (modoActual === 'pizarra') {
      const regP = colaPizarra[`${est.id}_${fecha}`];
      const notas = regP ? regP.notas : [];
      const prom = notas.length ? (notas.reduce((a, b) => a + b, 0) / notas.length).toFixed(2) : null;
      const chips = notas.map((n, i) => `<button type="button" onclick="quitarNotaPizarra(${est.id}, ${i})" class="px-2 py-0.5 rounded-lg bg-amber-950 text-amber-200 border border-amber-600 text-xs font-extrabold cursor-pointer" style="min-height:32px;">${n} &times;</button>`).join('');
      const btnsN = [10, 9, 8, 7, 6, 5, 2].map(n => `<button type="button" onclick="agregarNotaPizarra(${est.id}, ${n})" class="py-2 rounded-xl bg-slate-950 hover:bg-amber-500 hover:text-slate-950 border border-slate-700 text-sm font-black text-slate-100 cursor-pointer">${n}</button>`).join('');
      card.innerHTML = `<div class="flex items-start justify-between gap-2"><div class="min-w-0 flex-1"><p class="text-sm sm:text-base font-black text-white nom-1fila">${idx + 1}. ${escHtml(est.nombre)}</p><div class="flex flex-wrap items-center gap-1.5 mt-1">${chips || '<span class="text-[11px] text-slate-500">Sin notas hoy</span>'}</div></div>${prom !== null ? `<span class="px-2.5 py-1 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-600 text-xs font-black shrink-0">${prom}</span>` : ''}</div><div class="grid grid-cols-4 sm:grid-cols-7 gap-1.5 mt-2.5 pt-2 border-t border-slate-800/80">${btnsN}</div><div class="flex items-center gap-2 mt-2"><input type="number" inputmode="decimal" id="inpNota_${est.id}" step="0.1" min="0" max="10" placeholder="Otra (0-10)" onkeydown="if(event.key==='Enter'){ event.preventDefault(); agregarNotaDigitada(${est.id}); }" class="flex-1 px-3 py-1.5 rounded-xl bg-slate-950 border border-amber-700/70 text-sm font-bold text-white text-center focus:border-amber-400 focus:outline-none"><button type="button" onclick="agregarNotaDigitada(${est.id})" class="px-5 py-1.5 rounded-xl bg-amber-400 hover:bg-amber-300 text-slate-950 font-black text-sm cursor-pointer border-2 border-yellow-200">OK</button></div>`;
    } else if (modoActual === 'deberes') {
      const actual = (colaDeberes[`${est.id}_${infoDeb.clave}`] || {}).letra || '';
      const btns = ORDEN_DEBERES.map(l => `<button type="button" onclick="setDeber(${est.id}, '${l}')" class="btn-touch-lg rounded-xl border text-center cursor-pointer ${actual === l ? CLS_DEBER_ACT[l] + ' font-black shadow-lg' : 'bg-slate-950 text-slate-200 border-slate-700 hover:bg-slate-800'}"><div class="text-sm font-black">${l}</div><div class="text-[10px] opacity-85 mt-0.5">${ESCALA_DEBERES[l]}</div></button>`).join('');
      card.innerHTML = `<div class="flex items-center justify-between gap-2"><p class="text-sm sm:text-base font-black text-white nom-1fila flex-1 min-w-0">${idx + 1}. ${escHtml(est.nombre)}</p><span class="px-2 py-0.5 rounded-full text-[11px] font-black shrink-0 ${actual ? 'bg-indigo-950 text-indigo-200 border border-indigo-500' : 'text-slate-500'}">${actual ? `${actual} (${ESCALA_DEBERES[actual]})` : '--'}</span></div><div class="grid grid-cols-6 gap-1.5 mt-2.5 pt-2 border-t border-slate-800/80">${btns}</div>`;
    } else if (modoActual === 'taller_ind') {
      const actual = (colaTI[`${est.id}_${infoTI.clave}`] || {}).estado || '';
      const btns = DEFS_TI.map(b => `<button type="button" onclick="setTallerInd(${est.id}, '${b.cod}')" class="btn-touch-lg rounded-xl border text-center cursor-pointer ${actual === b.cod ? b.act + ' font-black shadow-lg' : 'bg-slate-950 text-slate-200 border-slate-700 hover:bg-slate-800'}"><div class="text-sm font-black">${b.cod}</div><div class="text-[10px] opacity-85 mt-0.5">${b.sub}</div></button>`).join('');
      card.innerHTML = `<div class="flex items-center justify-between gap-2"><p class="text-sm sm:text-base font-black text-white nom-1fila flex-1 min-w-0">${idx + 1}. ${escHtml(est.nombre)}</p><span class="px-2 py-0.5 rounded-full text-[11px] font-black shrink-0 ${actual ? 'bg-teal-950 text-teal-200 border border-teal-500' : 'text-slate-500'}">${actual ? `${actual} (${ESCALA_TI[actual]})` : '--'}</span></div><div class="grid grid-cols-4 gap-1.5 mt-2.5 pt-2 border-t border-slate-800/80">${btns}</div>`;
    }
    cont.appendChild(card);
  });
}

async function sincronizarTodo() {
  const { trimestre, parcial } = ctxActual();
  const asistList = Object.values(colaAsistencia);
  const pizList = Object.values(colaPizarra).map(item => ({
    estudiante_id: item.estudiante_id, fecha: item.fecha, trimestre: item.trimestre || trimestre,
    notas: item.notas, nota_cuanti: Number((item.notas.reduce((a, b) => a + b, 0) / item.notas.length).toFixed(2)),
  }));
  const debList = Object.values(colaDeberes);
  const tiList = Object.values(colaTI);
  const tgList = [];
  Object.values(colaTG).forEach(ses => {
    if (!ses || !ses.pendiente_sync || !Array.isArray(ses.grupos)) return;
    ses.grupos.forEach(g => {
      const ng = _limpiarNota(g.nota_grupo);
      (g.miembros || []).forEach(m => {
        if (m.nota !== null && m.nota !== undefined && m.nota !== '') {
          const nVal = Number(Number(m.nota).toFixed(2));
          tgList.push({
            estudiante_id: m.estudiante_id, fecha: ses.fecha, trimestre: ses.trimestre || trimestre,
            parcial: ses.parcial || parcial, titulo: ses.titulo, clave: ses.clave,
            grupo: String(g.num), nota_grupal: (ng !== null ? ng : nVal), nota: nVal, editada_individual: Boolean(m.indiv),
          });
        }
      });
    });
  });

  if (!asistList.length && !pizList.length && !debList.length && !tiList.length && !tgList.length) {
    alert('No hay registros nuevos pendientes por sincronizar.');
    return;
  }
  if (!navigator.onLine) {
    alert('Sin conexi\u00f3n a internet. Tus datos est\u00e1n seguros en el celular; sincroniza cuando tengas se\u00f1al.');
    return;
  }
  const btn = document.getElementById('btnSync');
  btn.disabled = true;
  btn.textContent = 'Sincronizando...';
  try {
    const resp = await fetch('/api/sincronizar-asistencia/', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ trimestre, parcial, asistencias: asistList, pizarras: pizList, deberes: debList, talleres_ind: tiList, talleres_grp: tgList }),
    });
    const data = await resp.json();
    if (data.ok) {
      colaAsistencia = {}; colaPizarra = {}; colaDeberes = {}; colaTI = {};
      Object.values(colaTG).forEach(ses => { if (ses && ses.pendiente_sync) ses.pendiente_sync = false; });
      guardarStorage();
      actualizarHistoriales();
      renderLista();
      alert(data.mensaje);
    } else alert(data.mensaje || 'Error al sincronizar');
  } catch (err) {
    alert('Error de red al sincronizar. Tus datos siguen guardados en el celular.');
  } finally {
    btn.disabled = false;
    btn.innerHTML = '&#128260; Sincronizar';
  }
}

inicializar();
</script>
</body>
</html>
'''


def detect_student_search_fields(models_txt):
    m = re.search(r"class EstudiantePerfil\(.*?\):(.*?)(?=\nclass |\Z)", models_txt, re.S)
    body = m.group(1) if m else ""
    fields = []
    if re.search(r"\bnombre_completo\s*=\s*models\.", body):
        fields.append("estudiante__nombre_completo")
    elif re.search(r"\bapellidos_nombres\s*=\s*models\.", body):
        fields.append("estudiante__apellidos_nombres")
    elif re.search(r"\bapellidos\s*=\s*models\.", body):
        fields.extend(["estudiante__apellidos", "estudiante__nombres"])
    if re.search(r"\bcedula\s*=\s*models\.", body):
        fields.append("estudiante__cedula")
    fields.append("titulo")
    return "(" + ", ".join('"' + x + '"' for x in fields) + ")"


def patch_models():
    p = os.path.join("cursos", "models.py")
    txt = read_text(p)
    m = re.search(r"(?:^|\n)(class RegistroDeberOffline\(models\.Model\):)", txt)
    if not m:
        raise RuntimeError("No se encontro class RegistroDeberOffline en cursos/models.py")
    tail_existing = txt[m.start(1):]
    clases = re.findall(r"^class\s+(\w+)\(", tail_existing, re.M)
    permitidas = {"RegistroDeberOffline", "RegistroTallerIndividualOffline", "RegistroTallerGrupalOffline"}
    extras = [c for c in clases if c not in permitidas]
    if extras:
        raise RuntimeError("Hay clases inesperadas despues de RegistroDeberOffline: " + str(extras))
    prefix = txt[:m.start(1)].rstrip() + "\n\n"
    new_txt = prefix + MODELS_TAIL
    ast.parse(new_txt)
    write_text(p, new_txt, is_py=True)
    return new_txt


def patch_admin(models_txt):
    p = os.path.join("cursos", "admin.py")
    txt = read_text(p)
    search_tuple = detect_student_search_fields(models_txt)
    print("[INFO] search_fields detectados en Admin:", search_tuple)

    # Buscar el bloque agregado para los 3 modelos offline
    pat_imp = re.search(
        r"\nfrom \.models import \(\s*\n\s*RegistroDeberOffline,\s*\n\s*RegistroTallerIndividualOffline,\s*\n\s*RegistroTallerGrupalOffline,\s*\n\)",
        txt,
    )
    pat_reg = re.search(r"\n@admin\.register\(RegistroDeberOffline\)", txt)
    cut = pat_imp.start() if pat_imp else (pat_reg.start() if pat_reg else None)
    if cut is None:
        new_txt = txt.rstrip() + "\n\n" + build_admin_tail(search_tuple)
    else:
        tail = txt[cut:]
        clases = re.findall(r"^class\s+(\w+)\(", tail, re.M)
        permitidas = {
            "RegistroDeberOfflineAdmin",
            "RegistroTallerIndividualOfflineAdmin",
            "RegistroTallerGrupalOfflineAdmin",
        }
        extras = [c for c in clases if c not in permitidas]
        if extras:
            raise RuntimeError("Hay clases inesperadas al final de cursos/admin.py: " + str(extras))
        new_txt = txt[:cut].rstrip() + "\n\n" + build_admin_tail(search_tuple)
    ast.parse(new_txt)
    write_text(p, new_txt, is_py=True)


def rename_sidebar_labels():
    skip_dirs = {".git", "venv", ".venv", "__pycache__", "migrations", "node_modules", "MAT-cursos-BGU"}
    target_asist = os.path.normpath(os.path.join("cursos", "templates", "cursos", "asistencia_offline.html"))
    cambiados = 0
    for root, dirs, files in os.walk("."):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fn in files:
            if ".bak" in fn or fn.startswith("_patch_") or fn.startswith("parche_"):
                continue
            if not (fn.endswith(".html") or fn.endswith(".py")):
                continue
            p = os.path.normpath(os.path.join(root, fn))
            if p == target_asist:
                continue
            txt = read_text(p)
            orig = txt
            # 1) Etiquetas exactas "App Asistencia y Pizarra" / variantes cortas
            txt = re.sub(r"App Asistencia y Pizarra(?:\s*\(Offline\)|\s*Offline)?", "Control de Clase", txt)
            txt = re.sub(r"App Asistencia y Piz\.{0,3}", "Control de Clase", txt)
            # 2) Enlaces HTML hacia asistencia-offline cuyo texto dice "Asistencia y Pizarra"
            txt = re.sub(
                r'(<a\b[^>]*asistencia-offline[^>]*>[^<]*?)Asistencia y Pizarra(?:\s*\(Offline\)|\s*Offline)?',
                r'\1Control de Clase',
                txt,
                flags=re.I,
            )
            if txt != orig:
                write_text(p, txt, is_py=fn.endswith(".py"))
                cambiados += 1
    if not cambiados:
        print("[INFO] No se encontraron etiquetas 'App Asistencia y Pizarra' pendientes en otros archivos.")


def main():
    models_txt = patch_models()
    patch_admin(models_txt)
    ast.parse(VIEWS_ASISTENCIA_CODE)
    write_text(os.path.join("cursos", "views_asistencia.py"), VIEWS_ASISTENCIA_CODE, is_py=True)
    write_text(os.path.join("cursos", "templates", "cursos", "asistencia_offline.html"), HTML_OFFLINE_CODE, is_py=False)
    rename_sidebar_labels()
    print("\n[LISTO] Parche completo aplicado correctamente.")


if __name__ == "__main__":
    main()
