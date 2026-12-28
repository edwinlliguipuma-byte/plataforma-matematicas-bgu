from django import forms
import json
import re
from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from .migracion_modulos import migrar_evaluaciones_sin_sobrescribir
from .models import (
    MuestraSelloFirma,
    CursoBGU,
    EstudiantePerfil,
    Tarea,
    EntregaTarea,
    Evaluacion,
    ResultadoEvaluacion,
    ModuloInteractivo,
    EsquelaIncumplimiento,
    RegistroAsistencia,
    RegistroPizarra,
)

# === INICIO ETIQUETAS SI/NO ADMIN ===
try:
    from django.contrib.admin.templatetags import admin_list as _admin_list_tag
    from django.utils.safestring import mark_safe as _mark_safe_bool

    def _boolean_icon_si_no(field_val):
        if field_val is True:
            return _mark_safe_bool(
                '<span class="badge-bool-si" style="display:inline-flex;align-items:center;gap:6px;'
                'font-weight:700;color:#b91c1c;background:#fee2e2;border:1px solid #fca5a5;'
                'padding:2px 10px;border-radius:999px;font-size:12px;white-space:nowrap;">'
                'SÍ <span style="display:inline-flex;align-items:center;justify-content:center;'
                'width:16px;height:16px;border-radius:50%;background:#dc2626;color:#ffffff;'
                'font-size:11px;line-height:1;">&#10003;</span></span>'
            )
        if field_val is False:
            return _mark_safe_bool(
                '<span class="badge-bool-no" style="display:inline-flex;align-items:center;gap:6px;'
                'font-weight:700;color:#15803d;background:#dcfce7;border:1px solid #86efac;'
                'padding:2px 10px;border-radius:999px;font-size:12px;white-space:nowrap;">'
                'NO <span style="display:inline-flex;align-items:center;justify-content:center;'
                'width:16px;height:16px;border-radius:50%;background:#16a34a;color:#ffffff;'
                'font-size:11px;line-height:1;">&#10005;</span></span>'
            )
        return _mark_safe_bool('<span style="color:#64748b;font-weight:600;">&mdash;</span>')

    _admin_list_tag._boolean_icon = _boolean_icon_si_no
except Exception:
    pass
# === FIN ETIQUETAS SI/NO ADMIN ===


def _render_caja_enlace(ruta_relativa):
    return format_html(
        '<div style="display:flex; flex-wrap:wrap; gap:8px; align-items:center;">'
        '<input type="text" readonly value="{0}" '
        'style="width:320px; max-width:100%; padding:6px 10px; border:1px solid #cbd5e1; border-radius:6px; background:#f8fafc; font-family:monospace; font-size:12px;" '
        'onfocus="this.select();" />'
        '<a href="{0}" target="_blank" style="background:#2563eb; color:#fff; padding:6px 12px; border-radius:6px; font-weight:bold; text-decoration:none; font-size:12px;">Abrir vista alumno</a>'
        '<button type="button" onclick="navigator.clipboard.writeText(window.location.origin + \'{0}\'); this.innerText=\'¡Copiado!\'; setTimeout(()=>this.innerText=\'Copiar link\', 2000);" '
        'style="background:#16a34a; color:#fff; border:none; padding:6px 12px; border-radius:6px; font-weight:bold; cursor:pointer; font-size:12px;">Copiar link</button>'
        "</div>",
        ruta_relativa,
    )


@admin.register(MuestraSelloFirma)
class MuestraSelloFirmaAdmin(admin.ModelAdmin):
    list_select_related = True
    list_display = (
        "nombre",
        "vista_previa_sello",
        "vista_previa_firma",
        "activo",
        "fecha_actualizacion",
    )
    readonly_fields = ("vista_previa_sello", "vista_previa_firma", "fecha_actualizacion")
    exclude = ("sello_base64", "sello_mime", "firma_base64", "firma_mime")

    def vista_previa_sello(self, obj):
        if obj.sello_base64:
            mime = obj.sello_mime or "image/jpeg"
            return format_html(
                '<img src="data:{};base64,{}" style="max-height:90px; border-radius:8px; border:1px solid #cbd5e1;" />',
                mime,
                obj.sello_base64,
            )
        return "Sin imagen de sello"

    vista_previa_sello.short_description = "Vista Previa del Sello"

    def vista_previa_firma(self, obj):
        if obj.firma_base64:
            mime = obj.firma_mime or "image/jpeg"
            return format_html(
                '<img src="data:{};base64,{}" style="max-height:90px; border-radius:8px; border:1px solid #cbd5e1;" />',
                mime,
                obj.firma_base64,
            )
        return "Sin imagen de firma"

    vista_previa_firma.short_description = "Vista Previa de la Firma"


@admin.register(CursoBGU)
class CursoBGUAdmin(admin.ModelAdmin):
    list_select_related = True
    list_display = ("id", "nombre")
    search_fields = ("nombre",)


@admin.register(EstudiantePerfil)
class EstudiantePerfilAdmin(admin.ModelAdmin):
    list_select_related = True
    list_display = ("mostrar_nombre", "cedula", "curso", "estado_estudiante", "telefono_representante")

    def estado_estudiante(self, obj):
        if obj.retirado:
            return format_html(
                '<span style="background:#fee2e2;color:#991b1b;padding:3px 9px;border-radius:999px;font-weight:700;font-size:11px;">{}</span>',
                "RETIRADO",
            )
        return format_html(
            '<span style="background:#dcfce7;color:#166534;padding:3px 9px;border-radius:999px;font-weight:700;font-size:11px;">{}</span>',
            "ACTIVO",
        )

    estado_estudiante.short_description = "Estado"
    estado_estudiante.admin_order_field = "retirado"
    search_fields = (
        "apellidos_nombres",
        "cedula",
        "user__first_name",
        "user__last_name",
        "user__username",
    )
    list_filter = ("curso", "retirado")

    def mostrar_nombre(self, obj):
        return obj.nombre_completo

    mostrar_nombre.short_description = "Apellidos y Nombres"
    mostrar_nombre.admin_order_field = "user__last_name"


@admin.register(Tarea)
class TareaAdmin(admin.ModelAdmin):
    list_select_related = True
    list_display = ("titulo", "tipo_tarea", "curso", "total_sellos_esperados", "fecha_limite", "link_rapido", "enviado")
    list_filter = ("tipo_tarea", "curso")
    search_fields = ("titulo",)
    readonly_fields = ("enlace_directo",)
    actions = ["clonar_2dos", "clonar_3eros"]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "estudiante_muestra":
            obj_id = request.resolver_match.kwargs.get("object_id") if getattr(request, "resolver_match", None) else None
            if obj_id:
                t_obj = Tarea.objects.filter(pk=obj_id).first()
                if t_obj and t_obj.curso_id:
                    kwargs["queryset"] = EstudiantePerfil.objects.filter(curso_id=t_obj.curso_id).order_by("apellidos_nombres")
            else:
                kwargs["queryset"] = EstudiantePerfil.objects.select_related("curso").order_by("curso__nombre", "apellidos_nombres")
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


    def enlace_directo(self, obj):
        if not obj or not obj.pk:
            return "Guarda primero la tarea para generar su enlace."
        ruta = reverse("subir_tarea", args=[obj.pk])
        return _render_caja_enlace(ruta)

    enlace_directo.short_description = "Enlace directo para el estudiante"


    def link_rapido(self, obj):
        if not obj or not obj.pk: return '-'
        from django.utils.html import format_html
        u = reverse("subir_tarea", args=[obj.pk])
        return format_html('<input value="{}" readonly onclick="this.select();document.execCommand(\'copy\')" style="width:150px;font-size:11px">', u)
    link_rapido.short_description = "Enlace rapido"
    def _clonar(self, request, queryset, lvl):
        import re as _r
        CM = Tarea._meta.get_field("curso").related_model
        rx = _r.compile(r'(?:^|\b)(?:2\s*(?:do|\u00b0|\u00ba|\.)?|segundo)(?:\b|$)' if lvl==2 else r'(?:^|\b)(?:3\s*(?:ero|ro|\u00b0|\u00ba|\.)?|tercero)(?:\b|$)', _r.I)
        cs = [c for c in CM.objects.all() if rx.search(str(getattr(c, 'nombre', c)))]
        if not cs: return self.message_user(request, f'No hay cursos de {lvl}do/ero BGU.', level='warning')
        flds = [f.name for f in Tarea._meta.concrete_fields if not f.primary_key and f.name != "curso" and not getattr(f, "auto_now_add", False)]
        n = 0
        for t in queryset:
            d = {k: getattr(t, k) for k in flds}
            for c in cs:
                if not Tarea.objects.filter(titulo=t.titulo, tipo_tarea=t.tipo_tarea, curso=c).exists():
                    Tarea.objects.create(curso=c, **d); n += 1
        self.message_user(request, f'Listo: {n} tareas creadas con enlace individual.')
    def clonar_2dos(self, request, queryset): self._clonar(request, queryset, 2)
    clonar_2dos.short_description = "Clonar a todos los 2dos BGU"
    def clonar_3eros(self, request, queryset): self._clonar(request, queryset, 3)
    clonar_3eros.short_description = "Clonar a todos los 3eros BGU"
@admin.register(EntregaTarea)
class EntregaTareaAdmin(admin.ModelAdmin):
    list_select_related = True
    list_display = (
        "mostrar_estudiante",
        "tarea",
        "nota_calculada",
        "estado_materia",
        "sellos_deberes",
        "sellos_talleres",
        "sellos_atrasados",
        "fecha_envio",
    )
    actions = ["reevaluar_con_ia"]

    @admin.action(description="Re-evaluar entregas seleccionadas con IA")
    def reevaluar_con_ia(self, request, queryset):
        from .views import reevaluar_entrega_individual_ia, _leer_archivos_entrega
        ok = 0
        sin_archivo = 0
        errores = []
        for ent in queryset.select_related('tarea', 'estudiante'):
            if not _leer_archivos_entrega(ent):
                sin_archivo += 1
                continue
            if reevaluar_entrega_individual_ia(ent):
                ok += 1
            else:
                errores.append((ent.observacion_ia or 'Error desconocido')[:140])
        msg = f'Se re-evaluaron {ok} entrega(s) con IA.'
        if sin_archivo:
            msg += f' {sin_archivo} sin archivo en disco (borrado al reiniciar Render; pedir reenvio).'
        if errores:
            msg += f' Motivo: {errores[0]}'
        self.message_user(request, msg)

    list_filter = ("tarea__tipo_tarea", "estudiante__curso", "tarea")
    search_fields = (
        "estudiante__apellidos_nombres",
        "estudiante__user__last_name",
        "estudiante__user__first_name",
        "estudiante__cedula",
        "tarea__titulo",
    )
    readonly_fields = ("fecha_envio",)

    def mostrar_estudiante(self, obj):
        return obj.estudiante.nombre_completo

    mostrar_estudiante.short_description = "Estudiante"


ResultadoEvaluacion._meta.verbose_name = "Evaluación Online"
ResultadoEvaluacion._meta.verbose_name_plural = "Evaluaciones Online"


def _tema_limpio_evaluacion(ev):
    if not ev:
        return "-"
    tit = (ev.titulo or "").strip()
    tit = re.sub(r"^\[(?:m[oó]dulo\s*ia|eis|evaluaci[oó]n\s*ia)\]\s*", "", tit, flags=re.IGNORECASE).strip()
    if ev.curso and ev.curso.nombre:
        sufijo = f" - {ev.curso.nombre}"
        if tit.endswith(sufijo):
            tit = tit[: -len(sufijo)].strip()
    tit = re.sub(r"\s*-\s*(?:1ro|2do|3ro)\s+BGU.*$", "", tit, flags=re.IGNORECASE).strip()
    return tit or (ev.titulo or "-")


class EvaluacionSoloTemaFilter(admin.SimpleListFilter):
    title = "Evaluación Online (Tema)"
    parameter_name = "tema"

    def lookups(self, request, model_admin):
        curso_id = (request.GET.get("estudiante__curso__id__exact") or "").strip()
        qs = Evaluacion.objects.select_related("curso").all().order_by("titulo")
        if curso_id.isdigit():
            qs = qs.filter(curso_id=int(curso_id))

        vistos = set()
        opciones = []
        for ev in qs:
            tema = _tema_limpio_evaluacion(ev)
            clave = tema.upper()
            if clave not in vistos:
                vistos.add(clave)
                opciones.append((tema, tema))
        return opciones

    def queryset(self, request, queryset):
        val = self.value()
        if not val:
            return queryset
        curso_id = (request.GET.get("estudiante__curso__id__exact") or "").strip()
        qs_ev = Evaluacion.objects.select_related("curso").all()
        if curso_id.isdigit():
            qs_ev = qs_ev.filter(curso_id=int(curso_id))
        ids_match = [ev.id for ev in qs_ev if _tema_limpio_evaluacion(ev).upper() == val.upper()]
        return queryset.filter(evaluacion_id__in=ids_match)


@admin.register(ResultadoEvaluacion)
class ResultadoEvaluacionAdmin(admin.ModelAdmin):
    list_display = ("mostrar_estudiante", "mostrar_curso", "mostrar_tema", "nota_obtenida", "fecha_registro", "entregado_atrasado", "justificado_sobre_10")
    list_editable = ("justificado_sobre_10",)
    search_fields = (
        "estudiante__apellidos_nombres",
        "estudiante__user__last_name",
        "estudiante__user__first_name",
        "estudiante__cedula",
    )
    list_filter = ("estudiante__curso", EvaluacionSoloTemaFilter)
    list_select_related = ("estudiante", "estudiante__curso", "estudiante__user", "evaluacion", "evaluacion__curso")
    list_per_page = 50

    def mostrar_estudiante(self, obj):
        return obj.estudiante.nombre_completo

    mostrar_estudiante.short_description = "Estudiante"
    mostrar_estudiante.admin_order_field = "estudiante__apellidos_nombres"

    def mostrar_curso(self, obj):
        return obj.estudiante.curso.nombre if obj.estudiante and obj.estudiante.curso else "-"

    mostrar_curso.short_description = "Curso BGU"
    mostrar_curso.admin_order_field = "estudiante__curso__nombre"

    def mostrar_tema(self, obj):
        return _tema_limpio_evaluacion(obj.evaluacion)

    mostrar_tema.short_description = "Evaluación Online"
    mostrar_tema.admin_order_field = "evaluacion__titulo"


class ModuloInteractivoAdminForm(forms.ModelForm):
    enlace_externo_github = forms.URLField(
        required=False,
        label="Enlace Externo (GitHub Pages / Actividad)",
        help_text="Pega aquí tu link de GitHub Pages (ej. https://edwinlliguipuma-byte.github.io/...). Si lo llenas, el módulo abrirá ese enlace con los datos automáticos del estudiante.",
    )

    class Meta:
        model = ModuloInteractivo
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.contenido_json:
            try:
                data = json.loads(self.instance.contenido_json)
                self.fields["enlace_externo_github"].initial = (data.get("enlace_externo") or "").strip()
            except Exception:
                pass


@admin.register(ModuloInteractivo)
class ModuloInteractivoAdmin(admin.ModelAdmin):
    list_select_related = True
    form = ModuloInteractivoAdminForm
    list_display = ("titulo", "tipo_columna_sabana", "curso", "especialidad", "paralelo", "fecha_creacion", "enlace_enviado")

    @admin.display(boolean=True, description="Enviado")
    def enlace_enviado(self, obj):
        ev = getattr(obj, "evaluacion_vinculada", None)
        return bool(getattr(ev, "enviado", False))

    list_filter = ("curso", "especialidad", "paralelo")
    search_fields = ("titulo", "asignatura")
    readonly_fields = ("enlace_modulo", "evaluacion_vinculada")

    def get_fieldsets(self, request, obj=None):
        fieldsets = list(super().get_fieldsets(request, obj))
        if fieldsets:
            titulo_fs, opts_fs = fieldsets[0]
            campos = list(opts_fs.get("fields", ()))
            if "enlace_externo_github" not in campos:
                campos.append("enlace_externo_github")
                fieldsets[0] = (titulo_fs, {**opts_fs, "fields": tuple(campos)})
        return fieldsets

    def _eliminar_modulo_y_vinculados(self, objs):
        from django.db.models import Q
        eval_ids = set()
        pares = []
        mod_ids = []
        for obj in objs:
            mod_ids.append(obj.pk)
            if getattr(obj, "evaluacion_vinculada_id", None):
                eval_ids.add(obj.evaluacion_vinculada_id)
            tit = (getattr(obj, "titulo", "") or "").strip()
            cid = getattr(obj, "curso_id", None)
            if tit and cid:
                pares.append((tit, cid))
        if mod_ids:
            ModuloInteractivo.objects.filter(pk__in=mod_ids).delete()
        if eval_ids:
            Evaluacion.objects.filter(pk__in=eval_ids).delete()
        for tit, cid in pares:
            if len(tit) >= 5:
                Evaluacion.objects.filter(curso_id=cid).filter(Q(titulo=tit) | Q(titulo__endswith=tit)).delete()
                Tarea.objects.filter(curso_id=cid).filter(Q(titulo=tit) | Q(titulo__endswith=tit)).delete()
            else:
                Evaluacion.objects.filter(curso_id=cid, titulo=tit).delete()
                Tarea.objects.filter(curso_id=cid, titulo=tit).delete()

    def delete_model(self, request, obj):
        self._eliminar_modulo_y_vinculados([obj])

    def delete_queryset(self, request, queryset):
        self._eliminar_modulo_y_vinculados(list(queryset))

    def changelist_view(self, request, extra_context=None):
        try:
            migrar_evaluaciones_sin_sobrescribir()
        except Exception:
            pass
        return super().changelist_view(request, extra_context=extra_context)

    def tipo_columna_sabana(self, obj):
        tit = (obj.evaluacion_vinculada.titulo if obj.evaluacion_vinculada else obj.titulo or "").upper()
        if tit.startswith("[EIS]") or tit.startswith("[MÓDULO IA]") or tit.startswith("[MODULO IA]") or "(EIS)" in tit:
            return format_html(
                '<span style="background:#f1f5f9;color:#475569;padding:3px 9px;border-radius:999px;font-weight:700;font-size:11px;">{}</span>',
                "Histórico (Oculto)",
            )
        return format_html(
            '<span style="background:#e0e7ff;color:#1e40af;padding:3px 9px;border-radius:999px;font-weight:700;font-size:11px;">{}</span>',
            "Evaluación Online",
        )

    tipo_columna_sabana.short_description = "Columna en Sábana"

    def enlace_modulo(self, obj):
        if not obj or not obj.pk:
            return "Guarda primero el módulo."
        ruta = reverse("ver_modulo_interactivo", args=[obj.pk])
        ruta_eval = ruta + "?ir=evaluacion"
        return format_html(
            '<div style="display:flex; flex-direction:column; gap:8px;">'
            '<div><strong style="font-size:11px;color:#334155;">Link Módulo Completo (Pantalla Principal + Datos Automáticos):</strong>{0}</div>'
            '<div><strong style="font-size:11px;color:#6b21a8;">Link Directo a Evaluación (1 solo intento):</strong>{1}</div>'
            "</div>",
            _render_caja_enlace(ruta),
            _render_caja_enlace(ruta_eval),
        )

    enlace_modulo.short_description = "Enlace directo del Módulo Interactivo"

    def save_model(self, request, obj, form, change):
        url_gh = (form.cleaned_data.get("enlace_externo_github") or "").strip()
        try:
            data = json.loads(obj.contenido_json) if obj.contenido_json else {}
        except Exception:
            data = {}

        if url_gh:
            data["es_migrado_externo"] = True
            data["enlace_externo"] = url_gh
            if obj.destreza_indicadores and not data.get("instrucciones"):
                data["instrucciones"] = obj.destreza_indicadores
        else:
            data.pop("enlace_externo", None)
            data["es_migrado_externo"] = False

        obj.contenido_json = json.dumps(data, ensure_ascii=False)
        super().save_model(request, obj, form, change)

        if obj.evaluacion_vinculada:
            tit_actual = (obj.evaluacion_vinculada.titulo or "").strip()
            es_eis = (
                tit_actual.upper().startswith("[EIS]")
                or tit_actual.upper().startswith("[MÓDULO IA]")
                or tit_actual.upper().startswith("[MODULO IA]")
                or "(EIS)" in tit_actual.upper()
            )
            prefijo = "[EIS]" if es_eis else "[Evaluación IA]"
            obj.evaluacion_vinculada.titulo = f"{prefijo} {obj.titulo}"
            obj.evaluacion_vinculada.curso = obj.curso
            if url_gh:
                obj.evaluacion_vinculada.enlace_externo = url_gh
                obj.evaluacion_vinculada.save(update_fields=["titulo", "curso", "enlace_externo"])
            else:
                obj.evaluacion_vinculada.save(update_fields=["titulo", "curso"])
        else:
            ev = Evaluacion.objects.create(
                titulo=f"[Evaluación IA] {obj.titulo}",
                curso=obj.curso,
                enlace_externo=url_gh or None,
            )
            obj.evaluacion_vinculada = ev
            obj.save(update_fields=["evaluacion_vinculada"])


@admin.register(EsquelaIncumplimiento)
class EsquelaIncumplimientoAdmin(admin.ModelAdmin):
    list_select_related = True
    list_display = (
        "mostrar_estudiante",
        "motivo_principal",
        "plazo_entrega",
        "enviada_whatsapp",
        "fecha_emision",
    )
    list_filter = ("enviada_whatsapp", "estudiante__curso")

    def mostrar_estudiante(self, obj):
        return obj.estudiante.nombre_completo

    mostrar_estudiante.short_description = "Estudiante"


@admin.register(RegistroAsistencia)
class RegistroAsistenciaAdmin(admin.ModelAdmin):
    list_display = ("mostrar_estudiante", "mostrar_curso", "fecha", "estado_etiqueta")
    list_filter = ("estudiante__curso", "fecha", "estado")
    search_fields = (
        "estudiante__apellidos_nombres",
        "estudiante__user__last_name",
        "estudiante__user__first_name",
        "estudiante__cedula",
    )
    list_select_related = ("estudiante", "estudiante__curso", "estudiante__user")
    ordering = ("-fecha", "estudiante__curso__nombre", "estudiante__apellidos_nombres")
    list_per_page = 50

    def mostrar_estudiante(self, obj):
        return obj.estudiante.nombre_completo

    mostrar_estudiante.short_description = "Estudiante"
    mostrar_estudiante.admin_order_field = "estudiante__apellidos_nombres"

    def mostrar_curso(self, obj):
        return obj.estudiante.curso.nombre if obj.estudiante and obj.estudiante.curso else "-"

    mostrar_curso.short_description = "Curso BGU"
    mostrar_curso.admin_order_field = "estudiante__curso__nombre"

    def estado_etiqueta(self, obj):
        cod = (obj.estado or "").strip().upper()
        estilos = {
            "P": ("#dcfce7", "#166534", "Presente (P)"),
            "A": ("#fef3c7", "#92400e", "Atraso (A)"),
            "J": ("#dbeafe", "#1e40af", "Justificado (J)"),
            "F": ("#fee2e2", "#991b1b", "Falta (F)"),
            "FG": ("#ffe4e6", "#9f1239", "Fuga (FG)"),
        }
        bg, fg, label = estilos.get(cod, ("#f1f5f9", "#334155", cod or "-"))
        return format_html(
            '<span style="background:{0};color:{1};padding:3px 9px;border-radius:999px;font-weight:700;font-size:11px;">{2}</span>',
            bg,
            fg,
            label,
        )

    estado_etiqueta.short_description = "Asistencia"
    estado_etiqueta.admin_order_field = "estado"


@admin.register(RegistroPizarra)
class RegistroPizarraAdmin(admin.ModelAdmin):
    list_display = ("mostrar_estudiante", "mostrar_curso", "fecha", "nota_cuanti")
    list_editable = ("nota_cuanti",)
    list_filter = ("estudiante__curso", "fecha")
    search_fields = (
        "estudiante__apellidos_nombres",
        "estudiante__user__last_name",
        "estudiante__user__first_name",
        "estudiante__cedula",
    )
    list_select_related = ("estudiante", "estudiante__curso", "estudiante__user")
    ordering = ("-fecha", "estudiante__curso__nombre", "estudiante__apellidos_nombres")
    list_per_page = 50

    def mostrar_estudiante(self, obj):
        return obj.estudiante.nombre_completo

    mostrar_estudiante.short_description = "Estudiante"
    mostrar_estudiante.admin_order_field = "estudiante__apellidos_nombres"

    def mostrar_curso(self, obj):
        return obj.estudiante.curso.nombre if obj.estudiante and obj.estudiante.curso else "-"

    mostrar_curso.short_description = "Curso BGU"
    mostrar_curso.admin_order_field = "estudiante__curso__nombre"

# === INICIO PORTAL UNICO ADMIN ===
from django.utils.html import format_html as _fmt_p
from django.contrib import messages as _msg_p
from .models import CursoBGU as _CB_P, Tarea as _T_P, ModuloInteractivo as _M_P
def _curso_portal_btn(self, obj):
    p, w = f'/curso/{obj.id}/portal/', f'PORTAL UNICO DE MATEMATICA - {obj.nombre} | Ingresa aqui: '
    jl = f"navigator.clipboard.writeText(location.origin+'{p}');this.innerText='Copiado';setTimeout(()=>this.innerText='Link',1800);"
    jw = f"navigator.clipboard.writeText('{w}'+location.origin+'{p}');this.innerText='WA Copiado';setTimeout(()=>this.innerText='WhatsApp',2000);"
    return _fmt_p('<div style="display:flex;gap:5px;flex-wrap:wrap;"><a href="{}" target="_blank" style="background:#1d4ed8;color:#fff;padding:4px 8px;border-radius:6px;font-weight:700;font-size:11px;text-decoration:none;">Abrir Portal</a><button type="button" onclick="{}" style="background:#0f172a;color:#fff;border:none;padding:4px 8px;border-radius:6px;font-weight:700;font-size:11px;cursor:pointer;">Link</button><button type="button" onclick="{}" style="background:#059669;color:#fff;border:none;padding:4px 8px;border-radius:6px;font-weight:700;font-size:11px;cursor:pointer;">WhatsApp</button></div>', p, jl, jw)
_curso_portal_btn.short_description = 'Enlace Único Fijo (Portal)'
def _acc_dtm(m, r, q):
    n = sum(1 for c in q for tp, lb in [('DEBER','Deberes'),('TALLER','Talleres'),('MATERIA','Materia')] if _T_P.objects.get_or_create(curso=c, tipo_tarea=tp, titulo=f'{lb} — {c.nombre}', defaults={'total_sellos_esperados':10,'enviado':True})[1])
    _msg_p.success(r, f'Listo: se crearon {n} actividades en los cursos seleccionados.')
_acc_dtm.short_description = '⚡ Crear Deberes, Talleres y Materia en cursos seleccionados'
CursoBGUAdmin.enlace_portal_unico = _curso_portal_btn
if 'enlace_portal_unico' not in CursoBGUAdmin.list_display: CursoBGUAdmin.list_display = tuple(CursoBGUAdmin.list_display) + ('enlace_portal_unico',)
CursoBGUAdmin.actions = list(getattr(CursoBGUAdmin, 'actions', None) or []) + [_acc_dtm]
def _acc_hm(m, r, q): _msg_p.success(r, f'🟢 {q.update(habilitado=True)} módulo(s) habilitados.')
_acc_hm.short_description = '🟢 Habilitar módulos seleccionados (Semáforo Verde)'
def _acc_bm(m, r, q): _msg_p.warning(r, f'🔒 {q.update(habilitado=False)} módulo(s) bloqueados (Próximamente).')
_acc_bm.short_description = '🔒 Bloquear módulos seleccionados (Próximamente)'
def _acc_rm(m, r, q):
    cs, cp = list(_CB_P.objects.all()), 0
    for x in q:
        for c in cs:
            if x.curso_id != c.id and not _M_P.objects.filter(curso=c, titulo=x.titulo).exists():
                _M_P.objects.create(titulo=x.titulo, asignatura=x.asignatura, institucion=x.institucion, curso=c, especialidad=x.especialidad, paralelo=x.paralelo, destreza_indicadores=x.destreza_indicadores, tiempo_minutos=x.tiempo_minutos, evaluacion_vinculada=x.evaluacion_vinculada, habilitado=x.habilitado, fecha_limite=x.fecha_limite); cp += 1
    _msg_p.success(r, f'📋 Se replicaron {cp} módulo(s) a los demás cursos.')
_acc_rm.short_description = '📋 Replicar módulo(s) seleccionados a todos los demás cursos'
if 'habilitado' not in ModuloInteractivoAdmin.list_display: ModuloInteractivoAdmin.list_display = tuple(ModuloInteractivoAdmin.list_display) + ('habilitado',)
ModuloInteractivoAdmin.list_editable = tuple(getattr(ModuloInteractivoAdmin, 'list_editable', None) or ()) + ('habilitado',)
ModuloInteractivoAdmin.actions = list(getattr(ModuloInteractivoAdmin, 'actions', None) or []) + [_acc_hm, _acc_bm, _acc_rm]
def _acc_ht(m, r, q): _msg_p.success(r, f'🟢 {q.update(enviado=True)} tarea(s) habilitadas en el portal.')
_acc_ht.short_description = '🟢 Habilitar tareas seleccionadas (Semáforo Verde)'
def _acc_bt(m, r, q): _msg_p.warning(r, f'🔒 {q.update(enviado=False)} tarea(s) bloqueadas (Próximamente).')
_acc_bt.short_description = '🔒 Bloquear tareas seleccionadas (Próximamente)'
def _acc_rt(m, r, q):
    cs, cp = list(_CB_P.objects.all()), 0
    for t in q:
        for c in cs:
            if t.curso_id != c.id and not _T_P.objects.filter(curso=c, tipo_tarea=t.tipo_tarea, titulo=t.titulo).exists():
                _T_P.objects.create(titulo=t.titulo, descripcion=t.descripcion, curso=c, fecha_limite=t.fecha_limite, tipo_tarea=t.tipo_tarea, total_sellos_esperados=t.total_sellos_esperados, enviado=t.enviado); cp += 1
    _msg_p.success(r, f'📋 Se replicaron {cp} tarea(s) a los demás cursos.')
_acc_rt.short_description = '📋 Replicar tarea(s) seleccionadas a todos los demás cursos'
if 'enviado' not in TareaAdmin.list_display: TareaAdmin.list_display = tuple(TareaAdmin.list_display) + ('enviado',)
if 'enviado' not in (getattr(TareaAdmin, 'list_editable', None) or ()): TareaAdmin.list_editable = tuple(getattr(TareaAdmin, 'list_editable', None) or ()) + ('enviado',)
TareaAdmin.actions = list(getattr(TareaAdmin, 'actions', None) or []) + [_acc_ht, _acc_bt, _acc_rt]
def _acc_bm_all(m, r, q):
    tits = list(q.values_list('titulo', flat=True).distinct())
    n = _M_P.objects.filter(titulo__in=tits).update(habilitado=False)
    _msg_p.warning(r, f'\U0001f512 Bloqueado en TODOS los cursos ({n} registros).')
_acc_bm_all.short_description = '\U0001f512 Bloquear en TODOS los 10 cursos (mismo t\u00edtulo)'
def _acc_hm_all(m, r, q):
    tits = list(q.values_list('titulo', flat=True).distinct())
    n = _M_P.objects.filter(titulo__in=tits).update(habilitado=True)
    _msg_p.success(r, f'\U0001f7e2 Habilitado en TODOS los cursos ({n} registros).')
_acc_hm_all.short_description = '\U0001f7e2 Habilitar en TODOS los 10 cursos (mismo t\u00edtulo)'
ModuloInteractivoAdmin.actions = list(getattr(ModuloInteractivoAdmin, 'actions', None) or []) + [_acc_bm_all, _acc_hm_all]
# === PORTAL_LOCK_TOGGLE_ADMIN_V1 ===
def _render_badge_toggle_portal_v2(url, acc):
    from django.utils.html import format_html
    modo = acc["modo"]
    if modo == "locked_expired":
        return format_html(
            '<a href="{}" title="Plazo vencido ({}). Clic para habilitar entrega atrasada sobre 7.00" '
            'style="display:inline-flex;flex-direction:column;align-items:center;gap:2px;padding:5px 11px;'
            'border-radius:10px;background:#fee2e2;border:1.5px solid #dc2626;color:#7f1d1d;'
            'font-weight:800;font-size:11.5px;text-decoration:none;white-space:nowrap;box-shadow:0 1px 3px rgba(0,0,0,.08);">'
            '<span>&#9200; VENCIDO (0.00)</span>'
            '<span style="font-size:9.5px;font-weight:700;color:#b91c1c;">Clic habilitar sobre 7</span>'
            '</a>',
            url, acc["fl_str"],
        )
    if modo == "open_rehab7":
        return format_html(
            '<a href="{}" title="Rehabilitado con tope 7.00. Clic para volver a cerrar con 0.00" '
            'style="display:inline-flex;flex-direction:column;align-items:center;gap:2px;padding:5px 11px;'
            'border-radius:10px;background:#ffedd5;border:1.5px solid #ea580c;color:#7c2d12;'
            'font-weight:800;font-size:11.5px;text-decoration:none;white-space:nowrap;box-shadow:0 1px 3px rgba(0,0,0,.08);">'
            '<span>&#128993; HABILITADO SOBRE 7</span>'
            '<span style="font-size:9.5px;font-weight:700;color:#c2410c;">Tope 7.00 &bull; Clic cerrar</span>'
            '</a>',
            url,
        )
    if modo == "open_ontime":
        return format_html(
            '<a href="{}" title="Habilitado sobre 10.00. Clic para poner candado" '
            'style="display:inline-flex;flex-direction:column;align-items:center;gap:2px;padding:5px 11px;'
            'border-radius:10px;background:#dcfce7;border:1.5px solid #16a34a;color:#14532d;'
            'font-weight:800;font-size:11.5px;text-decoration:none;white-space:nowrap;box-shadow:0 1px 3px rgba(0,0,0,.08);">'
            '<span>&#128994; HABILITADO</span>'
            '<span style="font-size:9.5px;font-weight:600;color:#15803d;">Sobre 10 &bull; Clic candado</span>'
            '</a>',
            url,
        )
    return format_html(
        '<a href="{}" title="Restringido (Proximamente). Clic para habilitar en el portal" '
        'style="display:inline-flex;flex-direction:column;align-items:center;gap:2px;padding:5px 11px;'
        'border-radius:10px;background:#fef3c7;border:1.5px solid #d97706;color:#78350f;'
        'font-weight:800;font-size:11.5px;text-decoration:none;white-space:nowrap;box-shadow:0 1px 3px rgba(0,0,0,.08);">'
        '<span>&#128274; CON CANDADO</span>'
        '<span style="font-size:9.5px;font-weight:600;color:#b45309;">Proximamente &bull; Clic activar</span>'
        '</a>',
        url,
    )
def _instalar_toggle_portal_admin(admin_cls, model_cls, field_name, url_name, label_tipo):
    from django.urls import path, reverse
    from django.shortcuts import get_object_or_404, redirect
    from django.contrib import messages
    from django.http import HttpResponseForbidden
    from cursos.views import _estado_acceso_portal, _set_rehab7_obj
    orig_get_urls = admin_cls.get_urls
    def get_urls_custom(self):
        def toggle_view(request, obj_id):
            if not (request.user.is_active and request.user.is_staff):
                return HttpResponseForbidden("Acceso restringido")
            obj = get_object_or_404(model_cls, pk=obj_id)
            ev_v = getattr(obj, "evaluacion_vinculada", None)
            acc = _estado_acceso_portal(obj, ev_v)
            tit = getattr(obj, "titulo", str(obj))
            cur = getattr(obj, "curso", "")
            if acc["modo"] == "locked_expired":
                setattr(obj, field_name, True)
                upd = [field_name]
                if field_name == "habilitado" and hasattr(obj, "enviado"):
                    obj.enviado = True
                    upd.append("enviado")
                obj.save(update_fields=upd)
                _set_rehab7_obj(obj, True)
                messages.warning(request, f"\U0001f7e1 {label_tipo} '{tit}' ({cur}) REHABILITADO SOBRE 7.00 para entregas atrasadas.")
            elif acc["modo"] == "open_rehab7":
                _set_rehab7_obj(obj, False)
                messages.error(request, f"\u23f0 {label_tipo} '{tit}' ({cur}) CERRADO nuevamente por vencimiento (0.00).")
            else:
                nuevo = not bool(getattr(obj, field_name, False))
                setattr(obj, field_name, nuevo)
                upd = [field_name]
                if field_name == "habilitado" and hasattr(obj, "enviado"):
                    obj.enviado = nuevo
                    upd.append("enviado")
                obj.save(update_fields=upd)
                if nuevo:
                    messages.success(request, f"\U0001f7e2 {label_tipo} '{tit}' ({cur}) HABILITADO sobre 10.00 en el portal.")
                else:
                    messages.warning(request, f"\U0001f512 {label_tipo} '{tit}' ({cur}) puesto CON CANDADO (Proximamente).")
            ref = request.META.get("HTTP_REFERER")
            if ref and "/toggle-portal/" not in ref:
                return redirect(ref)
            return redirect(reverse(f"admin:{model_cls._meta.app_label}_{model_cls._meta.model_name}_changelist"))
        custom = [
            path("<int:obj_id>/toggle-portal/", self.admin_site.admin_view(toggle_view), name=url_name),
        ]
        return custom + orig_get_urls(self)
    def estado_portal_btn(self, obj):
        url = reverse(f"admin:{url_name}", args=[obj.pk])
        ev_v = getattr(obj, "evaluacion_vinculada", None)
        acc = _estado_acceso_portal(obj, ev_v)
        return _render_badge_toggle_portal_v2(url, acc)
    estado_portal_btn.short_description = "ESTADO EN PORTAL (1 CLIC)"
    admin_cls.get_urls = get_urls_custom
    admin_cls.estado_portal_btn = estado_portal_btn
    ld = [c for c in getattr(admin_cls, "list_display", ()) if c not in (field_name, "estado_portal_btn")]
    if field_name == "habilitado" and "enviado" in ld:
        ld = [c for c in ld if c != "enviado"]
    pos = 1 if len(ld) >= 1 else 0
    ld.insert(pos, "estado_portal_btn")
    admin_cls.list_display = tuple(ld)
    le = [c for c in getattr(admin_cls, "list_editable", ()) if c in ld]
    admin_cls.list_editable = tuple(le)
    lf = list(getattr(admin_cls, "list_filter", ()) or ())
    if field_name not in lf:
        lf.insert(0, field_name)
    admin_cls.list_filter = tuple(lf)
_instalar_toggle_portal_admin(TareaAdmin, Tarea, "enviado", "cursos_tarea_toggle_portal", "Tarea / Cuaderno")
_instalar_toggle_portal_admin(ModuloInteractivoAdmin, ModuloInteractivo, "habilitado", "cursos_modulointegrativo_toggle_portal", "Modulo Interactivo")


try:
    from .models import PromedioTrimestralMatematica as _PTMat
    @admin.register(_PTMat)
    class PromedioTrimestralMatematicaAdmin(admin.ModelAdmin):
        list_display = ("orden_excel", "apellidos_nombres", "curso", "trimestre_1", "trimestre_2", "trimestre_3", "promedio_final", "observacion")
        list_filter = ("curso", "observacion")
        search_fields = ("apellidos_nombres",)

        def changelist_view(self, request, extra_context=None):
            if request.method == "GET" and not request.GET.get("nosync"):
                try:
                    from .models import CursoBGU
                    from .promedios_trimestrales import _sincronizar_t3_desde_plataforma
                    cid = request.GET.get("curso__id__exact")
                    qs_c = CursoBGU.objects.filter(pk=cid) if (cid and str(cid).isdigit()) else CursoBGU.objects.all()
                    for _c in qs_c:
                        _sincronizar_t3_desde_plataforma(_c)
                except Exception as _exc:
                    from django.contrib import messages
                    self.message_user(request, f"Aviso sync T3: {_exc}", level=messages.WARNING)
            return super().changelist_view(request, extra_context=extra_context)
except Exception:
    pass

# === REGISTRO ADMIN ETAPA 2 (CONFIGURACION ACADEMICA Y FILTROS TRIMESTRALES) ===
try:
    from .models import ConfiguracionAcademica as _CfgAcad
    @admin.register(_CfgAcad)
    class ConfiguracionAcademicaAdmin(admin.ModelAdmin):
        list_display = ("anio_lectivo", "trimestre_activo", "actualizado_en")
    for _adm_cls, _f_trim in [
        (TareaAdmin, "trimestre"),
        (ModuloInteractivoAdmin, "trimestre"),
        (RegistroAsistenciaAdmin, "trimestre"),
        (RegistroPizarraAdmin, "trimestre"),
        (EntregaTareaAdmin, "tarea__trimestre"),
        (ResultadoEvaluacionAdmin, "evaluacion__trimestre"),
    ]:
        if _f_trim not in getattr(_adm_cls, "list_filter", ()):
            _adm_cls.list_filter = tuple(getattr(_adm_cls, "list_filter", ())) + (_f_trim,)
except Exception:
    pass
from django.contrib import admin

from .models import (
    RegistroDeberOffline,
    RegistroTallerIndividualOffline,
    RegistroTallerGrupalOffline,
)


@admin.register(RegistroDeberOffline)
class RegistroDeberOfflineAdmin(admin.ModelAdmin):
    list_display = (
        "estudiante", "curso_nombre", "trimestre", "parcial",
        "fecha", "titulo", "letra", "nota", "actualizado_en",
    )
    list_filter = ("trimestre", "parcial", "letra", "estudiante__curso", "fecha")
    search_fields = ("estudiante__apellidos_nombres", "estudiante__cedula", "titulo")
    ordering = ("-fecha", "-id")

    def curso_nombre(self, obj):
        return obj.estudiante.curso.nombre
    curso_nombre.short_description = "Curso"


@admin.register(RegistroTallerIndividualOffline)
class RegistroTallerIndividualOfflineAdmin(admin.ModelAdmin):
    list_display = (
        "estudiante", "curso_nombre", "trimestre", "parcial",
        "fecha", "titulo", "estado", "nota", "actualizado_en",
    )
    list_filter = ("trimestre", "parcial", "estado", "estudiante__curso", "fecha")
    search_fields = ("estudiante__apellidos_nombres", "estudiante__cedula", "titulo")
    ordering = ("-fecha", "-id")

    def curso_nombre(self, obj):
        return obj.estudiante.curso.nombre
    curso_nombre.short_description = "Curso"


@admin.register(RegistroTallerGrupalOffline)
class RegistroTallerGrupalOfflineAdmin(admin.ModelAdmin):
    list_display = (
        "estudiante", "curso_nombre", "trimestre", "parcial", "fecha",
        "titulo", "grupo", "nota_grupal", "nota", "editada_individual", "actualizado_en",
    )
    list_filter = ("trimestre", "parcial", "editada_individual", "estudiante__curso", "fecha")
    search_fields = ("estudiante__apellidos_nombres", "estudiante__cedula", "titulo", "grupo")
    ordering = ("-fecha", "-id")

    def curso_nombre(self, obj):
        return obj.estudiante.curso.nombre
    curso_nombre.short_description = "Curso"

# === DESREGISTRAR_MODULOS_NO_USADOS_V1 ===
from django.apps import apps as _apps_quitar_3
for _nombre_m3 in ('MuestraSelloFirma', 'ModuloInteractivo'):
    try:
        _modelo_m3 = _apps_quitar_3.get_model('cursos', _nombre_m3)
        if _modelo_m3 in admin.site._registry:
            admin.site.unregister(_modelo_m3)
    except Exception:
        pass


# ADMIN_EVALUACION_VISIBLE_V1
from cursos.models import Evaluacion as _EvalModel
if not admin.site.is_registered(_EvalModel):
    _eval_fields = {f.name for f in _EvalModel._meta.fields}
    _eval_disp = [c for c in ('id', 'titulo', 'curso', 'trimestre', 'fecha_limite', 'activo') if c in _eval_fields] or ['__str__']
    _eval_filt = [c for c in ('curso', 'trimestre', 'activo') if c in _eval_fields]
    _eval_srch = [c for c in ('titulo',) if c in _eval_fields]
    class _EvaluacionAdminVisible(admin.ModelAdmin):
        list_display = tuple(_eval_disp)
        list_filter = tuple(_eval_filt)
        search_fields = tuple(_eval_srch)
        list_per_page = 100
    admin.site.register(_EvalModel, _EvaluacionAdminVisible)
