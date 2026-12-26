import os, shutil, py_compile

BACKUP_EXT = ".bak_v2_offline"

def read_file(path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        raw = f.read()
    nl = "\r\n" if "\r\n" in raw else "\n"
    return raw.replace("\r\n", "\n"), nl

def backup_once(path):
    bak = path + BACKUP_EXT
    if not os.path.exists(bak):
        shutil.copy2(path, bak)
    return bak

def write_and_compile(path, txt, nl, is_py=True):
    bak = backup_once(path)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(txt.replace("\n", nl))
    if is_py:
        try:
            py_compile.compile(path, doraise=True)
        except Exception:
            shutil.copy2(bak, path)
            raise
    print("[OK] Actualizado: " + path + " (respaldo: " + bak + ")")

def require_once(txt, label, anchor, path):
    cnt = txt.count(anchor)
    if cnt != 1:
        raise RuntimeError(
            "PRECHECK FALLO en " + path + " [" + label + "]: encontrado "
            + str(cnt) + " veces (esperado 1). Ningun archivo fue modificado."
        )

def replace_optional(txt, old, new):
    return txt.replace(old, new, 1) if txt.count(old) == 1 else txt

# 1. cursos/models.py
p_models = os.path.join("cursos", "models.py")
m_txt, m_nl = read_file(p_models)
if "class RegistroActividadOffline(" in m_txt:
    raise RuntimeError("PRECHECK: RegistroActividadOffline ya existe en cursos/models.py.")

m_old_choices = '        ("EP", "Excelente Participaci' + chr(243) + 'n"),'
m_new_choices = (
    '        ("A", "A - Destacado (10.00)"),\n'
    '        ("B", "B - Muy bien (9.00)"),\n'
    '        ("C", "C - Aceptable (7.50)"),\n'
    '        ("D", "D - En proceso (6.00)"),\n'
    '        ("E", "E - Inicial (4.00)"),\n'
    '        ("EP", "Excelente Participaci' + chr(243) + 'n"),'
)
require_once(m_txt, "CALIFICACIONES_CUALI", m_old_choices, p_models)

MODEL_CODE = (
    "\n\nclass RegistroActividadOffline(models.Model):\n"
    "    TIPOS = [\n"
    "        (\"TALLER_IND\", \"Taller Individual\"),\n"
    "        (\"DEBER_SEM\", \"Deber Semanal\"),\n"
    "        (\"TALLER_GRP\", \"Taller Grupal\"),\n"
    "    ]\n"
    "    trimestre = models.CharField(\n"
    "        max_length=5,\n"
    "        choices=TRIMESTRE_CHOICES,\n"
    "        default=trimestre_actual_default,\n"
    "        db_index=True,\n"
    "        verbose_name=\"Trimestre\",\n"
    "    )\n"
    "    estudiante = models.ForeignKey(\n"
    "        EstudiantePerfil,\n"
    "        on_delete=models.CASCADE,\n"
    "        related_name=\"actividades_offline\",\n"
    "    )\n"
    "    tipo = models.CharField(max_length=15, choices=TIPOS, db_index=True)\n"
    "    referencia = models.CharField(\n"
    "        max_length=32,\n"
    "        db_index=True,\n"
    "        help_text=\"Clave unica por tipo (ej: 2026-12-23_T1, 2026-S52, 2026-12-23_G1)\",\n"
    "    )\n"
    "    fecha = models.DateField(verbose_name=\"Fecha de Registro\")\n"
    "    titulo = models.CharField(max_length=120, blank=True, default=\"\")\n"
    "    codigo_cuali = models.CharField(max_length=10, blank=True, default=\"\")\n"
    "    nota_cuanti = models.DecimalField(\n"
    "        max_digits=4,\n"
    "        decimal_places=2,\n"
    "        null=True,\n"
    "        blank=True,\n"
    "    )\n"
    "    grupo_num = models.PositiveSmallIntegerField(null=True, blank=True)\n"
    "    es_excepcion_individual = models.BooleanField(default=False)\n"
    "    actualizado_en = models.DateTimeField(auto_now=True)\n"
    "\n"
    "    class Meta:\n"
    "        unique_together = (\"estudiante\", \"tipo\", \"referencia\")\n"
    "        verbose_name = \"Actividad Offline (Taller/Deber)\"\n"
    "        verbose_name_plural = \"Actividades Offline (Talleres/Deberes)\"\n"
    "        ordering = [\"-fecha\", \"tipo\", \"estudiante\"]\n"
    "\n"
    "    def __str__(self):\n"
    "        val = self.codigo_cuali or (str(self.nota_cuanti) if self.nota_cuanti is not None else \"-\")\n"
    "        return f\"{self.estudiante.nombre_completo} - {self.tipo} [{self.referencia}]: {val}\"\n"
)

# 2. cursos/views_asistencia.py
p_va = os.path.join("cursos", "views_asistencia.py")
va_txt, va_nl = read_file(p_va)
if "def resumen_offline_actividades(" in va_txt:
    raise RuntimeError("PRECHECK: resumen_offline_actividades ya existe en cursos/views_asistencia.py.")

va_old_imp = "    EsquelaIncumplimiento,\n)"
va_new_imp = "    EsquelaIncumplimiento,\n    RegistroActividadOffline,\n)"

va_old_sw = "const CACHE_NAME = 'asistencia-bgu-v9';"
va_new_sw = "const CACHE_NAME = 'asistencia-bgu-v10';"

va_old_cuali = (
    "def _codigo_cuali_desde_nota(nota_num):\n"
    "    entero = int(round(nota_num))\n"
    "    if abs(nota_num - entero) < 0.01 and str(entero) in (\"10\", \"9\", \"8\", \"7\", \"6\", \"5\", \"2\"):\n"
    "        return str(entero)\n"
    "    if nota_num >= 9.0:\n"
    "        return \"EP\"\n"
    "    if nota_num >= 7.5:\n"
    "        return \"BP\"\n"
    "    if nota_num >= 5.5:\n"
    "        return \"DP\"\n"
    "    return \"NP\""
)

va_new_cuali = (
    "ESCALA_LETRAS_OP2 = {\n"
    "    \"A\": 10.0,\n"
    "    \"B\": 9.0,\n"
    "    \"C\": 7.5,\n"
    "    \"D\": 6.0,\n"
    "    \"E\": 4.0,\n"
    "    \"NP\": 0.0,\n"
    "}\n"
    "\n"
    "# Peso de ATR en Talleres Individuales (cambiar a 0.7 si prefieres -30%)\n"
    "PESO_ATRASO_TALLER_IND = 0.8\n"
    "\n"
    "\n"
    "def _codigo_cuali_desde_nota(nota_num):\n"
    "    if nota_num >= 9.5:\n"
    "        return \"A\"\n"
    "    if nota_num >= 8.25:\n"
    "        return \"B\"\n"
    "    if nota_num >= 6.75:\n"
    "        return \"C\"\n"
    "    if nota_num >= 5.0:\n"
    "        return \"D\"\n"
    "    if nota_num >= 2.0:\n"
    "        return \"E\"\n"
    "    return \"NP\""
)

va_old_api_start = (
    "        asistencias = data.get(\"asistencias\", [])\n"
    "        pizarras = data.get(\"pizarras\", [])\n"
    "\n"
    "        total_asist = 0\n"
    "        total_piz = 0\n"
    "        total_fugas_esquela = 0"
)
va_new_api_start = (
    "        asistencias = data.get(\"asistencias\", [])\n"
    "        pizarras = data.get(\"pizarras\", [])\n"
    "        talleres_ind = data.get(\"talleres_ind\", [])\n"
    "        deberes = data.get(\"deberes\", [])\n"
    "        talleres_grp = data.get(\"talleres_grp\", [])\n"
    "\n"
    "        total_asist = 0\n"
    "        total_piz = 0\n"
    "        total_fugas_esquela = 0\n"
    "        total_tind = 0\n"
    "        total_deb = 0\n"
    "        total_tgrp = 0"
)

va_old_piz_save = (
    "                RegistroPizarra.objects.update_or_create(\n"
    "                    estudiante_id=int(est_id),\n"
    "                    fecha=fecha_obj,\n"
    "                    defaults={\n"
    "                        \"codigo_cuali\": _codigo_cuali_desde_nota(nota_num),\n"
    "                        \"nota_cuanti\": Decimal(f\"{nota_num:.2f}\"),\n"
    "                    },\n"
    "                )"
)
va_new_piz_save = (
    "                letra_enviada = (item.get(\"letra\") or \"\").strip().upper()\n"
    "                letras_lista = item.get(\"letras\") if isinstance(item.get(\"letras\"), list) else []\n"
    "                if len(letras_lista) == 1 and str(letras_lista[0]).upper() in ESCALA_LETRAS_OP2:\n"
    "                    cod_cuali_piz = str(letras_lista[0]).upper()\n"
    "                elif letra_enviada in ESCALA_LETRAS_OP2:\n"
    "                    cod_cuali_piz = letra_enviada\n"
    "                else:\n"
    "                    cod_cuali_piz = _codigo_cuali_desde_nota(nota_num)\n"
    "                RegistroPizarra.objects.update_or_create(\n"
    "                    estudiante_id=int(est_id),\n"
    "                    fecha=fecha_obj,\n"
    "                    defaults={\n"
    "                        \"codigo_cuali\": cod_cuali_piz,\n"
    "                        \"nota_cuanti\": Decimal(f\"{nota_num:.2f}\"),\n"
    "                    },\n"
    "                )"
)

va_old_resp = (
    "        extra_fuga = f\" y {total_fugas_esquela} esquela(s) de fuga activada(s)\" if total_fugas_esquela else \"\"\n"
    "        return JsonResponse({\n"
    "            \"ok\": True,\n"
    "            \"mensaje\": f\"Sincronizado correctamente: {total_asist} asistencias, {total_piz} promedios de pizarra{extra_fuga}.\",\n"
    "        })"
)
va_new_resp = (
    "        for item in talleres_ind:\n"
    "            est_id = item.get(\"estudiante_id\")\n"
    "            fecha_str = (item.get(\"fecha\") or \"\").strip()\n"
    "            estado = (item.get(\"estado\") or \"\").strip().upper()\n"
    "            ref = (item.get(\"referencia\") or f\"{fecha_str[:10]}_T1\").strip()[:32]\n"
    "            titulo = (item.get(\"titulo\") or \"\").strip()[:120]\n"
    "            if est_id and fecha_str and estado in (\"SI\", \"ATR\", \"NO\", \"J\"):\n"
    "                fecha_obj = datetime.strptime(fecha_str[:10], \"%Y-%m-%d\").date()\n"
    "                if estado == \"J\":\n"
    "                    nota_dec = None\n"
    "                elif estado == \"SI\":\n"
    "                    nota_dec = Decimal(\"10.00\")\n"
    "                elif estado == \"ATR\":\n"
    "                    nota_dec = Decimal(f\"{PESO_ATRASO_TALLER_IND * 10:.2f}\")\n"
    "                else:\n"
    "                    nota_dec = Decimal(\"0.00\")\n"
    "                RegistroActividadOffline.objects.update_or_create(\n"
    "                    estudiante_id=int(est_id),\n"
    "                    tipo=\"TALLER_IND\",\n"
    "                    referencia=ref,\n"
    "                    defaults={\n"
    "                        \"fecha\": fecha_obj,\n"
    "                        \"titulo\": titulo or f\"Taller Ind. ({fecha_obj.strftime('%d/%m/%Y')})\",\n"
    "                        \"codigo_cuali\": estado,\n"
    "                        \"nota_cuanti\": nota_dec,\n"
    "                        \"grupo_num\": None,\n"
    "                        \"es_excepcion_individual\": False,\n"
    "                    },\n"
    "                )\n"
    "                total_tind += 1\n"
    "\n"
    "        for item in deberes:\n"
    "            est_id = item.get(\"estudiante_id\")\n"
    "            fecha_str = (item.get(\"fecha\") or \"\").strip()\n"
    "            letra = (item.get(\"letra\") or \"\").strip().upper()\n"
    "            ref = (item.get(\"referencia\") or fecha_str[:10]).strip()[:32]\n"
    "            titulo = (item.get(\"titulo\") or \"\").strip()[:120]\n"
    "            if est_id and fecha_str and letra in ESCALA_LETRAS_OP2:\n"
    "                fecha_obj = datetime.strptime(fecha_str[:10], \"%Y-%m-%d\").date()\n"
    "                nota_num = ESCALA_LETRAS_OP2[letra]\n"
    "                RegistroActividadOffline.objects.update_or_create(\n"
    "                    estudiante_id=int(est_id),\n"
    "                    tipo=\"DEBER_SEM\",\n"
    "                    referencia=ref,\n"
    "                    defaults={\n"
    "                        \"fecha\": fecha_obj,\n"
    "                        \"titulo\": titulo or f\"Deber {ref}\",\n"
    "                        \"codigo_cuali\": letra,\n"
    "                        \"nota_cuanti\": Decimal(f\"{nota_num:.2f}\"),\n"
    "                        \"grupo_num\": None,\n"
    "                        \"es_excepcion_individual\": False,\n"
    "                    },\n"
    "                )\n"
    "                total_deb += 1\n"
    "\n"
    "        for item in talleres_grp:\n"
    "            est_id = item.get(\"estudiante_id\")\n"
    "            fecha_str = (item.get(\"fecha\") or \"\").strip()\n"
    "            nota_raw = item.get(\"nota_cuanti\")\n"
    "            ref = (item.get(\"referencia\") or f\"{fecha_str[:10]}_G1\").strip()[:32]\n"
    "            titulo = (item.get(\"titulo\") or \"\").strip()[:120]\n"
    "            grupo_raw = item.get(\"grupo_num\")\n"
    "            es_ind = bool(item.get(\"es_excepcion_individual\", False))\n"
    "            if est_id and fecha_str and nota_raw is not None and str(nota_raw).strip() != \"\":\n"
    "                nota_num = max(0.0, min(10.0, round(float(nota_raw), 2)))\n"
    "                fecha_obj = datetime.strptime(fecha_str[:10], \"%Y-%m-%d\").date()\n"
    "                g_num = int(grupo_raw) if str(grupo_raw or \"\").isdigit() else None\n"
    "                RegistroActividadOffline.objects.update_or_create(\n"
    "                    estudiante_id=int(est_id),\n"
    "                    tipo=\"TALLER_GRP\",\n"
    "                    referencia=ref,\n"
    "                    defaults={\n"
    "                        \"fecha\": fecha_obj,\n"
    "                        \"titulo\": titulo or f\"Taller Grupal ({fecha_obj.strftime('%d/%m/%Y')})\",\n"
    "                        \"codigo_cuali\": _codigo_cuali_desde_nota(nota_num),\n"
    "                        \"nota_cuanti\": Decimal(f\"{nota_num:.2f}\"),\n"
    "                        \"grupo_num\": g_num,\n"
    "                        \"es_excepcion_individual\": es_ind,\n"
    "                    },\n"
    "                )\n"
    "                total_tgrp += 1\n"
    "\n"
    "        partes_msg = []\n"
    "        if total_asist:\n"
    "            partes_msg.append(f\"{total_asist} asistencias\")\n"
    "        if total_piz:\n"
    "            partes_msg.append(f\"{total_piz} pizarra(s)\")\n"
    "        if total_tind:\n"
    "            partes_msg.append(f\"{total_tind} talleres ind.\")\n"
    "        if total_deb:\n"
    "            partes_msg.append(f\"{total_deb} deberes\")\n"
    "        if total_tgrp:\n"
    "            partes_msg.append(f\"{total_tgrp} talleres grup.\")\n"
    "        if total_fugas_esquela:\n"
    "            partes_msg.append(f\"{total_fugas_esquela} esquela(s) de fuga\")\n"
    "        resumen_txt = \", \".join(partes_msg) if partes_msg else \"0 registros\"\n"
    "        return JsonResponse({\n"
    "            \"ok\": True,\n"
    "            \"mensaje\": f\"Sincronizado correctamente: {resumen_txt}.\",\n"
    "        })"
)

for lbl, old in (
    ("import_modelo", va_old_imp),
    ("sw_cache_v9", va_old_sw),
    ("codigo_cuali", va_old_cuali),
    ("api_start", va_old_api_start),
    ("piz_save", va_old_piz_save),
    ("api_resp", va_old_resp),
):
    require_once(va_txt, lbl, old, p_va)

RESUMEN_VIEW_CODE = """

@staff_member_required(login_url="/admin/login/")
def resumen_offline_actividades(request):
    import csv as _csv
    from django.http import HttpResponse as _HttpResponse
    from .etapa2_trimestres import obtener_trimestre_vista
    cursos = CursoBGU.objects.all().order_by("nombre")
    trimestre_sel = obtener_trimestre_vista(request, permitir_todos=False)
    curso_id = request.GET.get("curso", "").strip()
    curso_actual = cursos.filter(id=int(curso_id)).first() if curso_id.isdigit() else None
    if not curso_actual and cursos.exists():
        curso_actual = cursos.first()

    filas = []
    semanas_deber = []
    if curso_actual:
        estudiantes = sorted(
            EstudiantePerfil.objects.filter(curso=curso_actual, retirado=False),
            key=_clave_orden,
        )
        est_ids = [e.id for e in estudiantes]
        piz_map = {}
        for p in RegistroPizarra.objects.filter(estudiante_id__in=est_ids, trimestre=trimestre_sel):
            piz_map.setdefault(p.estudiante_id, []).append(float(p.nota_cuanti))

        tind_map = {}
        deb_map = {}
        tgrp_map = {}
        semanas_set = set()

        acts = RegistroActividadOffline.objects.filter(
            estudiante_id__in=est_ids, trimestre=trimestre_sel
        ).order_by("fecha", "referencia")

        for a in acts:
            if a.tipo == "TALLER_IND":
                st = (a.codigo_cuali or "").upper()
                d = tind_map.setdefault(a.estudiante_id, {"SI": 0, "ATR": 0, "NO": 0, "J": 0})
                if st in d:
                    d[st] += 1
            elif a.tipo == "DEBER_SEM":
                semanas_set.add(a.referencia)
                deb_map.setdefault(a.estudiante_id, {})[a.referencia] = (
                    a.codigo_cuali or "",
                    float(a.nota_cuanti) if a.nota_cuanti is not None else None,
                )
            elif a.tipo == "TALLER_GRP":
                if a.nota_cuanti is not None:
                    tgrp_map.setdefault(a.estudiante_id, []).append(
                        (float(a.nota_cuanti), a.es_excepcion_individual, a.referencia)
                    )

        semanas_deber = sorted(semanas_set)

        for idx, e in enumerate(estudiantes, 1):
            p_vals = piz_map.get(e.id, [])
            piz_prom = round(sum(p_vals) / len(p_vals), 2) if p_vals else None

            ti = tind_map.get(e.id, {"SI": 0, "ATR": 0, "NO": 0, "J": 0})
            ti_total = ti["SI"] + ti["ATR"] + ti["NO"]
            ti_pts = ti["SI"] * 1.0 + ti["ATR"] * PESO_ATRASO_TALLER_IND
            ti_nota = round((ti_pts / ti_total) * 10.0, 2) if ti_total > 0 else None

            d_est = deb_map.get(e.id, {})
            d_vals = [v[1] for v in d_est.values() if v[1] is not None]
            deb_prom = round(sum(d_vals) / len(d_vals), 2) if d_vals else None
            deb_celdas = [d_est.get(s, ("-", None))[0] for s in semanas_deber]
            deb_texto = " | ".join(f"{s}:{d_est[s][0]}" for s in semanas_deber if s in d_est)

            tg_vals = tgrp_map.get(e.id, [])
            tg_prom = round(sum(x[0] for x in tg_vals) / len(tg_vals), 2) if tg_vals else None
            tg_exc = sum(1 for x in tg_vals if x[1])

            filas.append({
                "num": idx,
                "nombre": e.nombre_completo,
                "cedula": e.cedula,
                "piz_prom": piz_prom,
                "piz_n": len(p_vals),
                "ti_si": ti["SI"],
                "ti_atr": ti["ATR"],
                "ti_no": ti["NO"],
                "ti_j": ti["J"],
                "ti_total": ti_total,
                "ti_nota": ti_nota,
                "deb_celdas": deb_celdas,
                "deb_texto": deb_texto,
                "deb_prom": deb_prom,
                "tg_n": len(tg_vals),
                "tg_prom": tg_prom,
                "tg_exc": tg_exc,
            })

    if request.GET.get("export") == "csv" and curso_actual:
        resp = _HttpResponse(content_type="text/csv; charset=utf-8")
        nom_c = curso_actual.nombre.replace(" ", "_").replace("'", "")
        resp["Content-Disposition"] = f'attachment; filename="resumen_offline_{nom_c}_{trimestre_sel}.csv"'
        resp.write(chr(0xFEFF))
        w = _csv.writer(resp)
        enc = [
            "N", "Estudiante", "Cedula",
            "Pizarra_Prom", "Pizarra_N",
            "TallerInd_SI", "TallerInd_ATR", "TallerInd_NO", "TallerInd_J", "TallerInd_Total", "TallerInd_Nota10",
            "Deberes_Prom10",
        ] + [f"Deber_{s}" for s in semanas_deber] + ["TallerGrp_Prom10", "TallerGrp_N", "TallerGrp_Excepciones"]
        w.writerow(enc)
        for f in filas:
            w.writerow([
                f["num"], f["nombre"], f["cedula"],
                f["piz_prom"] if f["piz_prom"] is not None else "",
                f["piz_n"],
                f["ti_si"], f["ti_atr"], f["ti_no"], f["ti_j"], f["ti_total"],
                f["ti_nota"] if f["ti_nota"] is not None else "",
                f["deb_prom"] if f["deb_prom"] is not None else "",
            ] + f["deb_celdas"] + [
                f["tg_prom"] if f["tg_prom"] is not None else "",
                f["tg_n"],
                f["tg_exc"],
            ])
        return resp

    return render(request, "cursos/resumen_offline.html", {
        "cursos": cursos,
        "curso_actual": curso_actual,
        "trimestre_sel": trimestre_sel,
        "filas": filas,
        "semanas_deber": semanas_deber,
        "peso_atraso": PESO_ATRASO_TALLER_IND,
        "escala_letras": ESCALA_LETRAS_OP2,
    })
"""

# 3. cursos/templates/cursos/asistencia_offline.html
p_html = os.path.join("cursos", "templates", "cursos", "asistencia_offline.html")
h_txt, h_nl = read_file(p_html)

h_old_ui = (
    '            <!-- PESTANAS ASISTENCIA / PIZARRA -->\n'
    '            <div class="grid grid-cols-2 gap-2 mt-3">\n'
    '                <button type="button" id="tabAsistencia" onclick="cambiarModo(\'asistencia\')" class="py-2.5 rounded-xl text-xs font-extrabold bg-cyan-600 text-white shadow cursor-pointer">\n'
    '                    &#128203; Asistencia\n'
    '                </button>\n'
    '                <button type="button" id="tabPizarra" onclick="cambiarModo(\'pizarra\')" class="py-2.5 rounded-xl text-xs font-extrabold bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer">\n'
    '                    &#128104;&#8205;&#127979; Pizarra (M&uacute;ltiples Notas)\n'
    '                </button>\n'
    '            </div>\n'
    '        </div>\n'
    '\n'
    '        <!-- BARRA ACCIONES RAPIDAS -->\n'
    '        <div class="flex items-center justify-between gap-2 mb-3">\n'
    '            <input type="text" id="buscarAlumno" oninput="renderLista()" placeholder="Filtrar estudiante por nombre o c&eacute;dula..." class="input-filtro-asistencia-movil bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white flex-1">\n'
    '            <button type="button" id="btnTodosP" onclick="alternarTodosPresentes()" class="btn-todos-p-movil bg-emerald-700 hover:bg-emerald-600 text-white font-extrabold px-3.5 py-2 rounded-xl text-xs whitespace-nowrap cursor-pointer transition">\n'
    '                &#9989; Todos (P)\n'
    '            </button>\n'
    '        </div>\n'
    '\n'
    '        <div id="ayudaAsistencia" class="bg-cyan-950/30 border border-cyan-800/50 rounded-xl px-3 py-2 mb-3 text-[11px] text-cyan-200">\n'
    '            &#128161; Toca <strong>P</strong> (Presente), <strong>A</strong> (Atraso), <strong>J</strong> (Justificado), <strong>F</strong> (Falta) o <strong>FG</strong> (Fuga). Al marcar <strong>FG</strong> se activa de inmediato la <strong>Esquela de Fuga (Matem' + chr(225) + 'tica - MSc. Edwin Lliguipuma) para enviar al Tutor</strong>.\n'
    '        </div>\n'
    '\n'
    '        <div id="barraPizarra" class="hidden bg-amber-950/40 border border-amber-700/60 rounded-xl p-3 mb-3 text-xs text-amber-200">\n'
    '            &#128161; <strong>Varias notas el mismo d&iacute;a:</strong> Toca los botones r&aacute;pidos o digita la nota (ej. <strong>7</strong> y <strong>10</strong>). El celular calcula el promedio (<strong>8.50</strong>) autom&aacute;ticamente sin internet.\n'
    '        </div>'
)

h_new_ui = """            <!-- PESTANAS OFFLINE (4 MODULOS) -->
            <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 mt-3">
                <button type="button" id="tabAsistencia" onclick="cambiarModo('asistencia')" class="py-2.5 px-2 rounded-xl text-xs font-extrabold bg-cyan-600 text-white shadow cursor-pointer">
                    &#128203; Asistencia
                </button>
                <button type="button" id="tabPizarra" onclick="cambiarModo('pizarra')" class="py-2.5 px-2 rounded-xl text-xs font-extrabold bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer">
                    &#128104;&#8205;&#127979; Pizarra (A-E)
                </button>
                <button type="button" id="tabTallerInd" onclick="cambiarModo('taller_ind')" class="py-2.5 px-2 rounded-xl text-xs font-extrabold bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer">
                    &#9989; Talleres Ind.
                </button>
                <button type="button" id="tabDeberes" onclick="cambiarModo('deberes')" class="py-2.5 px-2 rounded-xl text-xs font-extrabold bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer">
                    &#128218; Deberes (Sem.)
                </button>
            </div>
            <div class="mt-2">
                <button type="button" id="tabTallerGrp" onclick="cambiarModo('taller_grp')" class="w-full py-2.5 px-3 rounded-xl text-xs font-extrabold bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer">
                    &#128101; Talleres Grupales (Aleatorios de 2, 3 o 4 &bull; Nota sobre 10)
                </button>
            </div>
        </div>

        <!-- BARRA ACCIONES RAPIDAS -->
        <div class="flex items-center justify-between gap-2 mb-3">
            <input type="text" id="buscarAlumno" oninput="renderLista()" placeholder="Filtrar estudiante por nombre..." class="input-filtro-asistencia-movil bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white flex-1">
            <button type="button" id="btnTodosP" onclick="alternarTodosPresentes()" class="btn-todos-p-movil bg-emerald-700 hover:bg-emerald-600 text-white font-extrabold px-3.5 py-2 rounded-xl text-xs whitespace-nowrap cursor-pointer transition">
                &#9989; Todos (P)
            </button>
            <button type="button" id="btnTodosSI" onclick="alternarTodosTalleresIndSI()" class="hidden bg-emerald-700 hover:bg-emerald-600 text-white font-extrabold px-3.5 py-2 rounded-xl text-xs whitespace-nowrap cursor-pointer transition">
                &#9989; Todos (S&Iacute;)
            </button>
        </div>

        <div id="ayudaAsistencia" class="bg-cyan-950/30 border border-cyan-800/50 rounded-xl px-3 py-2 mb-3 text-[11px] text-cyan-200">
            &#128161; Toca <strong>P</strong> (Presente), <strong>A</strong> (Atraso), <strong>J</strong> (Justificado), <strong>F</strong> (Falta) o <strong>FG</strong> (Fuga). Al marcar <strong>FG</strong> se activa de inmediato la <strong>Esquela de Fuga (Matem&aacute;tica - MSc. Edwin Lliguipuma) para enviar al Tutor</strong>.
        </div>

        <div id="barraPizarra" class="hidden bg-amber-950/40 border border-amber-700/60 rounded-xl p-3 mb-3 text-xs text-amber-200">
            &#128161; <strong>Pizarra cualitativa (Opci&oacute;n 2):</strong> <strong>A</strong>=10 &middot; <strong>B</strong>=9 &middot; <strong>C</strong>=7.5 &middot; <strong>D</strong>=6 &middot; <strong>E</strong>=4 &middot; <strong>NP</strong>=0. Si participa varias veces hoy, se promedia solo sin internet.
        </div>

        <div id="barraTallerInd" class="hidden bg-emerald-950/40 border border-emerald-700/60 rounded-xl p-3 mb-3 text-xs text-emerald-100 space-y-2">
            <div class="flex flex-wrap items-center justify-between gap-2">
                <span>&#9989; <strong>Talleres Individuales (conteo):</strong> <strong>S&Iacute;</strong> (1.0), <strong>ATR</strong> (0.8), <strong>NO</strong> (0.0), <strong>J</strong> (no cuenta).</span>
                <select id="selectSlotTI" onchange="renderLista()" class="bg-slate-950 border border-emerald-700 rounded-lg px-2 py-1 text-xs font-bold text-white">
                    <option value="T1">Taller #1 del d&iacute;a</option>
                    <option value="T2">Taller #2 del d&iacute;a</option>
                    <option value="T3">Taller #3 del d&iacute;a</option>
                </select>
            </div>
            <div id="resumenTallerInd" class="flex flex-wrap gap-2 text-[11px] font-extrabold"></div>
        </div>

        <div id="barraDeberes" class="hidden bg-indigo-950/40 border border-indigo-700/60 rounded-xl p-3 mb-3 text-xs text-indigo-100 space-y-2">
            <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex items-center gap-1.5">
                    <button type="button" onclick="cambiarSemanaDeber(-1)" class="px-2.5 py-1 rounded-lg bg-slate-900 border border-indigo-600 text-xs font-black text-white cursor-pointer">&laquo;</button>
                    <span id="etiquetaSemanaDeber" class="px-2.5 py-1 rounded-lg bg-slate-950 border border-indigo-500/70 text-xs font-black text-indigo-200">Semana</span>
                    <button type="button" onclick="cambiarSemanaDeber(1)" class="px-2.5 py-1 rounded-lg bg-slate-900 border border-indigo-600 text-xs font-black text-white cursor-pointer">&raquo;</button>
                </div>
                <span id="resumenDeberes" class="text-[11px] font-extrabold text-indigo-200">Revisados: 0/0</span>
            </div>
            <div class="text-[11px] text-indigo-200/90">
                <strong>Deberes semanales (Opci&oacute;n 2):</strong> <strong>A</strong>=10 &middot; <strong>B</strong>=9 &middot; <strong>C</strong>=7.5 &middot; <strong>D</strong>=6 &middot; <strong>E</strong>=4 &middot; <strong>NP</strong>=0. Toca la misma letra para borrar.
            </div>
        </div>

        <div id="barraTallerGrp" class="hidden bg-fuchsia-950/40 border border-fuchsia-700/60 rounded-xl p-3 mb-3 text-xs text-fuchsia-100 space-y-2.5">
            <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex items-center gap-1.5">
                    <span class="font-bold text-fuchsia-200">Grupos de:</span>
                    <button type="button" id="btnTam2" onclick="setTamanoGrupo(2)" class="px-3 py-1 rounded-lg bg-slate-900 border border-fuchsia-700 font-black text-white cursor-pointer">2</button>
                    <button type="button" id="btnTam3" onclick="setTamanoGrupo(3)" class="px-3 py-1 rounded-lg bg-fuchsia-600 border border-fuchsia-300 font-black text-white cursor-pointer">3</button>
                    <button type="button" id="btnTam4" onclick="setTamanoGrupo(4)" class="px-3 py-1 rounded-lg bg-slate-900 border border-fuchsia-700 font-black text-white cursor-pointer">4</button>
                </div>
                <select id="selectSlotTG" onchange="renderLista()" class="bg-slate-950 border border-fuchsia-700 rounded-lg px-2 py-1 text-xs font-bold text-white">
                    <option value="G1">Taller Grupal #1</option>
                    <option value="G2">Taller Grupal #2</option>
                    <option value="G3">Taller Grupal #3</option>
                </select>
            </div>
            <div class="flex flex-wrap items-center justify-between gap-2">
                <label class="flex items-center gap-1.5 text-[11px] font-bold text-fuchsia-100 cursor-pointer">
                    <input type="checkbox" id="chkSoloPresentesTG" checked class="w-4 h-4 accent-fuchsia-500">
                    Solo P/A de hoy (si no tomaste lista, incluye todos)
                </label>
                <button type="button" onclick="generarGruposTaller()" class="px-3.5 py-1.5 rounded-xl bg-fuchsia-600 hover:bg-fuchsia-500 text-white font-black text-xs cursor-pointer shadow">
                    &#127922; Formar / Rehacer Grupos
                </button>
            </div>
            <div id="infoTallerGrp" class="text-[11px] text-fuchsia-200/90">
                Escribe la nota sobre 10 en el grupo y se llena solo. Si alguien no trabaj&oacute;, toca <strong>Indiv.</strong> junto a su nombre.
            </div>
        </div>"""

h_old_panel_link = '                <a href="/docente/" class="bg-slate-800 text-slate-300 font-bold px-3 py-2.5 rounded-xl text-xs border border-slate-700">Panel</a>'
h_new_panel_link = (
    '                <a href="/docente/resumen-offline/" class="bg-slate-800 text-cyan-300 font-bold px-2.5 py-2.5 rounded-xl text-xs border border-slate-700">Resumen</a>\n'
    '                <a href="/docente/" class="bg-slate-800 text-slate-300 font-bold px-2.5 py-2.5 rounded-xl text-xs border border-slate-700">Panel</a>'
)

h_old_vars = """        const STORAGE_KEY_ASIST = 'bgu_offline_asistencia_v2';
        const STORAGE_KEY_PIZ = 'bgu_offline_pizarra_multi_v2';

        let modoActual = 'asistencia';
        let colaAsistencia = JSON.parse(localStorage.getItem(STORAGE_KEY_ASIST) || '{}');
        let colaPizarra = JSON.parse(localStorage.getItem(STORAGE_KEY_PIZ) || '{}');"""

h_new_vars = """        window.__V2_MOBILE_NATIVE__ = true;
        const STORAGE_KEY_ASIST = 'bgu_offline_asistencia_v2';
        const STORAGE_KEY_PIZ = 'bgu_offline_pizarra_multi_v2';
        const STORAGE_KEY_TIND = 'bgu_offline_taller_ind_v1';
        const STORAGE_KEY_DEB = 'bgu_offline_deberes_sem_v1';
        const STORAGE_KEY_TGRP = 'bgu_offline_taller_grp_v1';

        const ESCALA_LETRAS = { 'A': 10.0, 'B': 9.0, 'C': 7.5, 'D': 6.0, 'E': 4.0, 'NP': 0.0 };
        const ORDEN_LETRAS = ['A', 'B', 'C', 'D', 'E', 'NP'];
        const PESO_ATRASO_TI = 0.8;

        let modoActual = 'asistencia';
        let tamanoGrupoTG = 3;
        let semanaDeberOffset = 0;
        let colaAsistencia = JSON.parse(localStorage.getItem(STORAGE_KEY_ASIST) || '{}');
        let colaPizarra = JSON.parse(localStorage.getItem(STORAGE_KEY_PIZ) || '{}');
        let colaTalleresInd = JSON.parse(localStorage.getItem(STORAGE_KEY_TIND) || '{}');
        let colaDeberes = JSON.parse(localStorage.getItem(STORAGE_KEY_DEB) || '{}');
        let colaTalleresGrp = JSON.parse(localStorage.getItem(STORAGE_KEY_TGRP) || '{}');"""

h_old_init_end = """            actualizarEstadoRed();
            actualizarContador();
            renderLista();
        }"""
h_new_init_end = """            actualizarEstadoRed();
            guardarStorage();
            renderLista();
        }"""

h_old_cambiar = """        function cambiarModo(nuevoModo) {
            modoActual = nuevoModo;
            const tabA = document.getElementById('tabAsistencia');
            const tabP = document.getElementById('tabPizarra');
            const barP = document.getElementById('barraPizarra');
            const ayuA = document.getElementById('ayudaAsistencia');
            const btnTodos = document.getElementById('btnTodosP');

            if (nuevoModo === 'asistencia') {
                tabA.className = 'py-2.5 rounded-xl text-xs font-extrabold bg-cyan-600 text-white shadow cursor-pointer';
                tabP.className = 'py-2.5 rounded-xl text-xs font-extrabold bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer';
                barP.classList.add('hidden');
                ayuA.classList.remove('hidden');
                btnTodos.classList.remove('hidden');
            } else {
                tabP.className = 'py-2.5 rounded-xl text-xs font-extrabold bg-amber-500 text-slate-950 shadow cursor-pointer';
                tabA.className = 'py-2.5 rounded-xl text-xs font-extrabold bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer';
                barP.classList.remove('hidden');
                ayuA.classList.add('hidden');
                btnTodos.classList.add('hidden');
            }
            renderLista();
        }

        function guardarStorage() {
            localStorage.setItem(STORAGE_KEY_ASIST, JSON.stringify(colaAsistencia));
            localStorage.setItem(STORAGE_KEY_PIZ, JSON.stringify(colaPizarra));
            actualizarContador();
        }"""

h_new_cambiar = """        function cambiarModo(nuevoModo) {
            modoActual = nuevoModo;
            const clsOff = 'py-2.5 px-2 rounded-xl text-xs font-extrabold bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer';
            const tabs = {
                asistencia: ['tabAsistencia', 'py-2.5 px-2 rounded-xl text-xs font-extrabold bg-cyan-600 text-white shadow cursor-pointer'],
                pizarra: ['tabPizarra', 'py-2.5 px-2 rounded-xl text-xs font-extrabold bg-amber-500 text-slate-950 shadow cursor-pointer'],
                taller_ind: ['tabTallerInd', 'py-2.5 px-2 rounded-xl text-xs font-extrabold bg-emerald-600 text-white shadow cursor-pointer'],
                deberes: ['tabDeberes', 'py-2.5 px-2 rounded-xl text-xs font-extrabold bg-indigo-600 text-white shadow cursor-pointer'],
                taller_grp: ['tabTallerGrp', 'w-full py-2.5 px-3 rounded-xl text-xs font-extrabold bg-fuchsia-600 text-white shadow cursor-pointer'],
            };
            Object.keys(tabs).forEach(k => {
                const el = document.getElementById(tabs[k][0]);
                if (!el) return;
                el.className = (k === nuevoModo) ? tabs[k][1] : (k === 'taller_grp' ? 'w-full ' + clsOff : clsOff);
            });
            document.getElementById('ayudaAsistencia').classList.toggle('hidden', nuevoModo !== 'asistencia');
            document.getElementById('barraPizarra').classList.toggle('hidden', nuevoModo !== 'pizarra');
            document.getElementById('barraTallerInd').classList.toggle('hidden', nuevoModo !== 'taller_ind');
            document.getElementById('barraDeberes').classList.toggle('hidden', nuevoModo !== 'deberes');
            document.getElementById('barraTallerGrp').classList.toggle('hidden', nuevoModo !== 'taller_grp');
            document.getElementById('btnTodosP').classList.toggle('hidden', nuevoModo !== 'asistencia');
            document.getElementById('btnTodosSI').classList.toggle('hidden', nuevoModo !== 'taller_ind');
            renderLista();
        }

        function contarPendientesTG() {
            let n = 0;
            Object.values(colaTalleresGrp).forEach(ses => {
                if (!ses || !ses.pendiente_sync || !Array.isArray(ses.grupos)) return;
                ses.grupos.forEach(g => {
                    (g.miembros || []).forEach(m => {
                        if (m.nota !== null && m.nota !== undefined && m.nota !== '') n++;
                    });
                });
            });
            return n;
        }

        function actualizarContadorV2() {
            const total =
                Object.keys(colaAsistencia).length +
                Object.keys(colaPizarra).length +
                Object.keys(colaTalleresInd).length +
                Object.keys(colaDeberes).length +
                contarPendientesTG();
            const el = document.getElementById('contadorPendientes');
            if (el) el.textContent = `${total} registro${total === 1 ? '' : 's'}`;
        }

        function guardarStorage() {
            localStorage.setItem(STORAGE_KEY_ASIST, JSON.stringify(colaAsistencia));
            localStorage.setItem(STORAGE_KEY_PIZ, JSON.stringify(colaPizarra));
            localStorage.setItem(STORAGE_KEY_TIND, JSON.stringify(colaTalleresInd));
            localStorage.setItem(STORAGE_KEY_DEB, JSON.stringify(colaDeberes));
            localStorage.setItem(STORAGE_KEY_TGRP, JSON.stringify(colaTalleresGrp));
            actualizarContadorV2();
        }

        function obtenerInfoSemanaISO(dateStr, offsetSemanas) {
            const parts = (dateStr || '').split('-').map(Number);
            if (parts.length !== 3 || parts.some(isNaN)) return { key: 'SIN-SEM', label: 'Sin fecha', fechaBase: '' };
            const d = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2] + (offsetSemanas || 0) * 7));
            const fechaBase = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`;
            const dayNum = d.getUTCDay() || 7;
            const lunes = new Date(d.getTime());
            lunes.setUTCDate(d.getUTCDate() - (dayNum - 1));
            const viernes = new Date(lunes.getTime());
            viernes.setUTCDate(lunes.getUTCDate() + 4);
            const jue = new Date(d.getTime());
            jue.setUTCDate(d.getUTCDate() + 4 - dayNum);
            const yearStart = new Date(Date.UTC(jue.getUTCFullYear(), 0, 1));
            const weekNo = Math.ceil((((jue - yearStart) / 86400000) + 1) / 7);
            const key = `${jue.getUTCFullYear()}-S${String(weekNo).padStart(2, '0')}`;
            const fmt = x => `${String(x.getUTCDate()).padStart(2, '0')}/${String(x.getUTCMonth() + 1).padStart(2, '0')}`;
            return { key, label: `${key} (${fmt(lunes)} al ${fmt(viernes)})`, fechaBase };
        }

        function cambiarSemanaDeber(delta) {
            semanaDeberOffset += delta;
            renderLista();
        }

        function setTallerInd(estId, estado) {
            const fecha = document.getElementById('inputFecha').value;
            const slot = (document.getElementById('selectSlotTI') || {}).value || 'T1';
            const ref = `${fecha}_${slot}`;
            const key = `${estId}_${ref}`;
            if (colaTalleresInd[key] && colaTalleresInd[key].estado === estado) {
                delete colaTalleresInd[key];
            } else {
                const nSlot = slot.replace('T', '');
                colaTalleresInd[key] = {
                    estudiante_id: estId,
                    fecha: fecha,
                    referencia: ref,
                    titulo: `Taller Ind. #${nSlot} (${fecha})`,
                    estado: estado,
                };
            }
            guardarStorage();
            renderLista();
        }

        function alternarTodosTalleresIndSI() {
            const cursoId = parseInt(document.getElementById('selectCurso').value, 10);
            const curso = CURSOS_DATA.find(c => c.id === cursoId);
            if (!curso) return;
            const fecha = document.getElementById('inputFecha').value;
            const slot = (document.getElementById('selectSlotTI') || {}).value || 'T1';
            const ref = `${fecha}_${slot}`;
            const nSlot = slot.replace('T', '');
            const todosSI = curso.estudiantes.every(e => (colaTalleresInd[`${e.id}_${ref}`] || {}).estado === 'SI');
            curso.estudiantes.forEach(e => {
                const key = `${e.id}_${ref}`;
                if (todosSI) {
                    delete colaTalleresInd[key];
                } else {
                    colaTalleresInd[key] = {
                        estudiante_id: e.id,
                        fecha: fecha,
                        referencia: ref,
                        titulo: `Taller Ind. #${nSlot} (${fecha})`,
                        estado: 'SI',
                    };
                }
            });
            guardarStorage();
            renderLista();
        }

        function setDeberSemanal(estId, letra) {
            const fecha = document.getElementById('inputFecha').value;
            const info = obtenerInfoSemanaISO(fecha, semanaDeberOffset);
            const key = `${estId}_${info.key}`;
            if (colaDeberes[key] && colaDeberes[key].letra === letra) {
                delete colaDeberes[key];
            } else {
                colaDeberes[key] = {
                    estudiante_id: estId,
                    fecha: info.fechaBase || fecha,
                    referencia: info.key,
                    titulo: `Deber ${info.key}`,
                    letra: letra,
                    nota_cuanti: ESCALA_LETRAS[letra],
                };
            }
            guardarStorage();
            renderLista();
        }

        function setTamanoGrupo(tam) {
            tamanoGrupoTG = tam;
            [2, 3, 4].forEach(n => {
                const b = document.getElementById(`btnTam${n}`);
                if (!b) return;
                b.className = (n === tam)
                    ? 'px-3 py-1 rounded-lg bg-fuchsia-600 border border-fuchsia-300 font-black text-white cursor-pointer'
                    : 'px-3 py-1 rounded-lg bg-slate-900 border border-fuchsia-700 font-black text-white cursor-pointer';
            });
        }

        function _claveTGActual() {
            const cursoId = parseInt(document.getElementById('selectCurso').value, 10);
            const fecha = document.getElementById('inputFecha').value;
            const slot = (document.getElementById('selectSlotTG') || {}).value || 'G1';
            return { cursoId, fecha, slot, sesKey: `${cursoId}_${fecha}_${slot}`, ref: `${fecha}_${slot}` };
        }

        function _calcularTamanosEquilibrados(total, tam) {
            if (total <= 0) return [];
            if (total <= tam) return [total];
            const full = Math.floor(total / tam);
            const rem = total % tam;
            const sizes = Array(full).fill(tam);
            if (rem === 1 && sizes.length > 0) {
                if (tam === 2) {
                    sizes[sizes.length - 1] = 3;
                } else {
                    sizes[sizes.length - 1] -= 1;
                    sizes.push(2);
                }
            } else if (rem >= 2) {
                sizes.push(rem);
            }
            return sizes;
        }

        function generarGruposTaller() {
            const { cursoId, fecha, slot, sesKey, ref } = _claveTGActual();
            const curso = CURSOS_DATA.find(c => c.id === cursoId);
            if (!curso) return;
            const existing = colaTalleresGrp[sesKey];
            if (existing && Array.isArray(existing.grupos) && existing.grupos.length > 0) {
                const tieneNotas = existing.grupos.some(g => g.miembros.some(m => m.nota !== null && m.nota !== undefined && m.nota !== ''));
                if (tieneNotas && !confirm('Ya hay notas en estos grupos. Deseas volver a sortear y borrarlas?')) {
                    return;
                }
            }
            const soloPA = (document.getElementById('chkSoloPresentesTG') || {}).checked;
            let pool = curso.estudiantes.slice();
            let aviso = '';
            if (soloPA) {
                const hayAsist = pool.some(e => !!colaAsistencia[`${e.id}_${fecha}`]);
                if (hayAsist) {
                    pool = pool.filter(e => {
                        const est = (colaAsistencia[`${e.id}_${fecha}`] || {}).estado;
                        return est === 'P' || est === 'A';
                    });
                    aviso = `Solo presentes/atrasados: ${pool.length} estudiantes.`;
                } else {
                    aviso = `Sin lista tomada hoy: se usaron los ${pool.length} estudiantes del curso.`;
                }
            }
            if (pool.length === 0) {
                alert('No hay estudiantes presentes (P/A) marcados hoy. Desmarca "Solo P/A" o toma asistencia primero.');
                return;
            }
            for (let i = pool.length - 1; i > 0; i--) {
                const j = Math.floor(Math.random() * (i + 1));
                const tmp = pool[i];
                pool[i] = pool[j];
                pool[j] = tmp;
            }
            const sizes = _calcularTamanosEquilibrados(pool.length, tamanoGrupoTG);
            const grupos = [];
            let cursor = 0;
            sizes.forEach((sz, gIdx) => {
                const miembros = pool.slice(cursor, cursor + sz).map(e => ({
                    estudiante_id: e.id,
                    nombre: e.nombre,
                    nota: null,
                    indiv: false,
                }));
                cursor += sz;
                grupos.push({ num: gIdx + 1, nota_grupo: '', miembros });
            });
            const nSlot = slot.replace('G', '');
            colaTalleresGrp[sesKey] = {
                curso_id: cursoId,
                fecha: fecha,
                slot: slot,
                referencia: ref,
                titulo: `Taller Grupal #${nSlot} (${fecha})`,
                tamano: tamanoGrupoTG,
                aviso: aviso,
                grupos: grupos,
                pendiente_sync: false,
            };
            guardarStorage();
            renderLista();
        }

        function _limpiarNota(val) {
            const s = String(val === undefined || val === null ? '' : val).replace(',', '.').trim();
            if (s === '') return null;
            const num = parseFloat(s);
            if (isNaN(num)) return null;
            return Number(Math.max(0, Math.min(10, num)).toFixed(2));
        }

        function aplicarNotaGrupo(gIdx, rawVal, reRender) {
            const { sesKey } = _claveTGActual();
            const ses = colaTalleresGrp[sesKey];
            if (!ses || !ses.grupos[gIdx]) return;
            const g = ses.grupos[gIdx];
            g.nota_grupo = String(rawVal === undefined || rawVal === null ? '' : rawVal);
            const notaNum = _limpiarNota(g.nota_grupo);
            g.miembros.forEach((m, mIdx) => {
                if (!m.indiv) {
                    m.nota = notaNum;
                    const badge = document.getElementById(`tgNota_${gIdx}_${mIdx}`);
                    if (badge) {
                        badge.textContent = (notaNum !== null) ? notaNum.toFixed(2) : '--';
                        badge.className = (notaNum !== null)
                            ? 'px-2 py-0.5 rounded-md bg-emerald-950 text-emerald-300 border border-emerald-600 text-xs font-black shrink-0'
                            : 'px-2 py-0.5 rounded-md bg-slate-800 text-slate-400 border border-slate-700 text-xs font-bold shrink-0';
                    }
                }
            });
            ses.pendiente_sync = true;
            guardarStorage();
            if (reRender) renderLista();
        }

        function toggleIndivTG(gIdx, mIdx) {
            const { sesKey } = _claveTGActual();
            const ses = colaTalleresGrp[sesKey];
            if (!ses || !ses.grupos[gIdx] || !ses.grupos[gIdx].miembros[mIdx]) return;
            const m = ses.grupos[gIdx].miembros[mIdx];
            m.indiv = !m.indiv;
            if (!m.indiv) {
                m.nota = _limpiarNota(ses.grupos[gIdx].nota_grupo);
            }
            ses.pendiente_sync = true;
            guardarStorage();
            renderLista();
        }

        function setNotaIndivTG(gIdx, mIdx, rawVal) {
            const { sesKey } = _claveTGActual();
            const ses = colaTalleresGrp[sesKey];
            if (!ses || !ses.grupos[gIdx] || !ses.grupos[gIdx].miembros[mIdx]) return;
            const m = ses.grupos[gIdx].miembros[mIdx];
            const notaNum = _limpiarNota(rawVal);
            m.nota = notaNum;
            const badge = document.getElementById(`tgNota_${gIdx}_${mIdx}`);
            if (badge) {
                badge.textContent = (notaNum !== null) ? notaNum.toFixed(2) : '--';
            }
            ses.pendiente_sync = true;
            guardarStorage();
        }

        function moverEstudianteTG(gIdx, mIdx, destIdxStr) {
            const destIdx = parseInt(destIdxStr, 10);
            if (isNaN(destIdx) || destIdx === gIdx) return;
            const { sesKey } = _claveTGActual();
            const ses = colaTalleresGrp[sesKey];
            if (!ses || !ses.grupos[gIdx] || !ses.grupos[destIdx]) return;
            const mov = ses.grupos[gIdx].miembros.splice(mIdx, 1)[0];
            if (!mov) return;
            if (!mov.indiv) {
                mov.nota = _limpiarNota(ses.grupos[destIdx].nota_grupo);
            }
            ses.grupos[destIdx].miembros.push(mov);
            ses.pendiente_sync = true;
            guardarStorage();
            renderLista();
        }"""

h_old_piz_fn = """        function agregarNotaPizarra(estId, nota) {
            const num = Number(nota);
            if (isNaN(num) || num < 0 || num > 10) return;
            const fecha = document.getElementById('inputFecha').value;
            const key = `${estId}_${fecha}`;
            if (!colaPizarra[key]) {
                colaPizarra[key] = { estudiante_id: estId, fecha: fecha, notas: [] };
            }
            colaPizarra[key].notas.push(Number(num.toFixed(2)));
            guardarStorage();
            renderLista();
        }"""

h_new_piz_fn = """        function agregarNotaPizarra(estId, nota, letraOpt) {
            const num = Number(nota);
            if (isNaN(num) || num < 0 || num > 10) return;
            const fecha = document.getElementById('inputFecha').value;
            const key = `${estId}_${fecha}`;
            if (!colaPizarra[key]) {
                colaPizarra[key] = { estudiante_id: estId, fecha: fecha, notas: [], letras: [] };
            }
            if (!Array.isArray(colaPizarra[key].letras)) colaPizarra[key].letras = [];
            colaPizarra[key].notas.push(Number(num.toFixed(2)));
            colaPizarra[key].letras.push(letraOpt || '');
            guardarStorage();
            renderLista();
        }

        function agregarLetraPizarra(estId, letra) {
            if (!(letra in ESCALA_LETRAS)) return;
            agregarNotaPizarra(estId, ESCALA_LETRAS[letra], letra);
        }"""

h_old_quitar = """            colaPizarra[key].notas.splice(idx, 1);
            if (colaPizarra[key].notas.length === 0) {"""
h_new_quitar = """            colaPizarra[key].notas.splice(idx, 1);
            if (Array.isArray(colaPizarra[key].letras)) colaPizarra[key].letras.splice(idx, 1);
            if (colaPizarra[key].notas.length === 0) {"""

h_old_render_head = """            const curso = CURSOS_DATA.find(c => c.id === cursoId);
            if (!curso) return;

            actualizarBotonTodosP();"""

h_new_render_head = """            const curso = CURSOS_DATA.find(c => c.id === cursoId);
            if (!curso) return;

            if (modoActual === 'asistencia') actualizarBotonTodosP();

            if (modoActual === 'taller_grp') {
                renderTalleresGrupales(curso, fecha, filtro, cont);
                return;
            }

            const slotTI = (document.getElementById('selectSlotTI') || {}).value || 'T1';
            const refTI = `${fecha}_${slotTI}`;
            const semInfo = obtenerInfoSemanaISO(fecha, semanaDeberOffset);
            if (modoActual === 'deberes') {
                const lblS = document.getElementById('etiquetaSemanaDeber');
                if (lblS) lblS.textContent = semInfo.label;
                const rev = curso.estudiantes.filter(e => !!colaDeberes[`${e.id}_${semInfo.key}`]).length;
                const resD = document.getElementById('resumenDeberes');
                if (resD) resD.textContent = `Revisados: ${rev} / ${curso.estudiantes.length}`;
            }
            if (modoActual === 'taller_ind') {
                const c = { SI: 0, ATR: 0, NO: 0, J: 0 };
                curso.estudiantes.forEach(e => {
                    const st = (colaTalleresInd[`${e.id}_${refTI}`] || {}).estado;
                    if (st && st in c) c[st]++;
                });
                const rEl = document.getElementById('resumenTallerInd');
                if (rEl) {
                    rEl.innerHTML =
                        `<span class="px-2 py-0.5 rounded bg-emerald-900 text-emerald-200 border border-emerald-600">S&Iacute;: ${c.SI}</span>` +
                        `<span class="px-2 py-0.5 rounded bg-amber-900 text-amber-200 border border-amber-600">ATR: ${c.ATR}</span>` +
                        `<span class="px-2 py-0.5 rounded bg-red-900 text-red-200 border border-red-600">NO: ${c.NO}</span>` +
                        `<span class="px-2 py-0.5 rounded bg-blue-900 text-blue-200 border border-blue-600">J: ${c.J}</span>`;
                }
            }"""

h_old_asist_grid = """                        <div class="grid grid-cols-5 gap-1.5 mt-2.5 pt-2.5 border-t border-slate-800/80">
                            ${botones}
                        </div>"""
h_new_asist_grid = """                        <div class="grid grid-cols-5 gap-1.5 mt-2.5 pt-2.5 border-t border-slate-800/80 grupo-botones-asistencia-2filas">
                            ${botones}
                        </div>"""

h_old_asist_ced = '                                <p class="text-[11px] font-mono text-slate-400 mt-0.5">${est.cedula}</p>'
h_new_asist_ced = '                                <p class="hidden sm:block text-[11px] font-mono text-slate-400 mt-0.5">${est.cedula}</p>'

h_old_piz_render = """                } else {
                    const regPiz = colaPizarra[`${est.id}_${fecha}`];
                    const notas = regPiz ? regPiz.notas : [];
                    const prom = notas.length > 0
                        ? (notas.reduce((a, b) => a + b, 0) / notas.length).toFixed(2)
                        : null;

                    const chipsHtml = notas.map((n, i) => `
                        <button type="button" onclick="quitarNotaPizarra(${est.id}, ${i})" title="Toca para eliminar esta nota" class="px-2 py-0.5 rounded-lg bg-amber-950 text-amber-200 border border-amber-600 text-xs font-extrabold cursor-pointer">
                            ${n} &times;
                        </button>
                    `).join('');

                    const btnsNotas = [10, 9, 8, 7, 6, 5, 2].map(n => `
                        <button type="button" onclick="agregarNotaPizarra(${est.id}, ${n})" class="px-2.5 py-1.5 rounded-xl bg-slate-950 hover:bg-amber-500 hover:text-slate-950 border border-slate-700 text-xs font-extrabold text-slate-200 transition cursor-pointer">
                            +${n}
                        </button>
                    `).join('');

                    card.innerHTML = `
                        <div class="flex items-start justify-between gap-2">
                            <div>
                                <p class="text-xs font-extrabold text-white">${idx + 1}. ${est.nombre}</p>
                                <div class="flex flex-wrap items-center gap-1.5 mt-1.5">
                                    ${chipsHtml || '<span class="text-[11px] text-slate-500">Sin notas hoy</span>'}
                                </div>
                            </div>
                            ${prom !== null ? `<span class="px-2.5 py-1 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-600 text-xs font-black shrink-0">Prom: ${prom}</span>` : ''}
                        </div>
                        <div class="flex flex-wrap items-center gap-1.5 mt-2.5 pt-2 border-t border-slate-800/80">
                            ${btnsNotas}
                            <div class="flex items-center gap-1 ml-auto">
                                <input
                                    type="number"
                                    id="inpNota_${est.id}"
                                    step="0.01"
                                    min="0"
                                    max="10"
                                    placeholder="Nota"
                                    onkeydown="if(event.key==='Enter'){ event.preventDefault(); agregarNotaDigitada(${est.id}); }"
                                    class="w-16 px-2 py-1.5 rounded-xl bg-slate-950 border border-amber-700/70 text-xs font-bold text-white text-center focus:border-amber-400 focus:outline-none"
                                >
                                <button type="button" onclick="agregarNotaDigitada(${est.id})" class="px-2.5 py-1.5 rounded-xl bg-amber-600 hover:bg-amber-500 text-slate-950 font-black text-xs cursor-pointer">
                                    OK
                                </button>
                            </div>
                        </div>
                    `;
                }"""

h_new_piz_render = """                } else if (modoActual === 'pizarra') {
                    const regPiz = colaPizarra[`${est.id}_${fecha}`];
                    const notas = regPiz ? regPiz.notas : [];
                    const letras = (regPiz && Array.isArray(regPiz.letras)) ? regPiz.letras : [];
                    const prom = notas.length > 0
                        ? (notas.reduce((a, b) => a + b, 0) / notas.length).toFixed(2)
                        : null;

                    const chipsHtml = notas.map((n, i) => {
                        const lTxt = letras[i] ? `${letras[i]} (${n})` : `${n}`;
                        return `<button type="button" onclick="quitarNotaPizarra(${est.id}, ${i})" title="Toca para eliminar" class="px-2.5 py-1 rounded-lg bg-amber-950 text-amber-200 border border-amber-600 text-xs font-extrabold cursor-pointer">${lTxt} &times;</button>`;
                    }).join('');

                    const btnsLetras = ORDEN_LETRAS.map(l => `
                        <button type="button" onclick="agregarLetraPizarra(${est.id}, '${l}')" class="py-2.5 rounded-xl bg-slate-950 hover:bg-amber-500 hover:text-slate-950 border border-slate-700 text-center transition cursor-pointer">
                            <div class="text-sm font-black leading-none text-white">${l}</div>
                            <div class="text-[10px] text-amber-300 mt-0.5 leading-none">${ESCALA_LETRAS[l]}</div>
                        </button>
                    `).join('');

                    card.innerHTML = `
                        <div class="flex items-start justify-between gap-2">
                            <div class="min-w-0 flex-1">
                                <p class="text-sm font-extrabold text-white truncate">${idx + 1}. ${est.nombre}</p>
                                <div class="flex flex-wrap items-center gap-1.5 mt-1.5">
                                    ${chipsHtml || '<span class="text-[11px] text-slate-500">Sin participaci&oacute;n hoy</span>'}
                                </div>
                            </div>
                            ${prom !== null ? `<span class="px-2.5 py-1 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-600 text-xs font-black shrink-0">${prom}</span>` : ''}
                        </div>
                        <div class="grid grid-cols-6 gap-1.5 mt-2.5 pt-2 border-t border-slate-800/80">
                            ${btnsLetras}
                        </div>
                    `;
                } else if (modoActual === 'taller_ind') {
                    const actual = (colaTalleresInd[`${est.id}_${refTI}`] || {}).estado || '';
                    const defsTI = [
                        { cod: 'SI', txt: 'S&Iacute;', sub: '1.0', act: 'bg-emerald-600 text-white border-emerald-300' },
                        { cod: 'ATR', txt: 'ATR', sub: '0.8', act: 'bg-amber-500 text-slate-950 border-amber-300' },
                        { cod: 'NO', txt: 'NO', sub: '0.0', act: 'bg-red-600 text-white border-red-300' },
                        { cod: 'J', txt: 'J', sub: 'Just.', act: 'bg-blue-600 text-white border-blue-300' },
                    ];
                    const btnsTI = defsTI.map(b => {
                        const cls = (actual === b.cod)
                            ? `${b.act} font-black shadow-lg`
                            : 'bg-slate-950 text-slate-300 border-slate-700 hover:bg-slate-800';
                        return `<button type="button" onclick="setTallerInd(${est.id}, '${b.cod}')" class="py-2.5 rounded-xl border text-center transition cursor-pointer ${cls}"><div class="text-sm font-black leading-none">${b.txt}</div><div class="text-[10px] opacity-80 mt-0.5 leading-none">${b.sub}</div></button>`;
                    }).join('');
                    const badgeTxt = actual === 'SI' ? 'S&Iacute;' : (actual || 'Sin marcar');
                    card.innerHTML = `
                        <div class="flex items-center justify-between gap-2">
                            <p class="text-sm font-extrabold text-white truncate">${idx + 1}. ${est.nombre}</p>
                            <span class="px-2 py-0.5 rounded-full text-[11px] font-black shrink-0 ${actual ? 'bg-slate-800 text-emerald-300 border border-slate-600' : 'text-slate-500'}">${badgeTxt}</span>
                        </div>
                        <div class="grid grid-cols-4 gap-2 mt-2.5 pt-2 border-t border-slate-800/80">
                            ${btnsTI}
                        </div>
                    `;
                } else if (modoActual === 'deberes') {
                    const regD = colaDeberes[`${est.id}_${semInfo.key}`];
                    const actual = regD ? regD.letra : '';
                    const btnsD = ORDEN_LETRAS.map(l => {
                        const activo = actual === l;
                        const cls = activo
                            ? 'bg-indigo-600 text-white border-indigo-300 font-black shadow-lg'
                            : 'bg-slate-950 text-slate-300 border-slate-700 hover:bg-slate-800';
                        return `<button type="button" onclick="setDeberSemanal(${est.id}, '${l}')" class="py-2.5 rounded-xl border text-center transition cursor-pointer ${cls}"><div class="text-sm font-black leading-none">${l}</div><div class="text-[10px] opacity-80 mt-0.5 leading-none">${ESCALA_LETRAS[l]}</div></button>`;
                    }).join('');
                    card.innerHTML = `
                        <div class="flex items-center justify-between gap-2">
                            <p class="text-sm font-extrabold text-white truncate">${idx + 1}. ${est.nombre}</p>
                            <span class="px-2 py-0.5 rounded-full text-[11px] font-black shrink-0 ${actual ? 'bg-indigo-950 text-indigo-200 border border-indigo-500' : 'text-slate-500'}">${actual ? `${actual} (${ESCALA_LETRAS[actual]})` : 'Pendiente'}</span>
                        </div>
                        <div class="grid grid-cols-6 gap-1.5 mt-2.5 pt-2 border-t border-slate-800/80">
                            ${btnsD}
                        </div>
                    `;
                }"""

idx_sync_start = h_txt.find("        async function sincronizarTodo() {")
idx_sync_end = h_txt.find("        inicializar();", idx_sync_start) if idx_sync_start != -1 else -1
if idx_sync_start == -1 or idx_sync_end == -1:
    raise RuntimeError("PRECHECK FALLO en " + p_html + " [sync_fn bounds]. Ningun archivo fue modificado.")
h_old_sync_fn = h_txt[idx_sync_start:idx_sync_end]
if "fetch('/api/sincronizar-asistencia/'" not in h_old_sync_fn:
    raise RuntimeError("PRECHECK FALLO en " + p_html + " [sync_fn fetch check].")

h_new_sync_fn = """        function renderTalleresGrupales(curso, fecha, filtro, cont) {
            const { sesKey } = _claveTGActual();
            const ses = colaTalleresGrp[sesKey];
            const infoEl = document.getElementById('infoTallerGrp');
            if (!ses || !Array.isArray(ses.grupos) || ses.grupos.length === 0) {
                if (infoEl) infoEl.innerHTML = 'Elige <strong>2, 3 o 4</strong> y toca <strong>Formar / Rehacer Grupos</strong>. Funciona 100% sin internet.';
                cont.innerHTML = '<div class="bg-slate-900 border border-dashed border-fuchsia-700/60 rounded-2xl p-6 text-center text-xs text-slate-300">A&uacute;n no hay grupos formados para este curso y fecha.</div>';
                return;
            }
            if (infoEl) {
                const syncTag = ses.pendiente_sync
                    ? '<span class="text-amber-300 font-bold">&bull; Pendiente de sincronizar</span>'
                    : '<span class="text-emerald-300 font-bold">&bull; Sincronizado</span>';
                infoEl.innerHTML = `${ses.grupos.length} grupos (${ses.aviso || 'curso completo'}) ${syncTag}`;
            }

            ses.grupos.forEach((g, gIdx) => {
                const visibles = g.miembros.filter(m => !filtro || m.nombre.toLowerCase().includes(filtro));
                if (filtro && visibles.length === 0) return;

                const card = document.createElement('div');
                card.className = 'bg-slate-900 border border-fuchsia-800/70 rounded-2xl p-3.5 space-y-2.5';

                const quickBtns = [10, 9, 8, 7, 6].map(n =>
                    `<button type="button" onclick="aplicarNotaGrupo(${gIdx}, '${n}', true)" class="px-2.5 py-1 rounded-lg bg-slate-950 hover:bg-fuchsia-600 border border-slate-700 text-xs font-black text-white cursor-pointer">${n}</button>`
                ).join('');

                const membersHtml = g.miembros.map((m, mIdx) => {
                    if (filtro && !m.nombre.toLowerCase().includes(filtro)) return '';
                    const notaTxt = (m.nota !== null && m.nota !== undefined && m.nota !== '') ? Number(m.nota).toFixed(2) : '--';
                    const badgeCls = (notaTxt !== '--')
                        ? 'px-2 py-0.5 rounded-md bg-emerald-950 text-emerald-300 border border-emerald-600 text-xs font-black shrink-0'
                        : 'px-2 py-0.5 rounded-md bg-slate-800 text-slate-400 border border-slate-700 text-xs font-bold shrink-0';
                    const btnIndCls = m.indiv
                        ? 'px-2 py-1 rounded-lg bg-amber-500 text-slate-950 font-black text-[10px] cursor-pointer shrink-0'
                        : 'px-2 py-1 rounded-lg bg-slate-800 text-slate-300 border border-slate-600 font-bold text-[10px] cursor-pointer shrink-0';
                    const optsMover = ses.grupos.map((og, oIdx) =>
                        oIdx === gIdx ? '' : `<option value="${oIdx}">G${og.num}</option>`
                    ).join('');
                    const inputIndHtml = m.indiv
                        ? `<div class="mt-1.5 flex items-center gap-1.5">
                             <span class="text-[10px] text-amber-300 font-bold">Nota indiv.:</span>
                             <input type="number" inputmode="decimal" step="0.1" min="0" max="10" value="${notaTxt !== '--' ? notaTxt : ''}" oninput="setNotaIndivTG(${gIdx}, ${mIdx}, this.value)" placeholder="0-10" class="w-20 px-2 py-1 rounded-lg bg-slate-950 border border-amber-500 text-xs font-black text-white text-center">
                             <button type="button" onclick="setNotaIndivTG(${gIdx}, ${mIdx}, '0'); renderLista();" class="px-2 py-1 rounded-lg bg-red-900 text-red-200 border border-red-600 text-[10px] font-black cursor-pointer">0</button>
                           </div>`
                        : '';
                    return `
                        <div class="bg-slate-950/70 border border-slate-800 rounded-xl px-2.5 py-2">
                            <div class="flex items-center justify-between gap-2">
                                <span class="text-xs font-bold text-white truncate flex-1">${m.nombre}</span>
                                <span id="tgNota_${gIdx}_${mIdx}" class="${badgeCls}">${notaTxt}</span>
                                <button type="button" onclick="toggleIndivTG(${gIdx}, ${mIdx})" class="${btnIndCls}">${m.indiv ? 'Lock' : 'Indiv.'}</button>
                                ${ses.grupos.length > 1 ? `<select onchange="moverEstudianteTG(${gIdx}, ${mIdx}, this.value)" title="Mover de grupo" class="bg-slate-900 border border-slate-700 rounded-lg px-1 py-1 text-[10px] text-slate-300"><option value="">&rarr;</option>${optsMover}</select>` : ''}
                            </div>
                            ${inputIndHtml}
                        </div>
                    `;
                }).join('');

                card.innerHTML = `
                    <div class="flex flex-wrap items-center justify-between gap-2">
                        <div class="flex items-center gap-2">
                            <span class="px-2.5 py-1 rounded-xl bg-fuchsia-700 text-white text-xs font-black">GRUPO ${g.num}</span>
                            <span class="text-[11px] text-slate-400 font-bold">${g.miembros.length} est.</span>
                        </div>
                        <div class="flex items-center gap-1.5">
                            <input type="number" inputmode="decimal" step="0.1" min="0" max="10" value="${g.nota_grupo || ''}" oninput="aplicarNotaGrupo(${gIdx}, this.value, false)" placeholder="0-10" class="w-20 px-2.5 py-1.5 rounded-xl bg-slate-950 border-2 border-fuchsia-500 text-sm font-black text-white text-center focus:outline-none">
                            <span class="text-xs text-slate-400 font-bold">/10</span>
                        </div>
                    </div>
                    <div class="flex flex-wrap items-center gap-1.5">
                        ${quickBtns}
                    </div>
                    <div class="space-y-1.5 pt-1 border-t border-slate-800/80">
                        ${membersHtml}
                    </div>
                `;
                cont.appendChild(card);
            });
        }

        async function sincronizarTodo() {
            const asistList = Object.values(colaAsistencia);
            const pizList = Object.values(colaPizarra).map(item => {
                const prom = item.notas.reduce((a, b) => a + b, 0) / item.notas.length;
                return {
                    estudiante_id: item.estudiante_id,
                    fecha: item.fecha,
                    notas: item.notas,
                    letras: Array.isArray(item.letras) ? item.letras : [],
                    nota_cuanti: Number(prom.toFixed(2)),
                };
            });
            const tIndList = Object.values(colaTalleresInd);
            const debList = Object.values(colaDeberes);
            const tGrpList = [];
            Object.values(colaTalleresGrp).forEach(ses => {
                if (!ses || !ses.pendiente_sync || !Array.isArray(ses.grupos)) return;
                ses.grupos.forEach(g => {
                    (g.miembros || []).forEach(m => {
                        if (m.nota !== null && m.nota !== undefined && m.nota !== '') {
                            tGrpList.push({
                                estudiante_id: m.estudiante_id,
                                fecha: ses.fecha,
                                referencia: ses.referencia,
                                titulo: ses.titulo,
                                grupo_num: g.num,
                                nota_cuanti: Number(Number(m.nota).toFixed(2)),
                                es_excepcion_individual: Boolean(m.indiv),
                            });
                        }
                    });
                });
            });

            if (asistList.length === 0 && pizList.length === 0 && tIndList.length === 0 && debList.length === 0 && tGrpList.length === 0) {
                alert('No hay registros nuevos pendientes por sincronizar.');
                return;
            }

            if (!navigator.onLine) {
                alert('No tienes conexi\\u00f3n a internet en este momento. Tus notas est\\u00e1n seguras en el celular; sincroniza cuando tengas se\\u00f1al.');
                return;
            }

            const btn = document.getElementById('btnSync');
            btn.disabled = true;
            btn.innerText = 'Sincronizando...';

            try {
                const resp = await fetch('/api/sincronizar-asistencia/', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        asistencias: asistList,
                        pizarras: pizList,
                        talleres_ind: tIndList,
                        deberes: debList,
                        talleres_grp: tGrpList,
                    }),
                });
                const data = await resp.json();
                if (data.ok) {
                    colaAsistencia = {};
                    colaPizarra = {};
                    colaTalleresInd = {};
                    colaDeberes = {};
                    Object.values(colaTalleresGrp).forEach(ses => {
                        if (ses && ses.pendiente_sync) ses.pendiente_sync = false;
                    });
                    guardarStorage();
                    renderLista();
                    alert(data.mensaje);
                } else {
                    alert(data.mensaje || 'Error al sincronizar');
                }
            } catch (err) {
                alert('Error de red al sincronizar. Tus datos siguen guardados en el celular.');
            } finally {
                btn.disabled = false;
                btn.innerHTML = '&#128260; Sincronizar con Plataforma';
            }
        }

"""

h_old_legacy_guard = "  if(window.__MOVIL_OK_AMARILLO_PIZARRA_V3__) return;"
h_new_legacy_guard = "  if(window.__MOVIL_OK_AMARILLO_PIZARRA_V3__ || window.__V2_MOBILE_NATIVE__) return;"

for lbl, old in (
    ("ui_pestanas", h_old_ui),
    ("panel_link", h_old_panel_link),
    ("vars_storage", h_old_vars),
    ("init_end", h_old_init_end),
    ("cambiar_guardar", h_old_cambiar),
    ("piz_fn", h_old_piz_fn),
    ("quitar_piz", h_old_quitar),
    ("render_head", h_old_render_head),
    ("piz_render", h_old_piz_render),
    ("sync_fn", h_old_sync_fn),
    ("legacy_guard", h_old_legacy_guard),
):
    require_once(h_txt, lbl, old, p_html)

# 4. cursos/urls.py + cursos/admin.py
p_urls = os.path.join("cursos", "urls.py")
u_txt, u_nl = read_file(p_urls)
if "resumen_offline_actividades" in u_txt:
    raise RuntimeError("PRECHECK: resumen_offline_actividades ya existe en cursos/urls.py.")

URL_APPEND = """

# === RUTA RESUMEN ACTIVIDADES OFFLINE (NO AFECTA III TRIMESTRE) ===
def _registrar_ruta_resumen_offline():
    from django.urls import path as _p_off
    from .views_asistencia import resumen_offline_actividades as _v_res_off
    rutas_ex = {str(getattr(getattr(p, "pattern", None), "_route", "")) for p in urlpatterns}
    if "docente/resumen-offline/" not in rutas_ex:
        urlpatterns.insert(0, _p_off("docente/resumen-offline/", _v_res_off, name="resumen_offline_actividades"))
_registrar_ruta_resumen_offline()
"""

p_admin = os.path.join("cursos", "admin.py")
a_txt, a_nl = read_file(p_admin)
if "RegistroActividadOfflineAdmin" in a_txt:
    raise RuntimeError("PRECHECK: RegistroActividadOfflineAdmin ya existe en cursos/admin.py.")

ADMIN_APPEND = """

# === ADMIN ACTIVIDADES OFFLINE (TALLERES IND/GRP Y DEBERES SEMANALES) ===
try:
    from .models import RegistroActividadOffline as _RegActOff
    @admin.register(_RegActOff)
    class RegistroActividadOfflineAdmin(admin.ModelAdmin):
        list_display = ("estudiante", "tipo", "referencia", "fecha", "codigo_cuali", "nota_cuanti", "grupo_num", "es_excepcion_individual", "trimestre")
        list_filter = ("trimestre", "tipo", "es_excepcion_individual", "fecha")
        search_fields = ("estudiante__nombre_completo", "estudiante__cedula", "referencia", "titulo")
except Exception:
    pass
"""

# 5. Template cursos/templates/cursos/resumen_offline.html
p_res_html = os.path.join("cursos", "templates", "cursos", "resumen_offline.html")
RESUMEN_HTML = """<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Resumen Offline (Pizarra, Talleres y Deberes)</title>
  <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="bg-slate-950 text-slate-100 min-h-screen p-4">
  <div class="max-w-7xl mx-auto space-y-4">
    <div class="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-lg font-black text-white">Resumen Offline: Pizarra, Talleres y Deberes</h1>
        <p class="text-xs text-slate-400">Trimestre: <strong class="text-cyan-300">{{ trimestre_sel }}</strong> &bull; Escala Opci&oacute;n 2 (A=10, B=9, C=7.5, D=6, E=4, NP=0) &bull; ATR={{ peso_atraso }}</p>
      </div>
      <div class="flex flex-wrap gap-2">
        <a href="/docente/asistencia-offline/" class="px-3 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-extrabold">Ir a App Offline</a>
        {% if curso_actual %}
        <a href="?curso={{ curso_actual.id }}&trimestre={{ trimestre_sel }}&export=csv" class="px-3 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-extrabold">Exportar CSV</a>
        {% endif %}
        <a href="/docente/" class="px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-slate-200 text-xs font-bold">Panel Docente</a>
      </div>
    </div>

    <form method="get" class="bg-slate-900 border border-slate-800 rounded-2xl p-3 flex flex-wrap items-center gap-3">
      <label class="text-xs font-bold text-slate-400">Curso:</label>
      <select name="curso" onchange="this.form.submit()" class="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs font-bold text-white">
        {% for c in cursos %}
        <option value="{{ c.id }}" {% if curso_actual and c.id == curso_actual.id %}selected{% endif %}>{{ c.nombre }}</option>
        {% endfor %}
      </select>
      <label class="text-xs font-bold text-slate-400">Trimestre:</label>
      <select name="trimestre" onchange="this.form.submit()" class="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs font-bold text-white">
        <option value="T1" {% if trimestre_sel == 'T1' %}selected{% endif %}>T1</option>
        <option value="T2" {% if trimestre_sel == 'T2' %}selected{% endif %}>T2</option>
        <option value="T3" {% if trimestre_sel == 'T3' %}selected{% endif %}>T3</option>
      </select>
      <span class="text-[11px] text-amber-300 ml-auto">Solo lectura &bull; No modifica notas del III Trimestre</span>
    </form>

    <div class="bg-slate-900 border border-slate-800 rounded-2xl overflow-x-auto">
      <table class="w-full text-xs text-left border-collapse">
        <thead class="bg-slate-800 text-slate-200 uppercase text-[10px]">
          <tr>
            <th class="p-2.5 border-b border-slate-700">#</th>
            <th class="p-2.5 border-b border-slate-700">Estudiante</th>
            <th class="p-2.5 border-b border-slate-700 text-center">Pizarra (Prom)</th>
            <th class="p-2.5 border-b border-slate-700 text-center">T. Ind (S&Iacute;/ATR/NO/J)</th>
            <th class="p-2.5 border-b border-slate-700 text-center">T. Ind (/10)</th>
            <th class="p-2.5 border-b border-slate-700">Deberes (Semanas)</th>
            <th class="p-2.5 border-b border-slate-700 text-center">Deberes (/10)</th>
            <th class="p-2.5 border-b border-slate-700 text-center">T. Grup (/10)</th>
          </tr>
        </thead>
        <tbody>
          {% for f in filas %}
          <tr class="border-b border-slate-800/80 hover:bg-slate-800/40">
            <td class="p-2.5 text-slate-400">{{ f.num }}</td>
            <td class="p-2.5 font-bold text-white whitespace-nowrap">{{ f.nombre }}</td>
            <td class="p-2.5 text-center font-black text-amber-300">{% if f.piz_prom != None %}{{ f.piz_prom }} <span class="text-[10px] text-slate-400">({{ f.piz_n }})</span>{% else %}-{% endif %}</td>
            <td class="p-2.5 text-center font-mono">
              <span class="text-emerald-300">{{ f.ti_si }}</span> /
              <span class="text-amber-300">{{ f.ti_atr }}</span> /
              <span class="text-red-300">{{ f.ti_no }}</span> /
              <span class="text-blue-300">{{ f.ti_j }}</span>
            </td>
            <td class="p-2.5 text-center font-black text-emerald-300">{% if f.ti_nota != None %}{{ f.ti_nota }}{% else %}-{% endif %}</td>
            <td class="p-2.5 text-indigo-200 font-mono text-[11px]">{{ f.deb_texto|default:"-" }}</td>
            <td class="p-2.5 text-center font-black text-indigo-300">{% if f.deb_prom != None %}{{ f.deb_prom }}{% else %}-{% endif %}</td>
            <td class="p-2.5 text-center font-black text-fuchsia-300">{% if f.tg_prom != None %}{{ f.tg_prom }} <span class="text-[10px] text-slate-400">({{ f.tg_n }}){% if f.tg_exc %}*{% endif %}</span>{% else %}-{% endif %}</td>
          </tr>
          {% empty %}
          <tr><td colspan="8" class="p-6 text-center text-slate-400">No hay registros en este curso/trimestre.</td></tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  </div>
</body>
</html>
"""

# APLICAR CAMBIOS
m_txt = m_txt.replace(m_old_choices, m_new_choices, 1) + MODEL_CODE
write_and_compile(p_models, m_txt, m_nl, is_py=True)

va_txt = va_txt.replace(va_old_imp, va_new_imp, 1)
va_txt = va_txt.replace(va_old_sw, va_new_sw, 1)
va_txt = va_txt.replace(va_old_cuali, va_new_cuali, 1)
va_txt = va_txt.replace(va_old_api_start, va_new_api_start, 1)
va_txt = va_txt.replace(va_old_piz_save, va_new_piz_save, 1)
va_txt = va_txt.replace(va_old_resp, va_new_resp, 1)
va_txt = va_txt + RESUMEN_VIEW_CODE
write_and_compile(p_va, va_txt, va_nl, is_py=True)

h_txt = h_txt.replace(h_old_ui, h_new_ui, 1)
h_txt = h_txt.replace(h_old_panel_link, h_new_panel_link, 1)
h_txt = h_txt.replace(h_old_vars, h_new_vars, 1)
h_txt = h_txt.replace(h_old_init_end, h_new_init_end, 1)
h_txt = h_txt.replace(h_old_cambiar, h_new_cambiar, 1)
h_txt = h_txt.replace(h_old_piz_fn, h_new_piz_fn, 1)
h_txt = h_txt.replace(h_old_quitar, h_new_quitar, 1)
h_txt = h_txt.replace(h_old_render_head, h_new_render_head, 1)
h_txt = replace_optional(h_txt, h_old_asist_grid, h_new_asist_grid)
h_txt = replace_optional(h_txt, h_old_asist_ced, h_new_asist_ced)
h_txt = h_txt.replace(h_old_piz_render, h_new_piz_render, 1)
h_txt = h_txt.replace(h_old_sync_fn, h_new_sync_fn, 1)
h_txt = h_txt.replace(h_old_legacy_guard, h_new_legacy_guard, 1)
write_and_compile(p_html, h_txt, h_nl, is_py=False)

write_and_compile(p_urls, u_txt + URL_APPEND, u_nl, is_py=True)
write_and_compile(p_admin, a_txt + ADMIN_APPEND, a_nl, is_py=True)

os.makedirs(os.path.dirname(p_res_html), exist_ok=True)
with open(p_res_html, "w", encoding="utf-8") as f:
    f.write(RESUMEN_HTML)
print("[OK] Creado: " + p_res_html)
print("LISTO! Siguiente paso en local: python manage.py makemigrations && python manage.py migrate")
