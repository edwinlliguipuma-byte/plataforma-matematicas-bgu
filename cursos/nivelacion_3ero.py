import csv
import html
import json
import math
from decimal import Decimal, ROUND_FLOOR

from django.contrib.admin.models import LogEntry, CHANGE
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.http import HttpResponse
from django.middleware.csrf import get_token

from cursos.models import (
    CursoBGU,
    EstudiantePerfil,
    Evaluacion,
    PromedioTrimestralMatematica,
    ResultadoEvaluacion,
)
from cursos.promedios_trimestrales import (
    _a_decimal,
    _normalizar_texto,
    _sincronizar_t3_desde_plataforma,
)
from cursos.tercer_trimestre import calcular_trimestre_3, obtener_notas_manuales_t3
from cursos.views_excel import _calcular_7_insumos_curso

INSUMOS_6 = ("MATERIA", "DEBER", "TALLER", "ACTUACION", "LECCION", "EVAL")
INSUMOS_PE = ("PROYECTO", "EXAMEN")
ORDEN_7 = ("MATERIA", "DEBER", "TALLER", "ACTUACION", "LECCION", "EIS", "EVAL")
LBL_HTML = {
    "MATERIA": "Materia", "DEBER": "Deberes", "TALLER": "Talleres",
    "ACTUACION": "Actuaci&oacute;n", "LECCION": "Lecci&oacute;n",
    "EVAL": "Evaluaci&oacute;n", "PROYECTO": "Proyecto", "EXAMEN": "Examen",
}
LBL_CSV = {
    "MATERIA": "Materia", "DEBER": "Deberes", "TALLER": "Talleres",
    "ACTUACION": "Actuacion", "LECCION": "Leccion",
    "EVAL": "Evaluacion", "PROYECTO": "Proyecto", "EXAMEN": "Examen",
}
MARCA_RESPALDO = "[Respaldo Nivelacion 3ro]"
SIETE, DIEZ, CERO, CENT = Decimal("7.00"), Decimal("10.00"), Decimal("0.00"), Decimal("0.01")


def es_curso_3ro(nombre):
    nom = (nombre or "").upper()
    return any(k in nom for k in ("3RO", "3ER", "TERCER", "3\u00b0", "3\u00ba"))


def _dec2(val):
    if val is None:
        return None
    d = _a_decimal(val)
    if d is not None:
        return d
    try:
        return Decimal(f"{float(val):.2f}")
    except Exception:
        return None


def _truncar_pf(t1, t2, t3):
    pf = _a_decimal((t1 + t2 + t3) / Decimal("3"))
    if pf is None and (t1 + t2 + t3) == CERO:
        return CERO
    if pf is None:
        v = math.floor(((float(t1) + float(t2) + float(t3)) / 3.0) * 100 + 1e-9) / 100.0
        return Decimal(f"{v:.2f}")
    return pf


def _t3_desde_dict(vals):
    res = calcular_trimestre_3(
        vals.get("MATERIA", 0.0), vals.get("DEBER", 0.0), vals.get("TALLER", 0.0),
        vals.get("ACTUACION", 0.0), vals.get("LECCION", 0.0), 0.0, vals.get("EVAL", 0.0),
        proy=vals.get("PROYECTO", 0.0), exam=vals.get("EXAMEN", 0.0),
    )
    return _dec2(res["prom_trim_100"])


def _t3_minimo_para_7(t1, t2):
    req = Decimal("21.00") - t1 - t2
    if req <= CERO:
        return CERO, False
    t3_obj = req.quantize(CENT, rounding=ROUND_FLOOR)
    while t3_obj > CERO and _truncar_pf(t1, t2, t3_obj - CENT) >= SIETE:
        t3_obj -= CENT
    while t3_obj <= DIEZ and _truncar_pf(t1, t2, t3_obj) < SIETE:
        t3_obj += CENT
    excede = t3_obj > DIEZ or _truncar_pf(t1, t2, DIEZ) < SIETE
    return (req.quantize(CENT) if excede else t3_obj), excede


def _water_fill(vals_c, keys, eval_fn, target):
    if not keys or eval_fn(vals_c) >= target:
        return
    probe = dict(vals_c)
    for k in keys:
        probe[k] = 1000
    if eval_fn(probe) < target:
        for k in keys:
            vals_c[k] = 1000
        return

    def _dist(extra):
        cand = dict(vals_c)
        ord_k = sorted(keys, key=lambda k: (cand[k], k))
        rem, n, i = extra, len(ord_k), 0
        while i < n and rem > 0:
            cur = cand[ord_k[i]]
            j = i
            while j < n and cand[ord_k[j]] == cur:
                j += 1
            techo = min(cand[ord_k[j]] if j < n else 1000, 1000)
            nec = (techo - cur) * j
            if rem >= nec:
                for idx in range(j):
                    cand[ord_k[idx]] = techo
                rem -= nec
                i = j
            else:
                q, r = divmod(rem, j)
                for idx in range(j):
                    cand[ord_k[idx]] = cur + q + (1 if idx < r else 0)
                rem = 0
        return cand

    lo, hi = 0, sum(1000 - vals_c[k] for k in keys)
    while lo < hi:
        mid = (lo + hi) // 2
        if eval_fn(_dist(mid)) >= target:
            hi = mid
        else:
            lo = mid + 1
    fin = _dist(lo)
    for k in keys:
        vals_c[k] = fin[k]


def calcular_plan_nivelacion(vals_actuales, t1, t2, incluir_proy_exam=False):
    base = {k: max(0.0, min(10.0, round(float(vals_actuales.get(k, 0.0) or 0.0), 2))) for k in (INSUMOS_6 + INSUMOS_PE)}
    t3_act = _t3_desde_dict(base)
    pf_act = _truncar_pf(t1, t2, t3_act)
    if pf_act >= SIETE:
        return {
            "estado": "YA_APRUEBA", "t3_actual": t3_act, "pf_actual": pf_act,
            "t3_meta": t3_act, "t3_nuevo": t3_act, "pf_nuevo": pf_act,
            "cambios": {}, "max_sin_pe": None, "requiere_pe": False,
            "excede_10": False, "t3_bajo_7_ok": t3_act < SIETE,
        }
    t3_meta, excede_10 = _t3_minimo_para_7(t1, t2)
    target = DIEZ if excede_10 else t3_meta
    vc = {k: int(round(v * 100)) for k, v in base.items()}
    ev = lambda d: _t3_desde_dict({k: d[k] / 100.0 for k in d})

    p_sin = dict(vc)
    for k in INSUMOS_6:
        p_sin[k] = 1000
    max_sin = ev(p_sin)
    req_pe = max_sin < target

    if not req_pe:
        _water_fill(vc, INSUMOS_6, ev, target)
    else:
        for k in INSUMOS_6:
            vc[k] = 1000
        if incluir_proy_exam:
            _water_fill(vc, INSUMOS_PE, ev, target)

    nuevo = {k: round(vc[k] / 100.0, 2) for k in base}
    t3_nvo = _t3_desde_dict(nuevo)
    pf_nvo = _truncar_pf(t1, t2, t3_nvo)
    cambios = {k: (base[k], nuevo[k]) for k in (INSUMOS_6 + INSUMOS_PE) if nuevo[k] > base[k]}
    if excede_10:
        estado = "EXCEDE_10"
    elif req_pe and not incluir_proy_exam:
        estado = "REQ_PROY_EXAM"
    elif pf_nvo >= SIETE:
        estado = "LISTO"
    else:
        estado = "EXCEDE_10"
    return {
        "estado": estado, "t3_actual": t3_act, "pf_actual": pf_act,
        "t3_meta": t3_meta, "t3_nuevo": t3_nvo, "pf_nuevo": pf_nvo,
        "cambios": cambios, "max_sin_pe": max_sin, "requiere_pe": req_pe,
        "excede_10": excede_10, "t3_bajo_7_ok": t3_nvo < SIETE and pf_nvo >= SIETE,
    }


def _combinar_insumos(est, mapa_7, mapa_man):
    nom = getattr(est, "apellidos_nombres", "") or getattr(est, "nombre_completo", "")
    raw = mapa_7.get(est.id)
    if raw is None:
        raw = mapa_7.get(str(est.id)) or mapa_7.get(_normalizar_texto(nom))
    if isinstance(raw, dict):
        ins = [float(x or 0.0) for x in raw["insumos"]][:7] if "insumos" in raw else [float(raw.get(k, 0.0) or 0.0) for k in ORDEN_7]
    elif raw is not None:
        ins = [float(x or 0.0) for x in list(raw)][:7]
    else:
        ins = [0.0] * 7
    while len(ins) < 7:
        ins.append(0.0)
    man = mapa_man.get(str(est.id), {})
    for i7, k7 in enumerate(ORDEN_7):
        if k7 == "EIS":
            ins[i7] = 0.0
        elif k7 == "EVAL" and k7 in man:
            ins[i7] = max(float(ins[i7] or 0.0), float(man[k7] or 0.0))
        elif k7 in man:
            ins[i7] = float(man[k7] or 0.0)
    return {
        "MATERIA": ins[0], "DEBER": ins[1], "TALLER": ins[2],
        "ACTUACION": ins[3], "LECCION": ins[4], "EVAL": ins[6],
        "PROYECTO": float(man.get("PROYECTO", 0.0) or 0.0),
        "EXAMEN": float(man.get("EXAMEN", 0.0) or 0.0),
    }


def construir_simulacion(curso_id=None, incluir_proy_exam=False):
    cursos_3ro = [c for c in CursoBGU.objects.all().order_by("nombre") if es_curso_3ro(c.nombre)]
    filtrados = [c for c in cursos_3ro if str(c.id) == str(curso_id)] if curso_id else cursos_3ro
    c_ids = [c.id for c in filtrados]
    vacio = {
        "total": 0, "ya_aprueban": 0, "ya_aprueban_t3_bajo7": 0, "por_nivelar": 0,
        "listos": 0, "listos_t3_bajo7": 0, "req_pe": 0, "excede_10": 0, "sin_t1_t2": 0,
    }
    if not c_ids:
        return cursos_3ro, {"por_nivelar": [], "ya_aprueban": [], "sin_t1_t2": [], "stats": vacio}

    ests = list(
        EstudiantePerfil.objects.filter(curso_id__in=c_ids, retirado=False)
        .exclude(cedula="0912457215")
        .exclude(apellidos_nombres__icontains="PRUEBA DOCENTE")
        .select_related("curso").order_by("curso__nombre", "apellidos_nombres")
    )
    eids = [e.id for e in ests]
    ptms = list(PromedioTrimestralMatematica.objects.filter(curso_id__in=c_ids))
    ptm_est = {p.estudiante_id: p for p in ptms if p.estudiante_id}
    ptm_nom = {(p.curso_id, _normalizar_texto(p.apellidos_nombres)): p for p in ptms}
    if eids:
        for p in PromedioTrimestralMatematica.objects.filter(estudiante_id__in=eids):
            ptm_est.setdefault(p.estudiante_id, p)

    mapa_7_c = {c.id: _calcular_7_insumos_curso(c) for c in filtrados}
    mapa_man = obtener_notas_manuales_t3(eids)

    por_niv, ya_ok, sin_t12 = [], [], []
    for est in ests:
        nom = getattr(est, "apellidos_nombres", "") or getattr(est, "nombre_completo", "")
        ptm = ptm_est.get(est.id) or ptm_nom.get((est.curso_id, _normalizar_texto(nom)))
        vals = _combinar_insumos(est, mapa_7_c.get(est.curso_id, {}), mapa_man)
        t1 = _dec2(ptm.trimestre_1) if (ptm and ptm.trimestre_1 is not None) else None
        t2 = _dec2(ptm.trimestre_2) if (ptm and ptm.trimestre_2 is not None) else None
        t3_bd = _dec2(ptm.trimestre_3) if (ptm and ptm.trimestre_3 is not None) else None
        if t1 is None or t2 is None:
            sin_t12.append({"est": est, "nombre": nom, "curso": est.curso.nombre, "t1": t1, "t2": t2, "t3_actual": _t3_desde_dict(vals)})
            continue
        plan = calcular_plan_nivelacion(vals, t1, t2, incluir_proy_exam=incluir_proy_exam)
        fila = {"est": est, "nombre": nom, "curso": est.curso.nombre, "ptm": ptm, "t1": t1, "t2": t2, "t3_bd": t3_bd, "vals_actuales": vals, **plan}
        (ya_ok if plan["estado"] == "YA_APRUEBA" else por_niv).append(fila)

    stats = {
        "total": len(ests),
        "ya_aprueban": len(ya_ok),
        "ya_aprueban_t3_bajo7": sum(1 for f in ya_ok if f["t3_actual"] < SIETE),
        "por_nivelar": len(por_niv),
        "listos": sum(1 for f in por_niv if f["estado"] == "LISTO"),
        "listos_t3_bajo7": sum(1 for f in por_niv if f["t3_bajo_7_ok"]),
        "req_pe": sum(1 for f in por_niv if f["estado"] == "REQ_PROY_EXAM"),
        "excede_10": sum(1 for f in por_niv if f["estado"] == "EXCEDE_10"),
        "sin_t1_t2": len(sin_t12),
    }
    return cursos_3ro, {"por_nivelar": por_niv, "ya_aprueban": ya_ok, "sin_t1_t2": sin_t12, "stats": stats}


def _ultimos_respaldos(limit=5):
    res = []
    for lg in LogEntry.objects.filter(object_repr__startswith=MARCA_RESPALDO).order_by("-action_time")[:limit]:
        try:
            p = json.loads(lg.change_message or "{}")
            if isinstance(p, dict) and p.get("tipo") == "nivelacion_3ero":
                res.append({
                    "id": lg.id, "fecha": lg.action_time, "resumen": lg.object_repr,
                    "n_est": len(p.get("estudiantes", [])), "n_notas": len(p.get("resultados", [])),
                    "revertido": bool(p.get("revertido")),
                })
        except Exception:
            continue
    return res


def _aplicar_nivelacion(request, est_ids_sel, incluir_pe):
    _, sim = construir_simulacion(curso_id=None, incluir_proy_exam=incluir_pe)
    sel = {int(x) for x in est_ids_sel if str(x).isdigit()}
    objs = [f for f in sim["por_nivelar"] if f["est"].id in sel and f["cambios"]]
    if not objs:
        return 0, "No hubo cambios pendientes para los estudiantes seleccionados."

    resp_res, resp_ptm, cursos_af, est_af = [], [], {}, []
    with transaction.atomic():
        for fila in objs:
            est, curso, ptm = fila["est"], fila["est"].curso, fila["ptm"]
            cursos_af[curso.id] = curso
            est_af.append(est.id)
            if ptm is not None:
                resp_ptm.append({
                    "ptm_id": ptm.id,
                    "trimestre_3": str(ptm.trimestre_3) if ptm.trimestre_3 is not None else None,
                    "promedio_final": str(ptm.promedio_final) if ptm.promedio_final is not None else None,
                    "nota_cualitativa": ptm.nota_cualitativa or "",
                    "observacion": ptm.observacion or "",
                    "supletorio": str(ptm.supletorio) if ptm.supletorio is not None else None,
                    "promedio_anual": str(ptm.promedio_anual) if ptm.promedio_anual is not None else None,
                    "observacion_anual": ptm.observacion_anual or "",
                })
            for tipo, (_, nota_nva) in fila["cambios"].items():
                tit = f"[Nota Manual T3] {tipo}"
                ev = Evaluacion.objects.filter(curso=curso, titulo=tit).order_by("id").first()
                if not ev:
                    ev = Evaluacion.objects.create(
                        curso=curso, titulo=tit, trimestre="III",
                        descripcion=f"Registro manual Tercer Trimestre ({tipo}) - habilitado para ingreso sin internet.",
                        enlace_externo="",
                    )
                elif getattr(ev, "trimestre", None) != "III":
                    ev.trimestre = "III"
                    ev.save(update_fields=["trimestre"])
                prev = ResultadoEvaluacion.objects.filter(evaluacion=ev, estudiante=est).first()
                resp_res.append({
                    "evaluacion_id": ev.id, "estudiante_id": est.id, "existed": prev is not None,
                    "nota_obtenida": float(prev.nota_obtenida) if (prev and prev.nota_obtenida is not None) else None,
                    "nota_original": float(prev.nota_original) if (prev and prev.nota_original is not None) else None,
                })
                ResultadoEvaluacion.objects.update_or_create(
                    evaluacion=ev, estudiante=est,
                    defaults={"nota_obtenida": nota_nva, "nota_original": nota_nva},
                )
        for curso in cursos_af.values():
            _sincronizar_t3_desde_plataforma(curso)
        ct = ContentType.objects.get_for_model(CursoBGU)
        LogEntry.objects.create(
            user_id=request.user.id, content_type_id=ct.id, object_id=None,
            object_repr=f"{MARCA_RESPALDO} {len(est_af)} est. / {len(resp_res)} notas"[:200],
            action_flag=CHANGE,
            change_message=json.dumps({
                "tipo": "nivelacion_3ero", "version": 1, "incluir_proy_exam": bool(incluir_pe),
                "estudiantes": est_af, "cursos": list(cursos_af.keys()),
                "resultados": resp_res, "ptms": resp_ptm, "revertido": False,
            }),
        )
    return len(est_af), (
        f"Nivelaci\u00f3n aplicada a {len(est_af)} estudiante(s) "
        f"({len(resp_res)} nota(s) ajustadas en {len(cursos_af)} curso(s)). Respaldo guardado."
    )


def _revertir_respaldo(backup_id):
    lg = LogEntry.objects.filter(id=backup_id, object_repr__startswith=MARCA_RESPALDO).first()
    if not lg:
        return False, "No se encontr\u00f3 el respaldo."
    try:
        payload = json.loads(lg.change_message or "{}")
    except Exception:
        return False, "El respaldo no pudo leerse."
    if payload.get("tipo") != "nivelacion_3ero" or payload.get("revertido"):
        return False, "Este respaldo no es v\u00e1lido o ya fue revertido."
    with transaction.atomic():
        for it in payload.get("resultados", []):
            if it.get("existed"):
                ResultadoEvaluacion.objects.update_or_create(
                    evaluacion_id=it["evaluacion_id"], estudiante_id=it["estudiante_id"],
                    defaults={"nota_obtenida": it.get("nota_obtenida", 0.0), "nota_original": it.get("nota_original", it.get("nota_obtenida", 0.0))},
                )
            else:
                ResultadoEvaluacion.objects.filter(evaluacion_id=it["evaluacion_id"], estudiante_id=it["estudiante_id"]).delete()
        for cid in payload.get("cursos", []):
            c = CursoBGU.objects.filter(id=cid).first()
            if c:
                _sincronizar_t3_desde_plataforma(c)
        for pi in payload.get("ptms", []):
            ptm = PromedioTrimestralMatematica.objects.filter(id=pi["ptm_id"]).first()
            if not ptm:
                continue
            ptm.trimestre_3 = Decimal(pi["trimestre_3"]) if pi.get("trimestre_3") is not None else None
            ptm.promedio_final = Decimal(pi["promedio_final"]) if pi.get("promedio_final") is not None else None
            ptm.nota_cualitativa = pi.get("nota_cualitativa", "")
            ptm.observacion = pi.get("observacion", "")
            ptm.supletorio = Decimal(pi["supletorio"]) if pi.get("supletorio") is not None else None
            ptm.promedio_anual = Decimal(pi["promedio_anual"]) if pi.get("promedio_anual") is not None else None
            ptm.observacion_anual = pi.get("observacion_anual", "")
            ptm.save()
        payload["revertido"] = True
        lg.change_message = json.dumps(payload)
        lg.object_repr = (lg.object_repr + " [REVERTIDO]")[:200]
        lg.save(update_fields=["change_message", "object_repr"])
    return True, f"Se revirtieron {len(payload.get('estudiantes', []))} estudiante(s) a su estado anterior."


def _fmt(val):
    return "&mdash;" if val is None else f"{float(val):.2f}".replace(".", ",")


def _chips_html(cambios):
    if not cambios:
        return '<span class="muted">Sin cambios</span>'
    out = []
    for k, (ant, nvo) in cambios.items():
        cls = "chip-pe" if k in INSUMOS_PE else ("chip-zero" if ant == 0 else "chip-low")
        out.append(f'<span class="chip {cls}">{LBL_HTML.get(k, html.escape(k))}: {ant:.2f} &rarr; <b>{nvo:.2f}</b></span>')
    return " ".join(out)


def _portal_info():
    try:
        from cursos.cierre_portal import portal_estudiante_cerrado, _fecha_cierre
        return bool(portal_estudiante_cerrado()), _fecha_cierre().strftime("%d/%m/%Y %H:%M")
    except Exception:
        return False, "21/12/2026 00:00"


@staff_member_required(login_url="/admin/login/")
def vista_nivelacion_3ero(request):
    curso_id = (request.POST.get("curso_id") or request.GET.get("curso_id") or "").strip()
    incluir_pe = (request.POST.get("incluir_proy_exam") or request.GET.get("incluir_proy_exam") or "") in ("1", "on", "true")
    msg_ok = msg_err = ""
    if request.method == "POST":
        accion = (request.POST.get("accion") or "").strip()
        if accion == "aplicar":
            sels = request.POST.getlist("est_ids")
            if not sels:
                msg_err = "Selecciona al menos un estudiante antes de aplicar."
            else:
                n_ap, txt = _aplicar_nivelacion(request, sels, incluir_pe)
                if n_ap > 0:
                    msg_ok = txt
                else:
                    msg_err = txt
        elif accion == "revertir":
            bid = request.POST.get("backup_id")
            ok, txt = _revertir_respaldo(int(bid)) if (bid and str(bid).isdigit()) else (False, "ID inv\u00e1lido.")
            if ok:
                msg_ok = txt
            else:
                msg_err = txt

    cursos_3ro, sim = construir_simulacion(curso_id=curso_id or None, incluir_proy_exam=incluir_pe)
    st, por_niv, ya_ok, sin_t12 = sim["stats"], sim["por_nivelar"], sim["ya_aprueban"], sim["sin_t1_t2"]
    respaldos = _ultimos_respaldos()
    cerrado, fc_txt = _portal_info()
    csrf_tok = get_token(request)
    pe_q = "&incluir_proy_exam=1" if incluir_pe else ""
    pe_chk = "checked" if incluir_pe else ""

    def _pill(cid, lbl):
        cls = "pill active" if str(curso_id) == str(cid) else "pill"
        qc = f"curso_id={html.escape(str(cid))}" if cid else ""
        qs = f"?{qc}{pe_q if qc else pe_q.lstrip('&')}" if (qc or pe_q) else ""
        return f'<a class="{cls}" href="/docente/nivelacion-3ero/{qs}">{html.escape(lbl)}</a>'

    pills = _pill("", "Todos los 3.\u00ba BGU") + "".join(_pill(c.id, c.nombre) for c in cursos_3ro)
    b_portal = (
        '<div class="banner banner-ok">&#128274; <strong>Aula virtual estudiantil CERRADA.</strong> Es seguro revisar y aplicar la nivelaci&oacute;n.</div>'
        if cerrado else
        f'<div class="banner banner-warn">&#9888;&#65039; <strong>Aula virtual estudiantil a&uacute;n ABIERTA</strong> (cierre autom&aacute;tico: {html.escape(fc_txt)}). Puedes simular y descargar respaldo ahora, y aplicar tras la medianoche.</div>'
    )
    b_msg = (f'<div class="banner banner-ok">&#9989; {html.escape(msg_ok)}</div>' if msg_ok else "") + (f'<div class="banner banner-err">&#10060; {html.escape(msg_err)}</div>' if msg_err else "")

    rows_n = []
    for i, f in enumerate(por_niv, 1):
        ec = f["estado"]
        if ec == "LISTO":
            badge, chk = '<span class="badge b-ok">Listo &rarr; 7,00</span>', ("checked" if f["cambios"] else "")
        elif ec == "REQ_PROY_EXAM":
            badge, chk = f'<span class="badge b-warn">Req. Proy/Exam (m&aacute;x {_fmt(f["max_sin_pe"])})</span>', ""
        else:
            badge, chk = '<span class="badge b-err">Excede 10,00</span>', ""
        tag = ' <span class="tag-mini">T3&lt;7 OK</span>' if f["t3_bajo_7_ok"] else ""
        sub_bd = f'<div class="sub-bd">BD: {_fmt(f["t3_bd"])}</div>' if (f["t3_bd"] is not None and abs(f["t3_bd"] - f["t3_actual"]) >= Decimal("0.02")) else ""
        rows_n.append(
            f'<tr><td class="c"><input type="checkbox" name="est_ids" value="{f["est"].id}" class="chk-est" {chk}></td>'
            f'<td class="c">{i}</td><td>{html.escape(f["curso"])}</td><td><strong>{html.escape(f["nombre"])}</strong></td>'
            f'<td class="r">{_fmt(f["t1"])}</td><td class="r">{_fmt(f["t2"])}</td><td class="r">{_fmt(f["t3_actual"])}{sub_bd}</td>'
            f'<td class="r bad">{_fmt(f["pf_actual"])}</td><td class="r"><strong>{_fmt(f["t3_meta"])}</strong></td>'
            f'<td class="cambios">{_chips_html(f["cambios"])}</td>'
            f'<td class="r">{_fmt(f["t3_nuevo"])}{tag}</td>'
            f'<td class="r {"good" if f["pf_nuevo"] >= SIETE else "bad"}"><strong>{_fmt(f["pf_nuevo"])}</strong></td>'
            f'<td class="c">{badge}</td></tr>'
        )
    tb_niv = "".join(rows_n) or '<tr><td colspan="13" class="empty">&#127881; Ning&uacute;n estudiante de 3.&ordm; BGU con T1 y T2 registrados tiene promedio final menor a 7,00.</td></tr>'

    rows_ok = "".join(
        f'<tr><td class="c">{i}</td><td>{html.escape(f["curso"])}</td><td>{html.escape(f["nombre"])}</td>'
        f'<td class="r">{_fmt(f["t1"])}</td><td class="r">{_fmt(f["t2"])}</td>'
        f'<td class="r">{_fmt(f["t3_actual"])}{" <span class=tag-mini>T3&lt;7 intacto</span>" if f["t3_actual"] < SIETE else ""}</td>'
        f'<td class="r good"><strong>{_fmt(f["pf_actual"])}</strong></td></tr>'
        for i, f in enumerate(ya_ok, 1)
    ) or '<tr><td colspan="7" class="empty">Sin registros.</td></tr>'
    sec_ok = (
        f'<details class="card" {"" if por_niv else "open"}><summary>Estudiantes intactos con Final &ge; 7,00 ({len(ya_ok)} &mdash; {st["ya_aprueban_t3_bajo7"]} con T3 &lt; 7,00 no modificados)</summary>'
        '<div class="tbl-wrap"><table><thead><tr><th class="c">#</th><th>Curso</th><th>Estudiante</th><th class="r">T1</th><th class="r">T2</th><th class="r">T3</th><th class="r">Final</th></tr></thead>'
        f'<tbody>{rows_ok}</tbody></table></div></details>'
    )

    sec_sin = ""
    if sin_t12:
        rs = "".join(
            f'<tr><td class="c">{i}</td><td>{html.escape(f["curso"])}</td><td>{html.escape(f["nombre"])}</td>'
            f'<td class="r">{_fmt(f["t1"])}</td><td class="r">{_fmt(f["t2"])}</td><td class="r">{_fmt(f["t3_actual"])}</td></tr>'
            for i, f in enumerate(sin_t12, 1)
        )
        sec_sin = (
            f'<div class="card"><h2>Estudiantes sin T1 o T2 registrados ({len(sin_t12)})</h2>'
            '<p class="muted" style="margin-bottom:8px;">No se modifican porque falta importar T1/T2 desde <a href="/docente/importar-excel-trimestres/">Importar Excel (I y II Trim.)</a>.</p>'
            f'<div class="tbl-wrap"><table><thead><tr><th class="c">#</th><th>Curso</th><th>Estudiante</th><th class="r">T1</th><th class="r">T2</th><th class="r">T3 vivo</th></tr></thead><tbody>{rs}</tbody></table></div></div>'
        )

    sec_resp = ""
    if respaldos:
        rr = []
        for r in respaldos:
            acc = '<span class="muted">Ya revertido</span>' if r["revertido"] else (
                f'<form method="post" style="margin:0;" onsubmit="return confirm(\'Revertir {r["n_est"]} estudiante(s)?\');">'
                f'<input type="hidden" name="csrfmiddlewaretoken" value="{html.escape(csrf_tok)}">'
                f'<input type="hidden" name="accion" value="revertir"><input type="hidden" name="backup_id" value="{r["id"]}">'
                f'<input type="hidden" name="curso_id" value="{html.escape(curso_id)}">'
                f'<input type="hidden" name="incluir_proy_exam" value="{"1" if incluir_pe else ""}">'
                '<button type="submit" class="btn btn-sec btn-sm">&#8634; Revertir</button></form>'
            )
            rr.append(f'<tr><td>{r["fecha"].strftime("%d/%m/%Y %H:%M")}</td><td>{html.escape(r["resumen"])}</td><td class="c">{r["n_est"]}</td><td class="c">{r["n_notas"]}</td><td class="c">{acc}</td></tr>')
        sec_resp = f'<div class="card"><h2>Respaldos internos (Revertir ajuste)</h2><div class="tbl-wrap"><table><thead><tr><th>Fecha</th><th>Detalle</th><th class="c">Estudiantes</th><th class="c">Notas</th><th class="c">Acci&oacute;n</th></tr></thead><tbody>{"".join(rr)}</tbody></table></div></div>'

    csv_url = f"/docente/nivelacion-3ero/csv/?curso_id={html.escape(curso_id)}{pe_q}"
    warn_js = "true" if not cerrado else "false"
    nl = r"\n\n"
    html_out = f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nivelaci&oacute;n 3.&ordm; BGU &bull; U.E. Dr. Enrique Noboa</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#f4f7f5;color:#10231c;font-size:14px}}
.topbar{{background:linear-gradient(90deg,#07291f,#0f513c);color:#fff;padding:14px 20px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;border-bottom:3px solid #d4a223}}
.topbar h1{{font-size:18px;font-weight:800}}.topbar small{{display:block;color:#cbe5da;font-size:12px}}
.navlinks{{display:flex;flex-wrap:wrap;gap:8px}}.navlinks a{{background:rgba(255,255,255,.12);color:#fff;text-decoration:none;padding:7px 12px;border-radius:8px;font-weight:700;font-size:12px;border:1px solid rgba(255,255,255,.2)}}
.wrap{{max-width:1380px;margin:16px auto;padding:0 16px 36px}}
.banner{{padding:11px 15px;border-radius:11px;margin-bottom:12px;font-size:13px;border:1px solid}}
.banner-ok{{background:#e6f4ef;border-color:#86c9b2;color:#0b3d2e}}.banner-warn{{background:#fef7e0;border-color:#eab93b;color:#6c4e07}}.banner-err{{background:#fdecec;border-color:#f0a3a3;color:#7a1f1f}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-bottom:14px}}
.kpi{{background:#fff;border:1px solid #e1eae5;border-radius:12px;padding:12px 14px}}.kpi .lbl{{font-size:11px;color:#5a6e66;font-weight:700;text-transform:uppercase}}.kpi .val{{font-size:24px;font-weight:800;color:#0b3d2e;margin-top:2px}}.kpi .sub{{font-size:11px;color:#5a6e66}}
.kpi.warn .val{{color:#b45309}}.kpi.err .val{{color:#b91c1c}}.kpi.ok .val{{color:#047857}}
.card{{background:#fff;border:1px solid #e1eae5;border-radius:12px;padding:14px;margin-bottom:14px}}.card h2{{font-size:15px;font-weight:800;color:#0b3d2e;margin-bottom:8px}}
summary{{font-size:14.5px;font-weight:800;color:#0b3d2e;cursor:pointer;list-style:none}}summary::before{{content:"+ ";color:#156b50}}details[open] summary::before{{content:"- "}}details[open] summary{{margin-bottom:10px}}
.pills{{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}}.pill{{padding:5px 10px;border-radius:999px;border:1px solid #cbd5d0;color:#1f3a31;text-decoration:none;font-size:12px;font-weight:700;background:#f8fbf9}}.pill.active{{background:#0b3d2e;border-color:#0b3d2e;color:#fff}}
.controls{{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;padding-top:10px;border-top:1px solid #edf2ef}}
.btn{{display:inline-flex;align-items:center;gap:5px;padding:8px 14px;border-radius:8px;font-weight:800;font-size:12.5px;cursor:pointer;text-decoration:none;border:none}}
.btn-pri{{background:#0b3d2e;color:#fff}}.btn-sec{{background:#eef4f1;color:#0b3d2e;border:1px solid #bfd4cb}}.btn-sm{{padding:4px 9px;font-size:11.5px}}
.tbl-wrap{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;font-size:12px}}th,td{{padding:7px 7px;border-bottom:1px solid #e6eeea;vertical-align:middle}}th{{background:#f0f6f3;color:#0b3d2e;font-weight:800;text-align:left}}
.c{{text-align:center}}.r{{text-align:right;white-space:nowrap}}.good{{color:#047857}}.bad{{color:#b91c1c}}.muted{{color:#5a6e66;font-size:11.5px}}.empty{{text-align:center;padding:20px;color:#047857;font-weight:700}}
.cambios{{min-width:240px;line-height:1.7}}.chip{{display:inline-block;padding:2px 6px;border-radius:6px;font-size:11px;margin:1px 3px 1px 0;white-space:nowrap}}
.chip-zero{{background:#e0f2fe;color:#075985;border:1px solid #7dd3fc}}.chip-low{{background:#fef3c7;color:#92400e;border:1px solid #fcd34d}}.chip-pe{{background:#f3e8ff;color:#6b21a8;border:1px solid #d8b4fe}}
.badge{{display:inline-block;padding:2px 7px;border-radius:999px;font-size:10.5px;font-weight:800;white-space:nowrap}}.b-ok{{background:#dcfce7;color:#166534}}.b-warn{{background:#fef3c7;color:#92400e}}.b-err{{background:#fee2e2;color:#991b1b}}
.tag-mini{{display:inline-block;background:#e6f4ef;color:#0b3d2e;font-size:9.5px;font-weight:800;padding:1px 4px;border-radius:4px;margin-left:3px}}.sub-bd{{font-size:10px;color:#b45309;font-weight:700}}
.legend{{display:flex;flex-wrap:wrap;gap:10px;margin-top:8px;font-size:11.5px;color:#475c54}}
</style></head><body>
<header class="topbar"><div><h1>&#127919; Nivelaci&oacute;n Final 3.&ordm; BGU</h1><small>Meta: Promedio Final = 7,00 &bull; Permite T3 &lt; 7,00 &bull; Nunca toca aprobados &bull; Tope 10,00</small></div>
<nav class="navlinks"><a href="/docente/">&#8592; Panel Docente</a><a href="/docente/promedios-trimestrales/">Promedios Trim.</a><a href="/docente/promocion-cursos/">Promoci&oacute;n</a><a href="/admin/">Admin</a></nav></header>
<main class="wrap">{b_portal}{b_msg}
<section class="kpis">
<div class="kpi"><div class="lbl">Estudiantes 3.&ordm;</div><div class="val">{st["total"]}</div><div class="sub">Activos en filtro</div></div>
<div class="kpi ok"><div class="lbl">Ya aprueban (&ge;7)</div><div class="val">{st["ya_aprueban"]}</div><div class="sub">{st["ya_aprueban_t3_bajo7"]} con T3 &lt; 7 intactos</div></div>
<div class="kpi"><div class="lbl">Listos para 7,00</div><div class="val">{st["listos"]}</div><div class="sub">{st["listos_t3_bajo7"]} quedan con T3 &lt; 7</div></div>
<div class="kpi warn"><div class="lbl">Req. Proy/Examen</div><div class="val">{st["req_pe"]}</div><div class="sub">6 insumos no alcanzan</div></div>
<div class="kpi err"><div class="lbl">Excede 10,00</div><div class="val">{st["excede_10"]}</div><div class="sub">T1+T2 &lt; 11,00</div></div>
<div class="kpi"><div class="lbl">Sin T1 o T2</div><div class="val">{st["sin_t1_t2"]}</div><div class="sub">No se modifican</div></div>
</section>
<section class="card"><div class="pills">{pills}</div>
<div class="controls">
<form method="get" action="/docente/nivelacion-3ero/" style="margin:0;"><input type="hidden" name="curso_id" value="{html.escape(curso_id)}">
<label style="display:flex;align-items:center;gap:7px;font-weight:700;font-size:12.5px;cursor:pointer;"><input type="checkbox" name="incluir_proy_exam" value="1" {pe_chk} onchange="this.form.submit()"> Permitir ajustar Proyecto y Examen si los 6 insumos no alcanzan</label></form>
<div style="display:flex;flex-wrap:wrap;gap:8px;"><a class="btn btn-sec" href="{csv_url}">&#128190; Descargar CSV respaldo</a><button type="button" class="btn btn-pri" id="btn-aplicar">&#9889; Aplicar a seleccionados</button></div>
</div>
<div class="legend"><span><span class="chip chip-zero">Azul</span> Cero / vac&iacute;o (prioridad 1)</span><span><span class="chip chip-low">Amarillo</span> Nota baja (prioridad 2)</span><span><span class="chip chip-pe">Morado</span> Proyecto / Examen (opcional)</span></div>
</section>
<form method="post" id="form-aplicar" action="/docente/nivelacion-3ero/">
<input type="hidden" name="csrfmiddlewaretoken" value="{html.escape(csrf_tok)}"><input type="hidden" name="accion" value="aplicar">
<input type="hidden" name="curso_id" value="{html.escape(curso_id)}"><input type="hidden" name="incluir_proy_exam" value="{"1" if incluir_pe else ""}">
<section class="card"><h2>Estudiantes con Promedio Final &lt; 7,00 ({len(por_niv)})</h2><div class="tbl-wrap"><table>
<thead><tr><th class="c"><input type="checkbox" id="chk-todos"></th><th class="c">#</th><th>Curso</th><th>Estudiante</th><th class="r">T1</th><th class="r">T2</th><th class="r">T3 act.</th><th class="r">Final act.</th><th class="r">T3 meta</th><th>Cambios propuestos (III Trim.)</th><th class="r">T3 nvo.</th><th class="r">Final nvo.</th><th class="c">Estado</th></tr></thead>
<tbody>{tb_niv}</tbody></table></div></section></form>
{sec_sin}{sec_resp}{sec_ok}</main>
<script>(function(){{
var pa={warn_js},ct=document.getElementById("chk-todos"),ch=function(){{return Array.from(document.querySelectorAll(".chk-est"));}};
if(ct)ct.addEventListener("change",function(){{ch().forEach(function(c){{c.checked=ct.checked;}});}});
var b=document.getElementById("btn-aplicar"),f=document.getElementById("form-aplicar");
if(b&&f)b.addEventListener("click",function(){{var n=ch().filter(function(c){{return c.checked;}}).length;if(!n){{alert("Selecciona al menos un estudiante.");return;}}
var ex=pa?"{nl}ATENCION: El aula virtual estudiantil aun figura ABIERTA. Se recomienda esperar a las 00:00.":"";
if(confirm("Se ajustaran las notas manuales T3 para "+n+" estudiante(s) con respaldo reversible."+ex+"{nl}Continuar?"))f.submit();}});
}})();</script></body></html>"""
    return HttpResponse(html_out, content_type="text/html; charset=utf-8")


@staff_member_required(login_url="/admin/login/")
def vista_nivelacion_3ero_csv(request):
    curso_id = (request.GET.get("curso_id") or "").strip()
    incluir_pe = (request.GET.get("incluir_proy_exam") or "") in ("1", "on", "true")
    _, sim = construir_simulacion(curso_id=curso_id or None, incluir_proy_exam=incluir_pe)
    resp = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    resp["Content-Disposition"] = 'attachment; filename="Nivelacion_3ro_BGU_Respaldo.csv"'
    w = csv.writer(resp, delimiter=";")
    w.writerow([
        "Curso", "Estudiante", "Estado", "T1", "T2", "T3_Actual", "Final_Actual",
        "T3_Meta", "T3_Nuevo", "Final_Nuevo", "Cambios_Propuestos",
        "Mat_Act", "Deb_Act", "Tal_Act", "Act_Act", "Lec_Act", "Eva_Act", "Proy_Act", "Exam_Act",
    ])
    for f in sim["por_nivelar"]:
        va = f["vals_actuales"]
        chg = " | ".join(f"{LBL_CSV.get(k, k)}: {a:.2f}->{b:.2f}" for k, (a, b) in f["cambios"].items()) or "Sin cambios"
        w.writerow([f["curso"], f["nombre"], f["estado"], f["t1"], f["t2"], f["t3_actual"], f["pf_actual"], f["t3_meta"], f["t3_nuevo"], f["pf_nuevo"], chg, va["MATERIA"], va["DEBER"], va["TALLER"], va["ACTUACION"], va["LECCION"], va["EVAL"], va["PROYECTO"], va["EXAMEN"]])
    for f in sim["ya_aprueban"]:
        va = f["vals_actuales"]
        w.writerow([f["curso"], f["nombre"], "YA_APRUEBA_INTACTO", f["t1"], f["t2"], f["t3_actual"], f["pf_actual"], f["t3_actual"], f["t3_actual"], f["pf_actual"], "Sin cambios", va["MATERIA"], va["DEBER"], va["TALLER"], va["ACTUACION"], va["LECCION"], va["EVAL"], va["PROYECTO"], va["EXAMEN"]])
    return resp
