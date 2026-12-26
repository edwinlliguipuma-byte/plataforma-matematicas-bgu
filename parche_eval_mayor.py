import re
from pathlib import Path

def replace_exact(path_str, old, new, label, marker=None):
    p = Path(path_str)
    src = p.read_text(encoding="utf-8")
    if marker and marker in src:
        print(f"SKIP (ya aplicado): {path_str} [{label}]")
        return False
    src_lf = src.replace("\r\n", "\n")
    old_lf = old.replace("\r\n", "\n")
    if old_lf not in src_lf:
        raise RuntimeError(f"NO ENCONTRADO en {path_str} [{label}]")
    out = src_lf.replace(old_lf, new.replace("\r\n", "\n"), 1)
    if path_str.endswith(".py"):
        compile(out, path_str, "exec")
    p.write_text(out, encoding="utf-8")
    print(f"OK: {path_str} [{label}]")
    return True

# 1. cursos/tercer_trimestre.py
replace_exact(
    "cursos/tercer_trimestre.py",
    '''    titulo_ev = f"[Nota Manual T3] {tipo}"
    ev_obj, _ = Evaluacion.objects.get_or_create(
        curso=est.curso,
        titulo=titulo_ev,
        defaults={
            "descripcion": f"Registro manual Tercer Trimestre ({tipo}) - habilitado para ingreso sin internet.",
            "enlace_externo": "",
        },
    )''',
    '''    titulo_ev = f"[Nota Manual T3] {tipo}"
    ev_obj = Evaluacion.objects.filter(curso=est.curso, titulo=titulo_ev).order_by("id").first()
    if not ev_obj:
        ev_obj = Evaluacion.objects.create(
            curso=est.curso,
            titulo=titulo_ev,
            trimestre="III",
            descripcion=f"Registro manual Tercer Trimestre ({tipo}) - habilitado para ingreso sin internet.",
            enlace_externo="",
        )
    elif getattr(ev_obj, "trimestre", None) != "III":
        ev_obj.trimestre = "III"
        ev_obj.save(update_fields=["trimestre"])''',
    "guardar_t3_trimestre_III",
    marker='elif getattr(ev_obj, "trimestre", None) != "III":',
)

# 2a. cursos/modulo_ia.py - api_actualizar_nota_sabana guarda solo [Nota Manual T3] EVAL
p_mia = Path("cursos/modulo_ia.py")
s_mia = p_mia.read_text(encoding="utf-8").replace("\r\n", "\n")
if 'ev_man = Evaluacion.objects.filter(curso=est.curso, titulo=titulo_ev)' in s_mia:
    print("SKIP (ya aplicado): cursos/modulo_ia.py [api_guardar_eval_manual]")
else:
    pat_api = re.compile(
        r'        elif tipo == "EVALUACION":\n.*?\n(?=        else:\n            return JsonResponse\({"ok": False, "error": "Tipo de columna inv)',
        re.S,
    )
    new_api = '''        elif tipo == "EVALUACION":
            titulo_ev = "[Nota Manual T3] EVAL"
            ev_man = Evaluacion.objects.filter(curso=est.curso, titulo=titulo_ev).order_by("id").first()
            if not ev_man:
                ev_man = Evaluacion.objects.create(
                    curso=est.curso,
                    titulo=titulo_ev,
                    trimestre="III",
                    descripcion="Registro manual Tercer Trimestre (EVAL) - habilitado para ingreso sin internet.",
                    enlace_externo="",
                )
            elif getattr(ev_man, "trimestre", None) != "III":
                ev_man.trimestre = "III"
                ev_man.save(update_fields=["trimestre"])
            ResultadoEvaluacion.objects.update_or_create(
                evaluacion=ev_man,
                estudiante=est,
                defaults={"nota_obtenida": nota, "nota_original": nota},
            )
'''
    s_mia_new, n_rep = pat_api.subn(new_api, s_mia, count=1)
    if n_rep != 1:
        raise RuntimeError("NO ENCONTRADO bloque api_actualizar_nota_sabana elif tipo == EVALUACION")
    compile(s_mia_new, "cursos/modulo_ia.py", "exec")
    p_mia.write_text(s_mia_new, encoding="utf-8")
    print("OK: cursos/modulo_ia.py [api_guardar_eval_manual]")

# 2b. cursos/modulo_ia.py - p_eva = max(online, manual) sin mezclar otros [Nota Manual T3]
replace_exact(
    "cursos/modulo_ia.py",
    '''        p_eva_row = (
            ResultadoEvaluacion.objects.filter(estudiante=est)
            .exclude(filtro_eis)
            .aggregate(p=Avg("nota_obtenida"))
        )
        p_eva = float(p_eva_row["p"] or 0)''',
    '''        trimestre_req = str(data.get("trimestre", "") or "").strip().upper()
        _filt_tr_eval = {"evaluacion__trimestre": trimestre_req} if trimestre_req in ("I", "II", "III") else {}
        p_eva_row = (
            ResultadoEvaluacion.objects.filter(estudiante=est, **_filt_tr_eval)
            .exclude(filtro_eis)
            .exclude(evaluacion__titulo__startswith="[Nota Manual")
            .aggregate(p=Avg("nota_obtenida"))
        )
        p_eva_online = float(p_eva_row["p"]) if p_eva_row["p"] is not None else None
        p_eva = round(max(p_eva_online, nota), 2) if p_eva_online is not None else nota''',
    "api_p_eva_max",
    marker="p_eva_online = float(p_eva_row",
)

# 2c. cursos/modulo_ia.py - retornar nota efectiva, manual y online
replace_exact(
    "cursos/modulo_ia.py",
    '        return JsonResponse({"ok": True, "nota": nota, "promedio": promedio_nuevo})',
    '''        return JsonResponse({
            "ok": True,
            "nota": p_eva,
            "nota_manual": nota,
            "nota_online": round(p_eva_online, 2) if p_eva_online is not None else None,
            "promedio": promedio_nuevo,
        })''',
    "api_json_response_max",
    marker='"nota_manual": nota,',
)

# 2d. cursos/modulo_ia.py - leer [Nota Manual T3] EVAL al recargar panel docente (F5) con max()
replace_exact(
    "cursos/modulo_ia.py",
    '        prom_evals_online_map[row["estudiante_id"]] = float(row["p"] or 0)',
    '''        prom_evals_online_map[row["estudiante_id"]] = float(row["p"] or 0)

    if trimestre_sel == "III" or not usar_filtro_trim:
        for _rm in (
            ResultadoEvaluacion.objects.filter(
                estudiante_id__in=est_ids,
                evaluacion__titulo__startswith="[Nota Manual T3]",
            )
            .select_related("evaluacion")
        ):
            _tk = _rm.evaluacion.titulo.replace("[Nota Manual T3]", "", 1).strip().upper()
            if _tk in ("EVAL", "EVALUACION"):
                _vm = round(float(_rm.nota_obtenida or 0.0), 2)
                _prev = prom_evals_online_map.get(_rm.estudiante_id, 0.0)
                if _vm > _prev:
                    prom_evals_online_map[_rm.estudiante_id] = _vm''',
    "panel_docente_leer_eval_manual_max",
    marker='if _tk in ("EVAL", "EVALUACION"):',
)

# 3. cursos/views.py - Portal Estudiante: aplicar max() DESPUES de locked_expired
replace_exact(
    "cursos/views.py",
    '''    if "EVAL" in manual_map:
        v_eval_m = manual_map["EVAL"]
        if v_eval_m > 0 and not b_eva:
            b_eva = [v_eval_m]
        try:''',
    '''    if "EVAL" in manual_map:
        try:''',
    "portal_quitar_sobrescritura_temprana",
    marker="# [EVAL_MAX_APLICADO]",
)
replace_exact(
    "cursos/views.py",
    '    if "MATERIA" in manual_map and not b_mat:',
    '''    # [EVAL_MAX_APLICADO]
    if "EVAL" in manual_map or "EVALUACION" in manual_map:
        v_eval_m = max(float(manual_map.get("EVAL", 0.0) or 0.0), float(manual_map.get("EVALUACION", 0.0) or 0.0))
        prom_ev_online = _avg(b_eva)
        if v_eval_m > 0 and (prom_ev_online is None or v_eval_m > prom_ev_online):
            b_eva = [v_eval_m]
    if "MATERIA" in manual_map and not b_mat:''',
    "portal_aplicar_eval_max",
    marker="# [EVAL_MAX_APLICADO]",
)

# 4. cursos/views_excel.py - max(online, manual) para EVAL
replace_exact(
    "cursos/views_excel.py",
    '''                    if _k7 == "EIS":
                        insumos_final[_i7] = 0.0
                    elif _k7 in _man_est and _i7 < len(insumos_final):
                        insumos_final[_i7] = _man_est[_k7]''',
    '''                    if _k7 == "EIS":
                        insumos_final[_i7] = 0.0
                    elif _k7 == "EVAL" and _k7 in _man_est and _i7 < len(insumos_final):
                        insumos_final[_i7] = max(float(insumos_final[_i7] or 0.0), float(_man_est[_k7] or 0.0))
                    elif _k7 in _man_est and _i7 < len(insumos_final):
                        insumos_final[_i7] = _man_est[_k7]''',
    "views_excel_eval_max",
    marker='elif _k7 == "EVAL" and _k7 in _man_est',
)

# 5a. cursos/promedios_trimestrales.py - _sincronizar_t3_desde_plataforma
replace_exact(
    "cursos/promedios_trimestrales.py",
    '''                if k7 == "EIS":
                    insumos[i7] = 0.0
                elif k7 in man and i7 < len(insumos):
                    insumos[i7] = man[k7]''',
    '''                if k7 == "EIS":
                    insumos[i7] = 0.0
                elif k7 == "EVAL" and k7 in man and i7 < len(insumos):
                    insumos[i7] = max(float(insumos[i7] or 0.0), float(man[k7] or 0.0))
                elif k7 in man and i7 < len(insumos):
                    insumos[i7] = man[k7]''',
    "prom_t3_sync_eval_max",
    marker='elif k7 == "EVAL" and k7 in man and i7 < len(insumos):',
)

# 5b. cursos/promedios_trimestrales.py - llenado plantilla
replace_exact(
    "cursos/promedios_trimestrales.py",
    '''            if k7 == "EIS":
                ins[i7] = 0.0
            elif k7 in man and i7 < 7:
                ins[i7] = float(man[k7] or 0.0)''',
    '''            if k7 == "EIS":
                ins[i7] = 0.0
            elif k7 == "EVAL" and k7 in man and i7 < 7:
                ins[i7] = max(float(ins[i7] or 0.0), float(man[k7] or 0.0))
            elif k7 in man and i7 < 7:
                ins[i7] = float(man[k7] or 0.0)''',
    "prom_t3_excel_eval_max",
    marker='elif k7 == "EVAL" and k7 in man and i7 < 7:',
)

# 6a. cursos/templates/cursos/panel_docente.html - actualizar input con nota efectiva y toast claro
replace_exact(
    "cursos/templates/cursos/panel_docente.html",
    '''                if (data.ok) {
                    inputEl.style.borderColor = '#10b981';
                    const badgeProm = document.getElementById('prom-est-' + estId);''',
    '''                if (data.ok) {
                    inputEl.style.borderColor = '#10b981';
                    if (data.nota !== undefined) {
                        inputEl.value = data.nota;
                    }
                    const badgeProm = document.getElementById('prom-est-' + estId);''',
    "panel_html_input_valor_efectivo",
    marker="inputEl.value = data.nota;",
)

p_html = Path("cursos/templates/cursos/panel_docente.html")
s_html = p_html.read_text(encoding="utf-8").replace("\r\n", "\n")
if "Se mantiene mayor online:" in s_html:
    print("SKIP (ya aplicado): panel_docente.html [toast_mayor]")
else:
    s_html_new, n_toast = re.subn(
        r"                    mostrarToastNota\([^\n]*guardada: ' \+ data\.nota \+ '/10'\);",
        "                    if (data.nota_manual !== undefined && data.nota > data.nota_manual) {\n"
        "                        mostrarToastNota('Manual guardada (' + data.nota_manual + '). Se mantiene mayor online: ' + data.nota + '/10');\n"
        "                    } else {\n"
        "                        mostrarToastNota('Nota ' + tipo + ' guardada: ' + data.nota + '/10');\n"
        "                    }",
        s_html,
        count=1,
    )
    if n_toast != 1:
        raise RuntimeError("NO ENCONTRADO mostrarToastNota guardada en panel_docente.html")
    p_html.write_text(s_html_new, encoding="utf-8")
    print("OK: cursos/templates/cursos/panel_docente.html [toast_mayor]")

# 6b. panel_docente.html - cola offline incluye trimestre
replace_exact(
    "cursos/templates/cursos/panel_docente.html",
    '      q[key] = { estudiante_id: estId, tipo: tipo, nota: nota };',
    '''      const _trimQ = (new URLSearchParams(window.location.search).get("trimestre") || (document.querySelector('#barra-etapa2-trimestres select[name="trimestre"]') ? document.querySelector('#barra-etapa2-trimestres select[name="trimestre"]').value : ""));
      q[key] = { estudiante_id: estId, tipo: tipo, nota: nota, trimestre: _trimQ };''',
    "panel_html_offline_trimestre",
    marker="nota: nota, trimestre: _trimQ",
)

print("\nLISTO: parche de persistencia + nota mayor aplicado correctamente.")