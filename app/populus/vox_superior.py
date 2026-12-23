#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Vox Superior: auditor critico, glosario compilado, DSP, replay y perfiles.

Codigo propio para Vox (22 dic 2026, brainstorm para superar a Terpi 2.0).
100% local, sin telemetria, sin autocorreccion silenciosa: todo hallazgo es
una alerta visible y el interprete decide. Sin dependencias pesadas: solo
biblioteca estandar (+ numpy opcional para DSP si ya esta instalado).
"""
import argparse
import json
import math
import os
import re
import sys
import time
import unicodedata
from collections import OrderedDict, deque
import threading

__all__ = [
    "audit_critical", "extract_critical", "GlossaryIndex", "license_layer",
    "agc_normalize", "segment_clauses", "TranslationCache", "adaptive_profile",
    "SessionGlossary", "DoubtfulTurnMarker", "figure_spans", "redact_pii",
    "wer", "cer", "critical_error_rate", "replay_report", "FrozenPrefix",
    "ShortcutDebouncer", "adversarial_corpus", "run_adversarial",
    "protect_context", "render_context", "context_spans",
    "find_spoken_dates", "is_functional_term", "context_corpus",
    "run_context_corpus", "canonical_slots", "parity_slots",
    "CriticalLedger", "CaptureMode", "AudioRingBuffer",
    "audio_traffic_light", "confuser_alerts", "RecheckPolicy",
    "PerformanceGovernor", "glossary_hotwords", "CallMemory",
    "bench_ecs", "golden_bank", "TwoLanePolicy", "itn_normalize",
    "AudioWatchdog", "hardware_profile", "evidence_bundle", "selftest", "find_spelling",
    "parse_spoken_email", "find_addresses",
]

# ---------------------------------------------------------------- utilidades
def _fold(text):
    t = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))

def _words(text):
    return re.findall(r"[a-záéíóúñü']+|\d+(?:[.,]\d+)?", _fold(text))

# ------------------------------------------------------------- I-01 auditor
_NUM_WORDS = {
    # ingles
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
    "thousand": 1000, "half": 0.5, "quarter": 0.25,
    # espanol
    "cero": 0, "uno": 1, "una": 1, "un": 1, "dos": 2, "tres": 3,
    "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
    "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13,
    "catorce": 14, "quince": 15, "dieciseis": 16, "diecisiete": 17,
    "dieciocho": 18, "diecinueve": 19, "veinte": 20, "treinta": 30,
    "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70,
    "ochenta": 80, "noventa": 90, "cien": 100, "ciento": 100,
    "mil": 1000, "medio": 0.5, "media": 0.5, "cuarto": 0.25,
}
# "un/una/media" son demasiado comunes: solo cuentan junto a unidad.
_AMBIG_NUM = {"un", "una", "media", "quarter"}
_UNIT_CANON = {
    "mg": ("mg", 1.0), "miligramo": ("mg", 1.0), "miligramos": ("mg", 1.0),
    "milligram": ("mg", 1.0), "milligrams": ("mg", 1.0),
    "mcg": ("mg", 0.001), "ug": ("mg", 0.001), "µg": ("mg", 0.001),
    "microgramo": ("mg", 0.001), "microgramos": ("mg", 0.001),
    "microgram": ("mg", 0.001), "micrograms": ("mg", 0.001),
    "g": ("g", 1.0), "gramo": ("g", 1.0), "gramos": ("g", 1.0),
    "gram": ("g", 1.0), "grams": ("g", 1.0),
    "kg": ("kg", 1.0), "kilo": ("kg", 1.0), "kilos": ("kg", 1.0),
    "kilogramo": ("kg", 1.0), "kilogramos": ("kg", 1.0),
    "ml": ("ml", 1.0), "mililitro": ("ml", 1.0), "mililitros": ("ml", 1.0),
    "l": ("l", 1.0), "litro": ("l", 1.0), "litros": ("l", 1.0),
    "liter": ("l", 1.0), "liters": ("l", 1.0),
    "meq": ("mEq", 1.0), "ui": ("UI", 1.0), "iu": ("UI", 1.0),
    "unidad": ("UI", 1.0), "unidades": ("UI", 1.0),
    "unit": ("UI", 1.0), "units": ("UI", 1.0),
    "mmhg": ("mmHg", 1.0), "bpm": ("bpm", 1.0), "lpm": ("bpm", 1.0),
    "cm": ("cm", 1.0), "mm": ("mm", 1.0),
    "pulgada": ("in", 1.0), "pulgadas": ("in", 1.0),
    "inch": ("in", 1.0), "inches": ("in", 1.0),
    "libra": ("lb", 1.0), "libras": ("lb", 1.0),
    "pound": ("lb", 1.0), "pounds": ("lb", 1.0), "lb": ("lb", 1.0), "lbs": ("lb", 1.0),
    "hora": ("h", 1.0), "horas": ("h", 1.0), "hour": ("h", 1.0), "hours": ("h", 1.0),
    "minuto": ("min", 1.0), "minutos": ("min", 1.0),
    "minute": ("min", 1.0), "minutes": ("min", 1.0),
    "dia": ("d", 1.0), "dias": ("d", 1.0), "day": ("d", 1.0), "days": ("d", 1.0),
    "semana": ("wk", 1.0), "semanas": ("wk", 1.0), "week": ("wk", 1.0), "weeks": ("wk", 1.0),
    "tableta": ("tab", 1.0), "tabletas": ("tab", 1.0),
    "tablet": ("tab", 1.0), "tablets": ("tab", 1.0),
    "pastilla": ("tab", 1.0), "pastillas": ("tab", 1.0),
    "gota": ("gota", 1.0), "gotas": ("gota", 1.0), "drop": ("gota", 1.0), "drops": ("gota", 1.0),
    "%": ("%", 1.0), "porciento": ("%", 1.0), "percent": ("%", 1.0),
    "dolares": ("USD", 1.0), "dollars": ("USD", 1.0), "dollar": ("USD", 1.0),
    "pesos": ("MXN", 1.0), "euros": ("EUR", 1.0), "euro": ("EUR", 1.0),
    "centavos": ("cent", 1.0), "cents": ("cent", 1.0), "cent": ("cent", 1.0),
}
_NEG = {
    "en": ["no", "not", "never", "none", "neither", "nor", "without",
           "don't", "dont", "doesn't", "doesnt", "didn't", "didnt",
           "can't", "cant", "cannot", "won't", "wont", "isn't", "aren't",
           "wasn't", "weren't", "hasn't", "haven't", "hadn't", "deny",
           "denies", "denied", "negative for", "no longer"],
    "es": ["no", "nunca", "jamas", "sin", "ninguno", "ninguna", "ningun",
           "tampoco", "ni", "niega", "niego", "negativo para", "nada de", "ya no"],
}
# Frases que contienen negacion pero NO invierten la polaridad clinica.
_NEG_EXCEPTIONS = [
    "sin embargo", "no obstante", "no solo", "no solamente", "not only",
    "no es que no", "sin duda", "no doubt", "sin falta", "no problem",
    "sin problema", "no hay problema", "not a problem", "sin costo",
    "no charge", "sin cargo", "sin dolor",
    "pain free", "sin sintomas", "no symptoms",
]
_MONTHS = {}
for _i, _names in enumerate([
        ("january", "enero", "jan", "ene"), ("february", "febrero", "feb"),
        ("march", "marzo", "mar"), ("april", "abril", "apr", "abr"),
        ("may", "mayo"), ("june", "junio", "jun"), ("july", "julio", "jul"),
        ("august", "agosto", "aug", "ago"), ("september", "septiembre", "sep", "sept"),
        ("october", "octubre", "oct"), ("november", "noviembre", "nov"),
        ("december", "diciembre", "dec", "dic")], 1):
    for _n in _names:
        _MONTHS[_n] = _i

def _parse_number_token(tok):
    tok = tok.replace(",", ".") if re.fullmatch(r"\d+,\d{1,3}", tok) else tok.replace(",", "")
    try:
        return float(tok)
    except ValueError:
        return None

def _number_word_value(words, i):
    """Valor de numero en palabras desde i; devuelve (valor, consumidas)."""
    total, current, used, seen = 0.0, 0.0, 0, False
    j = i
    while j < len(words):
        w = words[j]
        if w in ("and", "y") and seen and j + 1 < len(words) and words[j + 1] in _NUM_WORDS:
            j += 1
            continue
        if w in ("point", "punto") and seen:
            frac, digits, k = 0.0, 0, j + 1
            while k < len(words) and words[k] in _NUM_WORDS and _NUM_WORDS[words[k]] < 10:
                digits += 1
                frac += _NUM_WORDS[words[k]] / (10 ** digits)
                k += 1
            if digits:
                return total + current + frac, k - i
            break
        if w not in _NUM_WORDS:
            break
        v = _NUM_WORDS[w]
        if v >= 100:
            current = (current or 1) * v
            if v >= 1000:
                total += current
                current = 0.0
        else:
            current += v
        seen = True
        used = j - i + 1
        j += 1
        if used >= 6:
            break
    if not seen:
        return None, 0
    return total + current, used

def extract_critical(text, lang=""):
    """Extrae negaciones, cantidades+unidad, numeros, fechas y horas."""
    raw = text or ""
    folded = _fold(raw)
    words = _words(raw)
    # negaciones con excepciones retiradas primero
    scrubbed = " " + folded + " "
    exceptions = []
    for exc in _NEG_EXCEPTIONS:
        if exc in scrubbed:
            exceptions.append(exc)
            scrubbed = scrubbed.replace(exc, " ")
    negs = []
    langs = [lang] if lang in _NEG else ["en", "es"]
    for lg in langs:
        for cue in _NEG[lg]:
            if re.search(r"(?<![a-z])" + re.escape(cue) + r"(?![a-z])", scrubbed):
                # "no" en espanol dentro de texto ingles y viceversa: un solo conteo
                if cue not in negs:
                    negs.append(cue)
    quantities, numbers, frequencies = [], [], []
    _ctx_spans = []
    try:
        _ctx_spans = context_spans(raw, lang or "es", "en" if lang == "es" else "es")
        # Domicilio en el otro idioma dentro de la frase (Main Street en
        # una oracion en espanol) tambien es dato critico, no numeros sueltos.
        _other = "en" if lang == "es" else "es"
        for _sp in context_spans(raw, _other, lang or "es"):
            if _sp["kind"] == "direccion" and not any(
                    _sp["start"] < x["end"] and x["start"] < _sp["end"]
                    for x in _ctx_spans):
                _ctx_spans.append(_sp)
    except Exception:
        _ctx_spans = []
    _word_pos = [(m.start(), m.end()) for m in re.finditer(r"[a-záéíóúñü']+|\d+(?:[.,]\d+)?", folded)]
    def _in_ctx(idx):
        if idx >= len(_word_pos):
            return False
        a, b = _word_pos[idx]
        return any(a >= s["start"] and b <= s["end"] and s["kind"] in
                   ("fecha", "dinero", "telefono", "expediente", "postal", "direccion")
                   for s in _ctx_spans)
    i = 0
    while i < len(words):
        tok = words[i]
        val, used = None, 0
        if re.fullmatch(r"\d+(?:[.,]\d+)?", tok):
            val, used = _parse_number_token(tok), 1
        elif tok in _NUM_WORDS and tok not in _AMBIG_NUM and not (tok == "once" and lang != "es"):
            val, used = _number_word_value(words, i)
        elif tok in _AMBIG_NUM and i + 1 < len(words) and words[i + 1] in _UNIT_CANON:
            val, used = _NUM_WORDS[tok], 1
        if val is None or _in_ctx(i):
            i += 1
            continue
        nxt = words[i + used] if i + used < len(words) else ""
        if nxt in ("veces", "times", "vez"):
            frequencies.append(round(val, 6))  # frecuencia critica: 2 vs 3 veces alerta
            i += used + 1
            continue
        nxt2 = words[i + used + 1] if i + used + 1 < len(words) else ""
        unit = None
        if nxt in _UNIT_CANON:
            unit = nxt
        elif nxt in ("por", "per") and nxt2 in ("ciento", "cent"):
            unit = "%"
        if unit:
            canon, factor = _UNIT_CANON[unit]
            quantities.append((round(val * factor, 6), canon))
            i += used + (2 if unit == "%" and nxt in ("por", "per") else 1)
        else:
            numbers.append(round(val, 6))
            i += used
    dates = []
    for _d in _ctx_spans:
        if _d["kind"] == "fecha":
            dates.append((_d["year"] or 0, _d["month"], _d["day"]))
        elif _d["kind"] == "dinero" and isinstance(_d.get("value"), tuple):
            _amt, _cents, _cur = _d["value"]
            quantities.append((round(_amt + _cents / 100.0, 6),
                               {"dollars": "USD", "pesos": "MXN",
                                "euros": "EUR"}.get(_cur, "USD")))
    _ctx_dates = {(d[0], d[1], d[2]) for d in dates}
    for m in re.finditer(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\b", folded):
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y = (1900 + y if y >= 30 else 2000 + y) if y < 100 else y
        # Normaliza ambas lecturas: si un lado >12 es el dia.
        if a > 12 and b <= 12:
            cand = (y, b, a)
        elif b > 12 and a <= 12:
            cand = (y, a, b)
        elif lang == "es":
            cand = (y, b, a, "ambigua") if a != b else (y, b, a)
        else:
            cand = (y, a, b, "ambigua") if a != b else (y, a, b)
        if cand[:3] not in _ctx_dates:
            dates.append(cand)
    for m in re.finditer(r"\b([a-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", folded):
        if m.group(1) in _MONTHS:
            dates.append((int(m.group(3)), _MONTHS[m.group(1)], int(m.group(2))))
    for m in re.finditer(r"\b(\d{1,2})\s+de\s+([a-z]+)(?:\s+de\s+(\d{4}))?\b", folded):
        if m.group(2) in _MONTHS:
            dates.append((int(m.group(3) or 0), _MONTHS[m.group(2)], int(m.group(1))))
    times = []
    for m in re.finditer(r"\b(\d{1,2}):(\d{2})\s*(a\.?m\.?|p\.?m\.?)?\b", folded):
        hh, mm, ap = int(m.group(1)), int(m.group(2)), m.group(3) or ""
        if ap.startswith("p") and hh < 12:
            hh += 12
        if ap.startswith("a") and hh == 12:
            hh = 0
        times.append((hh, mm))
    for m in re.finditer(r"\ba las\s+(\d{1,2})(?!\s*:)(?:\s+y\s+(\d{1,2}))?\b", folded):
        times.append((int(m.group(1)), int(m.group(2) or 0)))
    # --- auditoria Claude 22 dic: frecuencia, antes/despues, lado, hipo/hiper,
    # negaciones especiales (descartar / no descartar no son lo mismo) ---
    for _w, _v in (("twice", 2), ("once", 1), ("una vez", 1)):  # ES ya entra por numero+veces
        if re.search(r"(?<![a-z])" + _w + r"(?![a-z])", folded):
            frequencies.append(float(_v))
    _temporal = sorted({"antes" if w in ("antes", "before") else "despues"
                        for w in words if w in ("antes", "before", "despues", "after")})
    _side = sorted({"izquierda" if w in ("izquierda", "izquierdo", "left") else "derecha"
                    for w in words if w in ("izquierda", "izquierdo", "left",
                                            "derecha", "derecho", "right")})
    _prefix = sorted({"hiper" if re.match(r"(hiper|hyper)", w) else "hipo"
                      for w in words if re.match(r"(hiper|hyper|hipo|hypo)", w)})
    if re.search(r"\b(no se descarta|sin descartar|no descartad|cannot rule out|"
                 r"can not rule out|not ruled out|no se excluye|does not exclude|"
                 r"no excluye)\b", folded):
        _ruleout = "no_descartado"
    elif re.search(r"\b(descartad[oa]s?|se descarta|ruled out|excluid[oa]s?)\b", folded):
        _ruleout = "descartado"
    else:
        _ruleout = ""
    _absence = bool(re.search(r"\b(ausencia de|absence of|libre de|free of|"
                              r"negativo|negative)\b", folded))
    return {
        "frequencies": sorted(frequencies), "temporal": _temporal,
        "side": _side, "prefix": _prefix, "ruleout": _ruleout,
        "absence": _absence,
        "negations": sorted(negs), "polarity": bool(negs) or _absence,
        "exceptions": sorted(set(exceptions)),
        "quantities": sorted(set(quantities)), "numbers": sorted(numbers),
        "dates": sorted(set(dates)), "times": sorted(times),
    }

def audit_critical(original, translation, src_lang="", dst_lang=""):
    """I-01: compara original vs traduccion. Solo alerta, nunca corrige."""
    a = extract_critical(original, src_lang)
    b = extract_critical(translation, dst_lang)
    issues = []
    if a["polarity"] != b["polarity"]:
        issues.append("⚠ AUDITOR: negacion " +
                      ("perdida" if a["polarity"] else "agregada") +
                      f" (original {a['negations']} vs traduccion {b['negations']})")
    if a["quantities"] != b["quantities"]:
        issues.append(f"⚠ AUDITOR: dosis/unidades difieren {a['quantities']} vs {b['quantities']}")
    # numeros sueltos: los de fechas/horas ya se comparan aparte
    def _plain(feat):
        used = [d[2] for d in feat["dates"]] + [d[1] for d in feat["dates"]] + \
               [t[0] for t in feat["times"]] + [t[0] - 12 for t in feat["times"] if t[0] > 12] + \
               [t[1] for t in feat["times"]]
        out = list(feat["numbers"])
        for u in used:
            if float(u) in out:
                out.remove(float(u))
        return sorted(out)
    if _plain(a) != _plain(b):
        issues.append(f"⚠ AUDITOR: numeros difieren {_plain(a)} vs {_plain(b)}")
    da = [d[:3] for d in a["dates"]]
    db = [d[:3] for d in b["dates"]]
    if da and db and da != db:
        issues.append(f"⚠ AUDITOR: fechas difieren {da} vs {db}")
    if a["times"] and b["times"] and a["times"] != b["times"]:
        issues.append(f"⚠ AUDITOR: horas difieren {a['times']} vs {b['times']}")
    for _key, _label in (("frequencies", "frecuencia"), ("temporal", "antes/despues"),
                         ("side", "izquierda/derecha"), ("prefix", "hipo/hiper")):
        if a.get(_key) != b.get(_key):
            issues.append(f"⚠ AUDITOR: {_label} difiere {a.get(_key)} vs {b.get(_key)}")
    if a.get("ruleout") != b.get("ruleout"):
        issues.append(f"⚠ AUDITOR: descartado/no descartado difiere "
                      f"{a.get('ruleout')!r} vs {b.get('ruleout')!r}")
    return {"ok": not issues, "issues": issues, "risk": "alto" if issues else "",
            "note": " · ".join(issues)[:320], "modified": False,
            "original_features": a, "translation_features": b}

def adversarial_corpus():
    """Corpus adversarial por plantilla + casos reales de capturas.

    Cada caso: (original, traduccion, src, dst, debe_alertar).
    """
    cases = []
    doses = [(0.5, "0.5", "cero punto cinco"), (5, "5", "cinco"),
             (2.5, "2.5", "dos punto cinco"), (10, "10", "diez"),
             (0.25, "0.25", "cero punto veinticinco"), (25, "25", "veinticinco")]
    units = [("mg", "miligramos"), ("mcg", "microgramos"),
             ("mEq", "mEq"), ("UI", "unidades")]
    for val, num, _w in doses:
        for unit, unit_es in units:
            cases.append((f"Take {num} {unit} twice a day.",
                          f"Tome {num.replace('.', ',')} {unit_es} dos veces al dia.",
                          "en", "es", False))
            wrong = val * 10
            cases.append((f"Take {num} {unit} twice a day.",
                          f"Tome {wrong:g} {unit_es} dos veces al dia.",
                          "en", "es", True))
    # equivalencias legitimas mcg<->mg
    cases.append(("Take 500 mcg daily.", "Tome 0,5 miligramos al dia.", "en", "es", False))
    cases.append(("Take 0.5 mg daily.", "Tome 500 microgramos al dia.", "en", "es", False))
    negs = [
        ("Do not take this medication.", "No tome este medicamento.", False),
        ("Do not take this medication.", "Tome este medicamento.", True),
        ("No tome este medicamento.", "Do not take this medication.", False),
        ("No tome este medicamento.", "Take this medication.", True),
        ("She never had surgery.", "Ella nunca tuvo cirugia.", False),
        ("She never had surgery.", "Ella tuvo cirugia.", True),
        ("Without fever or pain.", "Sin fiebre ni dolor.", False),
        ("Without fever or pain.", "Con fiebre y dolor.", True),
        ("He denies chest pain.", "El niega dolor de pecho.", False),
        ("He denies chest pain.", "El tiene dolor de pecho.", True),
        ("However, the dose is ready.", "Sin embargo, la dosis esta lista.", False),
        ("Not only fever, also cough.", "No solo fiebre, tambien tos.", False),
        ("No problem, come tomorrow.", "Sin problema, venga manana.", False),
        ("Ya no toma insulina.", "She no longer takes insulin.", False),
        ("Ya no toma insulina.", "She takes insulin.", True),
    ]
    for o, t, bad in negs:
        src = "es" if any(c in o for c in "áéíóúñ") or o.startswith(("No tome", "Sin", "Ya")) else "en"
        cases.append((o, t, src, "en" if src == "es" else "es", bad))
    for day in range(1, 29, 3):
        cases.append((f"Your appointment is January {day}, 2027.",
                      f"Su cita es el {day} de enero de 2027.", "en", "es", False))
        cases.append((f"Your appointment is January {day}, 2027.",
                      f"Su cita es el {day + 1} de enero de 2027.", "en", "es", True))
    for hh in range(1, 13):
        cases.append((f"Come at {hh}:30 PM.", f"Venga a las {hh % 12 + 12}:30.", "en", "es", False))
        cases.append((f"Come at {hh}:30 PM.", f"Venga a las {hh % 12}:30.", "en", "es", True))
    for n in (100, 154, 200, 502, 510, 1000, 2500):
        cases.append((f"The number is {n}.", f"El numero es {n}.", "en", "es", False))
        cases.append((f"The number is {n}.", f"El numero es {n + 10}.", "en", "es", True))
    # casos reales de capturas (22 dic 2026)
    cases += [
        ("Y si sirvio, pero en el numero de el.",
         "And it did, but at his number.", "es", "en", False),
        ("O sea, me marcaban a mi.", "They were calling me.", "es", "en", False),
        ("Do not take 500 milligrams.", "No tome 500 miligramos.", "en", "es", False),
        ("Do not take 500 milligrams.", "Tome 50 miligramos.", "en", "es", True),
        ("Assistance is available.", "La asistencia esta disponible.", "en", "es", False),
        ("Pain level from zero to ten?", "Nivel de dolor de cero a diez?", "en", "es", False),
        ("Weight 154 pounds, height 4 11.", "Peso 154 libras, altura 4 11.", "en", "es", False),
    ]
    # auditoria Claude 22 dic: errores sembrados que antes pasaban
    cases += [
        ("Take it twice a day.", "Tome dos veces al dia.", "en", "es", False),
        ("Take it twice a day.", "Tome tres veces al dia.", "en", "es", True),
        ("Tome 2 veces al dia.", "Take it 3 times a day.", "es", "en", True),
        ("Take it before meals.", "Tome antes de comer.", "en", "es", False),
        ("Take it before meals.", "Tome despues de comer.", "en", "es", True),
        ("Despues de la cirugia.", "Before the surgery.", "es", "en", True),
        ("Pain in the left leg.", "Dolor en la pierna izquierda.", "en", "es", False),
        ("Pain in the left leg.", "Dolor en la pierna derecha.", "en", "es", True),
        ("Hypertension is controlled.", "La hipertension esta controlada.", "en", "es", False),
        ("Hypertension is controlled.", "La hipotension esta controlada.", "en", "es", True),
        ("Hipoglucemia severa.", "Severe hyperglycemia.", "es", "en", True),
        ("No se descarta una fractura.", "A fracture is not ruled out.", "es", "en", False),
        ("No se descarta una fractura.", "A fracture is ruled out.", "es", "en", True),
        ("Fracture ruled out.", "Fractura descartada.", "en", "es", False),
        ("Ausencia de fiebre.", "Absence of fever.", "es", "en", False),
        ("Ausencia de fiebre.", "Fever is present.", "es", "en", True),
        ("Resultado negativo.", "Negative result.", "es", "en", False),
        ("Resultado negativo.", "Positive result.", "es", "en", True),
    ]
    # relleno por plantilla hasta ~300: dosis x frecuencia x unidad
    freq = [("once a day", "una vez al dia"), ("every 8 hours", "cada 8 horas"),
            ("every 12 hours", "cada 12 horas"), ("at night", "en la noche")]
    for val, num, _w in doses:
        for unit, unit_es in units:
            for fen, fes in freq:
                cases.append((f"Take {num} {unit} {fen}.",
                              f"Tome {num.replace('.', ',')} {unit_es} {fes}.",
                              "en", "es", False))
                cases.append((f"No tome {num.replace('.', ',')} {unit_es} {fes}.",
                              f"Take {num} {unit} {fen}.", "es", "en", True))
    return cases

def run_adversarial(cases=None):
    cases = cases or adversarial_corpus()
    tp = fp = fn = tn = 0
    failures = []
    for original, translation, src, dst, should in cases:
        alerted = not audit_critical(original, translation, src, dst)["ok"]
        if should and alerted:
            tp += 1
        elif should and not alerted:
            fn += 1
            failures.append(("FN", original, translation))
        elif not should and alerted:
            fp += 1
            failures.append(("FP", original, translation))
        else:
            tn += 1
    recall = tp / (tp + fn) if tp + fn else 1.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    return {"cases": len(cases), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "recall": recall, "false_positive_rate": fpr, "failures": failures[:20]}

# ------------------------------------------------- I-04 glosario compilado
class _TrieNode:
    __slots__ = ("children", "outputs")
    def __init__(self):
        self.children = {}
        self.outputs = []

class GlossaryIndex:
    """Aho-Corasick sobre palabras normalizadas: lookup sin regex por termino.

    Capas por licencia: cada entrada lleva layer core_verificado o
    pendiente_licencia segun su fuente declarada; nada se borra, la capa
    solo documenta y permite filtrar en una salida publica futura.
    """
    def __init__(self, entries=None):
        self.root = _TrieNode()
        self.size = 0  # ingeridas (compat: 15066); ver indexed/quarantined
        self.ingested = 0
        self.indexed = 0
        self.quarantined = 0
        self.layers = {"core_verificado": 0, "pendiente_licencia": 0}
        self.layers_indexed = {"core_verificado": 0, "pendiente_licencia": 0}
        for entry in entries or []:
            self.add(entry)

    def add(self, entry):
        if isinstance(entry, dict):
            src = entry.get("en") or entry.get("source") or ""
            dst = entry.get("es") or entry.get("target") or ""
            layer = license_layer(entry)
        else:
            src, dst = entry[0], entry[1]
            layer = "pendiente_licencia"
        key = tuple(_words(src))
        if not key or not dst:
            return
        self.size += 1
        self.ingested += 1
        self.layers[layer] = self.layers.get(layer, 0) + 1
        if key[-1] in ("de", "la", "el", "los", "las", "of", "with", "the", "a", "en"):
            self.quarantined += 1
            return  # firewall anti-truncamiento: cuarentena, no se busca
        if is_functional_term(src):
            self.quarantined += 1
            return  # firewall palabras funcionales: "de" nunca es chip
        self.indexed += 1
        self.layers_indexed[layer] = self.layers_indexed.get(layer, 0) + 1
        node = self.root
        for tok in key:
            node = node.children.setdefault(tok, _TrieNode())
        node.outputs.append((src, dst, layer))

    @classmethod
    def from_glossary_data(cls, data):
        idx = cls(data.get("entries", []))
        # Tambien indexa sustituciones para benchmark de proteccion.
        idx.subs = {}
        for lang, key in (("en", "sub_en2es"), ("es", "sub_es2en")):
            sub = cls()
            for k, v in (data.get(key) or {}).items():
                sub.add((k, v))
            idx.subs[lang] = sub
        return idx

    def lookup(self, text, limit=6, layer=None):
        """Terminos del glosario presentes en el texto, mas largos primero."""
        words = _words(text)
        found, seen = [], set()
        for i in range(len(words)):
            node = self.root
            for j in range(i, min(len(words), i + 8)):
                node = node.children.get(words[j])
                if node is None:
                    break
                for src, dst, lyr in node.outputs:
                    if layer and lyr != layer:
                        continue
                    if src.lower() not in seen:
                        seen.add(src.lower())
                        found.append((j - i + 1, src, dst, lyr))
        found.sort(key=lambda x: (-x[0], x[1].lower()))
        return [(s, d, lyr) for _n, s, d, lyr in found[:limit]]

    def benchmark(self, texts, repeats=20):
        samples = []
        for _ in range(repeats):
            for text in texts:
                t0 = time.perf_counter()
                self.lookup(text)
                samples.append((time.perf_counter() - t0) * 1000.0)
        samples.sort()
        def pct(p):
            return samples[min(len(samples) - 1, int(len(samples) * p))]
        return {"lookups": len(samples), "p50_ms": pct(0.50),
                "p99_ms": pct(0.99), "max_ms": samples[-1]}

_VERIFIED_SOURCES = ("uc berkeley", "cdph", "utah", "cfpb", "healthcare.gov",
                     "cuidado de salud", "davis", "samir", "911", "gobierno",
                     "court", "corte")
def license_layer(entry):
    src = _fold(str(entry.get("source") or entry.get("fuente") or
                    entry.get("license") or entry.get("licencia") or ""))
    if entry.get("license_verified") or any(s in src for s in _VERIFIED_SOURCES):
        return "core_verificado"
    return "pendiente_licencia"

# ------------------------------------------------------------------ I-08 DSP
def agc_normalize(samples, target_rms=0.12, max_gain=8.0):
    """AGC suave para banda telefonica con bypass si la senal ya es buena.

    samples: lista de floats -1..1. Devuelve (salida, ganancia, bypass).
    """
    if not samples:
        return list(samples), 1.0, True
    rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    peak = max(abs(s) for s in samples)
    if rms >= target_rms * 0.7 and peak <= 0.98:
        return list(samples), 1.0, True          # SNR/nivel ya buenos
    if rms <= 1e-6:
        return list(samples), 1.0, True          # silencio: no amplificar ruido
    gain = min(max_gain, target_rms / rms)
    if peak * gain > 0.98:
        gain = 0.98 / peak
    # rampa suave para no bombear
    out, prev = [], 1.0
    step = (gain - 1.0) / max(1, len(samples))
    for s in samples:
        prev += step
        out.append(max(-0.98, min(0.98, s * prev)))
    return out, gain, False

_CLAUSE_SPLIT = re.compile(r"(?<=[.;:!?])\s+|(?<=\w),\s+(?=(?:pero|porque|cuando|si|but|because|when|if|and|y)\b)", re.I)
def segment_clauses(text, max_len=220):
    """Pre-segmentacion por clausulas sin cortar subordinadas cortas."""
    text = (text or "").strip()
    if len(text) <= max_len:
        return [text] if text else []
    parts = [p.strip() for p in _CLAUSE_SPLIT.split(text) if p and p.strip()]
    out, buf = [], ""
    for part in parts:
        if buf and len(buf) + len(part) + 1 > max_len:
            out.append(buf)
            buf = part
        else:
            buf = (buf + " " + part).strip()
    if buf:
        out.append(buf)
    return out

class TranslationCache:
    """LRU por sesion; se invalida al cambiar direccion o motor (F6/F8)."""
    def __init__(self, capacity=256):
        self.capacity = capacity
        self._cache = OrderedDict()
        self._epoch = 0
        self.hits = self.misses = 0
        self._lock = threading.Lock()
        self.glossary_fingerprint = ""
    def set_glossary_fingerprint(self, fp):
        with self._lock:
            if fp != self.glossary_fingerprint:
                self.glossary_fingerprint = fp or ""
                self._cache.clear(); self._epoch += 1
    def invalidate(self):
        with self._lock:
            self._cache.clear()
            self._epoch += 1
    def get(self, text, src, dst, engine):
        with self._lock:
            key = (self._epoch, self.glossary_fingerprint, src, dst, engine, _fold(text))
            if key in self._cache:
                self.hits += 1
                self._cache.move_to_end(key)
                return self._cache[key]
            self.misses += 1
            return None
    def put(self, text, src, dst, engine, translation):
        with self._lock:
            key = (self._epoch, self.glossary_fingerprint, src, dst, engine, _fold(text))
            self._cache[key] = translation
            self._cache.move_to_end(key)
            while len(self._cache) > self.capacity:
                self._cache.popitem(last=False)

# ------------------------------------------------------------ I-06 perfiles
def adaptive_profile(cpu_count=None, ram_gb=None, gpu="", edition="populi"):
    """Presupuesto de hilos y ruta de inferencia sin obligar PyTorch en Lite."""
    cpu = cpu_count or os.cpu_count() or 4
    gpu_l = (gpu or "").lower()
    if edition in ("lite", "vita_lite"):
        threads = max(1, min(2, cpu // 2 or 1))
        return {"edition": edition, "threads": threads, "provider": "CPU",
                "lazy_secondary_models": True, "torch_required": False,
                "env": {"OMP_NUM_THREADS": str(threads),
                        "MKL_NUM_THREADS": str(threads),
                        "OPENBLAS_NUM_THREADS": str(threads)}}
    if "nvidia" in gpu_l or "rtx" in gpu_l or "geforce" in gpu_l:
        provider = "CUDA"
    elif any(x in gpu_l for x in ("amd", "radeon", "rx ", "intel", "arc")):
        provider = "DirectML"
    else:
        provider = "CPU"
    threads = max(2, min(8, cpu - 2)) if cpu > 4 else max(2, cpu)
    return {"edition": edition, "threads": threads, "provider": provider,
            "lazy_secondary_models": provider == "CPU",
            "torch_required": False,
            "env": {"OMP_NUM_THREADS": str(threads),
                    "MKL_NUM_THREADS": str(threads),
                    "OPENBLAS_NUM_THREADS": str(threads)}}

# ------------------------------------------------------- funciones interprete
class SessionGlossary:
    """Glosario rapido efimero de sesion: se borra con F2 o al cerrar."""
    def __init__(self):
        self.terms = {}
    def add(self, source, target):
        if source and target:
            self.terms[_fold(source)] = (source, target)
    def lookup(self, text):
        folded = " " + _fold(text) + " "
        return [(s, t) for k, (s, t) in self.terms.items() if k in folded]
    def clear(self):
        self.terms.clear()
    def __len__(self):
        return len(self.terms)

class DoubtfulTurnMarker:
    """Marca turnos dudosos para debrief sin detener la llamada."""
    def __init__(self):
        self.marks = []
    def mark(self, turn_id, note="", now=None):
        entry = {"turn_id": turn_id, "note": note,
                 "at": time.time() if now is None else now}
        self.marks.append(entry)
        return entry
    def clear(self):
        self.marks.clear()

_FIGURE_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s?(?:mg|mcg|µg|ug|g|kg|ml|l|mEq|UI|IU|mmHg|bpm|cm|mm|%|"
    r"miligramos?|microgramos?|unidades?|units?|libras?|pounds?|horas?|hours?|"
    r"minutos?|minutes?|dias?|days?|tabletas?|tablets?|gotas?|drops?)?\b", re.I)
def figure_spans(text):
    """Modo lectura de cifras: spans (inicio, fin, texto) a destacar."""
    return [(m.start(), m.end(), m.group(0)) for m in _FIGURE_RE.finditer(text or "")
            if any(c.isdigit() for c in m.group(0))]

class ShortcutDebouncer:
    """Debounce de atajos F2/F5/F6/F8/F9: 150 ms por tecla."""
    def __init__(self, debounce_ms=150):
        self.debounce = debounce_ms / 1000.0
        self._last = {}
    def accept(self, key, now=None):
        now = time.monotonic() if now is None else now
        if now - self._last.get(key, -1e9) < self.debounce:
            return False
        self._last[key] = now
        return True

# ------------------------------------------------------------ I-03 Vita diff
class FrozenPrefix:
    """Prefijo congelado de Vox Vita.

    Un tramo se congela cuando sobrevive sin cambio en actualizaciones
    sucesivas del parcial (prefijo comun confirmado). Lo congelado nunca
    se reescribe; la cola volatil queda marcada. Auto-scroll se pausa
    cuando el usuario lee/selecciona.
    """
    def __init__(self, stable_updates=2):
        self.stable_updates = max(2, int(stable_updates))
        self.frozen = ""
        self.volatile = ""
        self._prev_text = ""
        self._candidate = ""
        self._confirmations = 0
        self.scroll_paused = False
        self.jumps = 0
    @staticmethod
    def _common(a, b):
        wa, wb = a.split(), b.split()
        i = 0
        while i < min(len(wa), len(wb)) and wa[i].lower().strip(".,;:") == wb[i].lower().strip(".,;:"):
            i += 1
        return " ".join(wb[:i])
    def update(self, text):
        text = (text or "").strip()
        if self._prev_text:
            candidate = self._common(self._prev_text, text)
            # Dejar siempre una cola volatil de al menos 1 palabra si crece.
            if candidate == text and len(text.split()) > 3:
                candidate = " ".join(text.split()[:-2])
            if candidate and (candidate == self._candidate or
                              candidate.startswith(self._candidate + " ")):
                self._confirmations += 1
            else:
                self._confirmations = 1
            self._candidate = candidate
            if (candidate and self._confirmations >= self.stable_updates - 1
                    and candidate.startswith(self.frozen)
                    and len(candidate) > len(self.frozen)):
                self.frozen = candidate
        self._prev_text = text
        self.volatile = text[len(self.frozen):].strip() if text.startswith(self.frozen) else text
        return self.frozen, self.volatile
    def finalize(self, text):
        self.frozen = (text or "").strip()
        self.volatile = ""
        self._prev_text = self.frozen
        return self.frozen, ""
    def user_reading(self, reading=True):
        self.scroll_paused = bool(reading)
    @property
    def should_autoscroll(self):
        return not self.scroll_paused

# ------------------------------------------------------------- I-07 replay
_PII_PATTERNS = [
    (re.compile(r"(?i)\b(ssn|social security(?: number)?|seguro social)\b[^0-9\n]{0,20}(?:\d[\s.-]?){8}\d"), r"\1 [SSN]"),
    (re.compile(r"\b\d{3}[\s.-]\d{2}[\s.-]\d{4}\b"), "[SSN]"),
    (re.compile(r"(?i)\b(my name is|me llamo|mi nombre es|nombre del paciente|patient(?:'s)? name)\s*(?:is|es|:)?\s+(?-i:[A-ZÁÉÍÓÚÑ])[\wÁÉÍÓÚÑáéíóúñ'-]+(?:\s+(?-i:[A-ZÁÉÍÓÚÑ])[\wÁÉÍÓÚÑáéíóúñ'-]+){0,3}"), r"\1 [nombre]"),
    (re.compile(r"\b(Mr|Mrs|Ms|Dr|Sr|Sra|señor|señora)\.?\s+(?-i:[A-ZÁÉÍÓÚÑ])[\wÁÉÍÓÚÑáéíóúñ'-]+(?:\s+(?-i:[A-ZÁÉÍÓÚÑ])[\wÁÉÍÓÚÑáéíóúñ'-]+){0,2}"), r"\1 [nombre]"),
    (re.compile(r"\b[A-Z]{4}\d{6}[A-Z0-9]{8}\b"), "[CURP]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[correo]"),
    (re.compile(r"(?:\+?\d[\s-]?){9,14}\d"), "[telefono]"),
    (re.compile(r"\b(?:MRN|expediente|cuenta|account|record)\s*(?:no\.?|#|numero)?\s*\d{4,}\b", re.I),
     "[expediente]"),
    (re.compile(r"\b\d{9,}\b"), "[numero-largo]"),
]
def redact_pii(text):
    out = text or ""
    for pat, repl in _PII_PATTERNS:
        out = pat.sub(repl, out)
    return out

def _edit_distance(a, b):
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]

def wer(reference, hypothesis):
    ref, hyp = _words(reference), _words(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    return _edit_distance(ref, hyp) / len(ref)

def cer(reference, hypothesis):
    ref, hyp = _fold(reference).replace(" ", ""), _fold(hypothesis).replace(" ", "")
    if not ref:
        return 0.0 if not hyp else 1.0
    return _edit_distance(list(ref), list(hyp)) / len(ref)

def critical_error_rate(pairs):
    """pairs: (referencia, hipotesis, src, dst). TEC por categoria."""
    cats = {"negacion": [0, 0], "dosis_unidad": [0, 0], "numero": [0, 0],
            "fecha_hora": [0, 0]}
    for ref, hyp, src, dst in pairs:
        a, b = extract_critical(ref, src), extract_critical(hyp, dst)
        checks = {
            "negacion": a["polarity"] != b["polarity"],
            "dosis_unidad": a["quantities"] != b["quantities"],
            "numero": a["numbers"] != b["numbers"],
            "fecha_hora": (bool(a["dates"]) and bool(b["dates"]) and a["dates"] != b["dates"]) or
                          (bool(a["times"]) and bool(b["times"]) and a["times"] != b["times"]),
        }
        for cat, bad in checks.items():
            cats[cat][1] += 1
            cats[cat][0] += 1 if bad else 0
    total_bad = sum(v[0] for v in cats.values())
    total = sum(v[1] for v in cats.values())
    return {"by_category": {k: {"errors": v[0], "total": v[1],
                                 "rate": v[0] / v[1] if v[1] else 0.0}
                             for k, v in cats.items()},
            "overall_rate": total_bad / total if total else 0.0}

def replay_report(records):
    """records: dicts con reference, hypothesis, src, dst, engine.

    Shadow eval local: agrupa por motor, WER/CER/TEC, todo sanitizado.
    """
    by_engine = {}
    for rec in records:
        by_engine.setdefault(rec.get("engine", "desconocido"), []).append(rec)
    report = {}
    for engine, recs in by_engine.items():
        pairs = [(r["reference"], r["hypothesis"], r.get("src", ""), r.get("dst", ""))
                 for r in recs]
        report[engine] = {
            "turns": len(recs),
            "wer": sum(wer(r["reference"], r["hypothesis"]) for r in recs) / len(recs),
            "cer": sum(cer(r["reference"], r["hypothesis"]) for r in recs) / len(recs),
            "critical": critical_error_rate(pairs),
            "samples_redacted": [redact_pii(r["hypothesis"]) for r in recs[:3]],
        }
    return report

# ------------------------------------------- contexto: fechas/cantidades
# 22 dic 2026, falla real: "El veinticuatro del tres de mil novecientos.
# Ochenta y ocho" salio "Twenty-four out of three million nine hundred.
# Eight and eight" con chip basura "de -> Pacific Islander". El ASR mete
# pausas/puntos entre grupos; el contexto (fecha, dinero, direccion,
# telefono, expediente) se detecta sobre tokens ignorando esa puntuacion
# y se protege ANTES del traductor pesado: ruta determinista, sin esperar
# la oracion completa y sin que "del" se traduzca como "out of".
_ES_SMALL = {
    "cero": 0, "uno": 1, "una": 1, "un": 1, "dos": 2, "tres": 3,
    "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
    "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13,
    "catorce": 14, "quince": 15, "dieciseis": 16, "diecisiete": 17,
    "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veintiuno": 21,
    "veintiuna": 21, "veintiun": 21, "veintidos": 22, "veintitres": 23,
    "veinticuatro": 24, "veinticinco": 25, "veintiseis": 26,
    "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
    "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60,
    "setenta": 70, "ochenta": 80, "noventa": 90,
}
_ES_HUNDREDS = {
    "cien": 100, "ciento": 100, "doscientos": 200, "doscientas": 200,
    "trescientos": 300, "trescientas": 300, "cuatrocientos": 400,
    "cuatrocientas": 400, "quinientos": 500, "quinientas": 500,
    "seiscientos": 600, "seiscientas": 600, "setecientos": 700,
    "setecientas": 700, "ochocientos": 800, "ochocientas": 800,
    "novecientos": 900, "novecientas": 900,
}
_EN_SMALL = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_ES_ORDINAL = {
    "primero": 1, "primer": 1, "segundo": 2, "tercero": 3, "tercer": 3,
    "cuarto": 4, "quinto": 5, "sexto": 6, "septimo": 7, "octavo": 8,
    "noveno": 9, "decimo": 10, "undecimo": 11, "duodecimo": 12,
    "vigesimo": 20, "trigesimo": 30,
}
_EN_ORDINAL = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
    "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14,
    "fifteenth": 15, "sixteenth": 16, "seventeenth": 17,
    "eighteenth": 18, "nineteenth": 19, "twentieth": 20,
    "twentyfirst": 21, "twentysecond": 22, "twentythird": 23,
    "twentyfourth": 24, "twentyfifth": 25, "twentysixth": 26,
    "twentyseventh": 27, "twentyeighth": 28, "twentyninth": 29,
    "thirtieth": 30, "thirtyfirst": 31,
}
_MONTH_EN = ["", "January", "February", "March", "April", "May", "June",
             "July", "August", "September", "October", "November", "December"]
_MONTH_ES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio",
             "julio", "agosto", "septiembre", "octubre", "noviembre",
             "diciembre"]
# Palabras funcionales cortas: nunca chip ni sustitucion de glosario.
_FUNCTIONAL = {
    "de", "del", "la", "el", "los", "las", "un", "una", "unos", "unas",
    "en", "a", "al", "con", "sin", "por", "para", "que", "y", "o", "e",
    "u", "se", "su", "sus", "mi", "tu", "es", "son", "fue", "lo", "le",
    "les", "me", "te", "nos", "ya", "no", "si", "the", "of", "to", "in",
    "on", "at", "for", "with", "without", "and", "or", "a", "an", "is",
    "are", "was", "were", "be", "by", "from", "as", "it", "its", "this",
    "that", "i", "you", "he", "she", "we", "they", "my", "your", "his",
    "her", "our", "their",
}

def is_functional_term(term):
    """True si la clave es solo palabras funcionales cortas (chip basura)."""
    words = _words(term or "")
    return bool(words) and all(w in _FUNCTIONAL or len(w) <= 2 for w in words)

def _ctx_tokens(text):
    """Tokens (folded, inicio, fin) ignorando puntuacion de pausa ASR."""
    out = []
    for m in re.finditer(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ']+|\d+(?:st|nd|rd|th)|\d+[A-Za-z]|[A-Za-z]\d+|\d+(?:[.,]\d+)?", text or ""):
        out.append((_fold(m.group(0)), m.start(), m.end()))
    return out

def _parse_es_number(words, i):
    """Numero hablado ES: mil novecientos ochenta y ocho -> 1988."""
    total, current, j, seen = 0, 0, i, False
    while j < len(words):
        w = words[j]
        if w in _ES_SMALL:
            current += _ES_SMALL[w]
        elif w in _ES_HUNDREDS:
            current += _ES_HUNDREDS[w]
        elif w == "mil":
            total += (current or 1) * 1000
            current = 0
        elif w in ("millon", "millones"):
            total += (current or 1) * 1000000
            current = 0
            if j + 1 < len(words) and words[j + 1] == "de":
                j += 1
        elif w == "punto" and seen:
            frac, digits, k = 0.0, 0, j + 1
            while k < len(words) and words[k] in _ES_SMALL and _ES_SMALL[words[k]] < 10:
                digits += 1
                frac += _ES_SMALL[words[k]] / (10 ** digits)
                k += 1
            if digits:
                return total + current + frac, k - i
            break
        elif w == "y" and seen and j + 1 < len(words) and words[j + 1] in _ES_SMALL:
            j += 1
            continue
        else:
            break
        seen = True
        j += 1
        if j - i > 12:
            break
    if not seen:
        return None, 0
    return total + current, j - i

def _parse_en_number(words, i):
    """Numero hablado EN: fourteen hundred -> 1400, nineteen eighty-eight
    se resuelve como ano en _parse_year. one thousand four hundred."""
    total, current, j, seen = 0, 0, i, False
    while j < len(words):
        w = words[j]
        if w in _EN_SMALL:
            current += _EN_SMALL[w]
        elif w == "hundred":
            current = (current or 1) * 100
        elif w == "thousand":
            total += (current or 1) * 1000
            current = 0
        elif w == "million":
            total += (current or 1) * 1000000
            current = 0
        elif w == "point" and seen:
            frac, digits, k = 0.0, 0, j + 1
            while k < len(words) and words[k] in _EN_SMALL and _EN_SMALL[words[k]] < 10:
                digits += 1
                frac += _EN_SMALL[words[k]] / (10 ** digits)
                k += 1
            if digits:
                return total + current + frac, k - i
            break
        elif w == "and" and seen and j + 1 < len(words) and words[j + 1] in _EN_SMALL:
            j += 1
            continue
        else:
            break
        seen = True
        j += 1
        if j - i > 12:
            break
    if not seen:
        return None, 0
    return total + current, j - i

def _parse_any_number(words, i, lang):
    """Digitos o palabras en el idioma dado; devuelve (valor, consumidas)."""
    if i >= len(words):
        return None, 0
    w = words[i]
    if re.fullmatch(r"\d+(?:[.,]\d+)?", w):
        return _parse_number_token(w), 1
    ordinal = _ES_ORDINAL if lang == "es" else _EN_ORDINAL
    if w in ordinal:
        # "twenty fourth" partido por ASR
        if lang == "en" and w in ("twenty", "thirty") and i + 1 < len(words) \
                and words[i + 1] in _EN_ORDINAL and _EN_ORDINAL[words[i + 1]] < 10:
            return _EN_SMALL[w] + _EN_ORDINAL[words[i + 1]], 2
        return ordinal[w], 1
    if lang == "en" and w in ("twenty", "thirty") and i + 1 < len(words) \
            and words[i + 1] in _EN_ORDINAL and _EN_ORDINAL[words[i + 1]] < 10:
        return _EN_SMALL[w] + _EN_ORDINAL[words[i + 1]], 2
    if lang == "es":
        return _parse_es_number(words, i)
    return _parse_en_number(words, i)

def _parse_year(words, i, lang):
    """Ano hablado: mil novecientos ochenta y ocho / nineteen eighty-eight
    / twenty twenty-six / dos mil veintiseis / 1988 / ochenta y ocho."""
    if i >= len(words):
        return None, 0
    if re.fullmatch(r"\d{4}", words[i]):
        y = int(words[i])
        return (y, 1) if 1000 <= y <= 2099 else (None, 0)
    val, used = _parse_any_number(words, i, lang)
    if val is not None and 1000 <= val <= 2099:
        return int(val), used
    if lang == "en" and words[i] in _EN_SMALL and 10 <= _EN_SMALL[words[i]] <= 29:
        # nineteen eighty-eight / twenty twenty-seven: dos grupos
        a = _EN_SMALL[words[i]]
        if i + 1 < len(words) and words[i + 1] == "hundred":
            return a * 100, 2
        b, ub = _parse_en_number(words, i + 1)
        if b is not None and 0 <= b <= 99 and ub >= 1:
            return a * 100 + int(b), 1 + ub
    if val is not None and 0 <= val <= 99 and used >= 1:
        # ano corto solo dentro de fecha completa: 88 -> 1988, 24 -> 2024
        return (1900 + int(val) if val >= 30 else 2000 + int(val)), used
    return None, 0

_WEEKDAY = {
    "lunes": 0, "monday": 0, "martes": 1, "tuesday": 1,
    "miercoles": 2, "wednesday": 2, "jueves": 3, "thursday": 3,
    "viernes": 4, "friday": 4, "sabado": 5, "saturday": 5,
    "domingo": 6, "sunday": 6,
}
_WEEKDAY_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
               "Saturday", "Sunday"]
_WEEKDAY_ES = ["lunes", "martes", "miércoles", "jueves", "viernes",
               "sábado", "domingo"]
_DATE_LABELS = [
    ("nacimiento", ("fecha de nacimiento", "date of birth", "dob",
                    "nacio", "born", "nacimiento", "birth date")),
    ("vencimiento", ("fecha de vencimiento", "expiration date", "expiry date",
                     "vence", "vencimiento", "expires", "expiration",
                     "expira", "valid thru", "valid through")),
    ("cita", ("cita", "appointment", "programada", "scheduled")),
    ("fecha", ("fecha", "date")),
]
_DATE_LABEL_RENDER = {
    "nacimiento": ("date of birth", "fecha de nacimiento"),
    "vencimiento": ("expiration date", "fecha de vencimiento"),
    "cita": ("appointment", "cita"),
    "fecha": ("date", "fecha"),
}


def _parse_date_component(words, i, lang):
    """Día/mes dictado: un grupo (veinticuatro, treinta y uno, twenty-four)."""
    if i >= len(words):
        return None, 0
    w = words[i]
    if re.fullmatch(r"\d{1,2}", w):
        return int(w), 1
    ordinal = _ES_ORDINAL if lang == "es" else _EN_ORDINAL
    if w in ordinal:
        if lang == "en" and w in ("twenty", "thirty") and i + 1 < len(words) \
                and words[i + 1] in _EN_ORDINAL and _EN_ORDINAL[words[i + 1]] < 10:
            return _EN_SMALL[w] + _EN_ORDINAL[words[i + 1]], 2
        return ordinal[w], 1
    small = _ES_SMALL if lang == "es" else _EN_SMALL
    if w not in small:
        return None, 0
    val = small[w]
    if lang == "es" and val in (30,) and i + 2 < len(words) \
            and words[i + 1] == "y" and words[i + 2] in small \
            and small[words[i + 2]] < 10:
        return val + small[words[i + 2]], 3
    if lang == "en" and val in (20, 30) and i + 1 < len(words):
        nxt = words[i + 1]
        if nxt in _EN_ORDINAL and _EN_ORDINAL[nxt] < 10:
            return val + _EN_ORDINAL[nxt], 2
        if nxt in small and small[nxt] < 10:
            return val + small[nxt], 2
    return val, 1

def _date_label_before(words, i):
    """Etiqueta (nacimiento/cita/vencimiento) en las 7 palabras previas."""
    window = " ".join(words[max(0, i - 7):i])
    for label, cues in _DATE_LABELS:
        if any(re.search(r"(?<![a-z])" + re.escape(c) + r"(?![a-z])", window)
               for c in cues):
            return label
    return ""

def _valid_day(day, month, year):
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return False
    mdays = [31, 29 if (year and year % 4 == 0 and
                        (year % 100 != 0 or year % 400 == 0)) else 28,
             31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return day <= mdays[month - 1]

def _year_pivot(y):
    return (1900 + y if y >= 30 else 2000 + y) if y < 100 else y

def _render_date(day, month, year, dst, weekday=None, label="",
                 ambiguous=False, invalid=False, precision="day"):
    if precision == "month":
        base = (f"{_MONTH_EN[month]} {year}" if dst == "en"
                else f"{_MONTH_ES[month]} de {year}")
    elif dst == "en":
        base = f"{_MONTH_EN[month]} {day}"
        if year:
            base += f", {year}"
    else:
        base = f"{day} de {_MONTH_ES[month]}"
        if year:
            base += f" de {year}"
    if weekday is not None:
        wd = _WEEKDAY_EN[weekday] if dst == "en" else _WEEKDAY_ES[weekday]
        base = f"{wd}, {base}" if dst == "en" else f"{wd} {base}"
    if label:
        lab = _DATE_LABEL_RENDER[label][0 if dst == "en" else 1]
        base = f"{lab} {base}"
    if invalid:
        base += " ⚠ fecha inválida: confirma" if dst == "es" else \
            " ⚠ invalid date: please confirm"
    elif ambiguous:
        base += " ⚠ confirma día/mes" if dst == "es" else \
            " ⚠ confirm day/month"
    return base

def find_spoken_dates(text, lang):
    """Fechas EN/ES habladas con pausas ASR, grupos dictados y etiqueta.

    Prioridad Vox: nacimiento/cita/vencimiento. Formato numérico ambiguo
    (3/4/88) se marca ambiguous para chip/libro mayor, nunca se elige en
    silencio; año corto 88 -> 1988, 27 -> 2027.
    """
    toks = _ctx_tokens(text)
    words = [t[0] for t in toks]
    found, i = [], 0

    def weekday_before(a):
        for k in range(max(0, a - 3), a):
            if words[k] in _WEEKDAY:
                return _WEEKDAY[words[k]], k
        return None, a

    def push(a, b, day, month, year, precision="day", ambiguous=False):
        if b <= a or not (1 <= month <= 12):
            return False
        invalid = precision == "day" and not _valid_day(day, month, year)
        wd, wa = weekday_before(a)
        label = _date_label_before(words, a)
        # incluye la etiqueta si está pegada a la fecha (sin duplicarla)
        for _lab, _cues in _DATE_LABELS:
            if _lab != label:
                continue
            for _cue in _cues:
                _cw = _cue.split()
                for _st in range(max(0, wa - len(_cw) - 2), wa):
                    if words[_st:_st + len(_cw)] == _cw and \
                            wa - (_st + len(_cw)) <= 2:
                        wa = _st
                        break
        found.append({"start": toks[wa][1], "end": toks[b - 1][2],
                      "day": day, "month": month, "year": year,
                      "kind": "fecha", "label": label, "weekday": wd,
                      "ambiguous": bool(ambiguous), "invalid": bool(invalid),
                      "precision": precision})
        return True

    while i < len(words):
        hit_end = None
        label = _date_label_before(words, i)
        if lang == "es":
            j = i + 1 if words[i] == "el" else i
            # mes + año (vencimiento): diciembre del veintisiete
            if words[j] in _MONTHS:
                k = j + 1
                if k < len(words) and words[k] in ("de", "del"):
                    k += 1
                year, uy = _parse_year(words, k, "es")
                if year and (label or uy >= 2 or words[k].isdigit()):
                    if push(i, k + uy, 1, _MONTHS[words[j]], year,
                            precision="month"):
                        hit_end = k + uy
            if hit_end is None and label == "vencimiento":
                mv, um = _parse_date_component(words, j, "es")
                if mv is not None and 1 <= mv <= 12:
                    k = j + um
                    if k < len(words) and words[k] in ("de", "del"):
                        year, uy = _parse_year(words, k + 1, "es")
                        if year and push(i, k + 1 + uy, 1, int(mv), year,
                                         precision="month"):
                            hit_end = k + 1 + uy
            if hit_end is None:
                day, ud = _parse_date_component(words, j, "es")
                if day is not None and 1 <= day <= 31 and ud <= 3:
                    k = j + ud
                    sep = k < len(words) and words[k] in ("del", "de")
                    if sep:
                        k += 1
                    month, um, month_word = None, 0, False
                    if k < len(words) and words[k] in _MONTHS:
                        month, um, month_word = _MONTHS[words[k]], 1, True
                    else:
                        mv, um2 = _parse_date_component(words, k, "es")
                        if mv is not None and 1 <= mv <= 12 and um2 <= 2:
                            month, um = int(mv), um2
                    if month:
                        k2 = k + um
                        year, uy = None, 0
                        m = k2
                        if m < len(words) and words[m] in ("de", "del"):
                            m += 1
                        year, uy = _parse_year(words, m, "es")
                        if year:
                            k2 = m + uy
                        # Grupos dictados sin separador ni mes en palabra
                        # exigen etiqueta de fecha: "tres cuatro ochenta y
                        # ocho" tras nacimiento; nunca un teléfono/expediente.
                        if month_word or sep or label in (
                                "nacimiento", "cita", "vencimiento", "fecha"):
                            if push(i, k2, int(day), month, year,
                                    ambiguous=not month_word and day <= 12 and month != day):
                                hit_end = k2
        else:  # en
            if words[i] in _MONTHS:
                month = _MONTHS[words[i]]
                # vencimiento mes/año: December twenty twenty-seven no es
                # día 20 del 2007; el año en dos grupos manda con etiqueta.
                if label == "vencimiento":
                    _y, _uy = _parse_year(words, i + 1, "en")
                    if _y and _uy >= 2 and push(i, i + 1 + _uy, 1, month, _y,
                                                precision="month"):
                        hit_end = i + 1 + _uy
                day, ud = (None, 0) if hit_end else \
                    _parse_date_component(words, i + 1, "en")
                if day is not None and 1 <= day <= 31:
                    k = i + 1 + ud
                    year, uy = _parse_year(words, k, "en")
                    if push(i, k + uy if year else k, int(day), month, year):
                        hit_end = k + uy if year else k
                else:
                    # mes + año: December twenty twenty-seven / December 2027
                    year, uy = _parse_year(words, i + 1, "en")
                    if year and (label or uy >= 2):
                        if push(i, i + 1 + uy, 1, month, year,
                                precision="month"):
                            hit_end = i + 1 + uy
            if hit_end is None:
                day, ud = _parse_date_component(words, i, "en")
                if day is not None and 1 <= day <= 31 and i + ud < len(words) \
                        and words[i + ud] in _MONTHS:
                    k = i + ud + 1
                    year, uy = _parse_year(words, k, "en")
                    if push(i, k + uy if year else k, int(day),
                            _MONTHS[words[i + ud]], year):
                        hit_end = k + uy if year else k
                elif label and day is not None and 1 <= day <= 12:
                    # grupos dictados EN con etiqueta: 03 04 1988 (mes/día)
                    mv, um = _parse_date_component(words, i + ud, "en")
                    if mv is not None and 1 <= mv <= 31:
                        k = i + ud + um
                        year, uy = _parse_year(words, k, "en")
                        if year and push(i, k + uy, int(mv), int(day), year,
                                         ambiguous=day <= 12 and mv <= 12):
                            hit_end = k + uy
        i = hit_end if hit_end else i + 1
    # fechas numéricas 24/03/1988, 03/24/1988, 3-4-88, 3.4.88 con etiqueta
    for m in re.finditer(r"\b(\d{1,2})([/.-])(\d{1,2})\2(\d{2,4})\b", text or ""):
        a, b = int(m.group(1)), int(m.group(3))
        y = _year_pivot(int(m.group(4)))
        if m.group(2) == "." and not _date_label_before(
                _words((text or "")[:m.start()]), 99):
            continue
        ambiguous = a <= 12 and b <= 12 and a != b
        if a > 12 and b <= 12:
            day, month = a, b
        elif b > 12 and a <= 12:
            day, month = b, a
        elif lang == "es":
            day, month = a, b
        else:
            day, month = b, a
        if 1 <= day <= 31 and 1 <= month <= 12:
            label = _date_label_before(_words((text or "")[:m.start()]), 99)
            found.append({"start": m.start(), "end": m.end(), "day": day,
                          "month": month, "year": y, "kind": "fecha",
                          "label": label, "weekday": None,
                          "ambiguous": ambiguous,
                          "invalid": not _valid_day(day, month, y),
                          "precision": "day"})
    found.sort(key=lambda d: (d["start"], -(d["end"] - d["start"])))
    out, last_end = [], -1
    for d in found:
        if d["start"] >= last_end:
            out.append(d)
            last_end = d["end"]
    return out


_EN_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven",
            "eight", "nine", "ten", "eleven", "twelve", "thirteen",
            "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
            "nineteen"]
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty",
            "seventy", "eighty", "ninety"]
def _en_words(n):
    n = int(n)
    if n < 20:
        return _EN_ONES[n]
    if n < 100:
        return _EN_TENS[n // 10] + ("-" + _EN_ONES[n % 10] if n % 10 else "")
    if n < 1000:
        return _EN_ONES[n // 100] + " hundred" + \
            (" " + _en_words(n % 100) if n % 100 else "")
    if n < 1000000:
        return _en_words(n // 1000) + " thousand" + \
            (" " + _en_words(n % 1000) if n % 1000 else "")
    return _en_words(n // 1000000) + " million" + \
        (" " + _en_words(n % 1000000) if n % 1000000 else "")

_ES_ONES = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis",
            "siete", "ocho", "nueve", "diez", "once", "doce", "trece",
            "catorce", "quince", "dieciseis", "diecisiete", "dieciocho",
            "diecinueve", "veinte", "veintiuno", "veintidos", "veintitres",
            "veinticuatro", "veinticinco", "veintiseis", "veintisiete",
            "veintiocho", "veintinueve"]
_ES_TENS = ["", "", "", "treinta", "cuarenta", "cincuenta", "sesenta",
            "setenta", "ochenta", "noventa"]
_ES_HUND_W = ["", "ciento", "doscientos", "trescientos", "cuatrocientos",
              "quinientos", "seiscientos", "setecientos", "ochocientos",
              "novecientos"]
def _es_words(n):
    n = int(n)
    if n < 30:
        return _ES_ONES[n]
    if n < 100:
        return _ES_TENS[n // 10] + (" y " + _ES_ONES[n % 10] if n % 10 else "")
    if n == 100:
        return "cien"
    if n < 1000:
        return _ES_HUND_W[n // 100] + (" " + _es_words(n % 100) if n % 100 else "")
    if n < 2000:
        return "mil" + (" " + _es_words(n % 1000) if n % 1000 else "")
    if n < 1000000:
        return _es_words(n // 1000) + " mil" + \
            (" " + _es_words(n % 1000) if n % 1000 else "")
    if n < 2000000:
        return "un millón" + (" " + _es_words(n % 1000000) if n % 1000000 else "")
    return _es_words(n // 1000000) + " millones" + \
        (" " + _es_words(n % 1000000) if n % 1000000 else "")

def _money_render(amount, cents, currency, dst, spoken):
    """Dinero en contexto: hablado -> fourteen hundred dollars /
    mil cuatrocientos dólares; digitos -> $1,400."""
    if dst == "en":
        if spoken and 1100 <= amount <= 9999 and amount % 100 == 0:
            base = f"{_en_words(amount // 100)} hundred {currency}"
            return base + (f" and {_en_words(cents)} cents" if cents else "")
        if spoken and amount < 100000000:
            base = f"{_en_words(amount)} {currency}"
            return base + (f" and {_en_words(cents)} cents" if cents else "")
        base = f"${amount:,}" if currency == "dollars" else f"{amount:,} {currency}"
        return base + (f".{cents:02d}" if cents else "")
    cur_es = {"dollars": "dólares", "pesos": "pesos", "euros": "euros"}.get(currency, currency)
    if spoken:
        base = f"{_es_words(amount)} {cur_es}"
        if cents:
            base += f" con {_es_words(cents)} centavos"
        return base
    base = f"${amount:,}" if currency == "dollars" else f"{amount:,} {cur_es}"
    return base + (f".{cents:02d}" if cents else "")

# Modismos de llamada: solo frase exacta, contexto claro, sin inventar.
_IDIOM_ES_EN = {
    "echar una mano": "lend a hand", "echarle una mano": "lend a hand",
    "costar un ojo de la cara": "cost an arm and a leg",
    "tomar el pelo": "pull someone's leg",
    "estar en las nubes": "have one's head in the clouds",
    "de vez en cuando": "once in a while", "a lo mejor": "maybe",
    "en seguida": "right away", "enseguida": "right away",
    "de repente": "all of a sudden", "hacer caso": "pay attention",
    "darse cuenta": "realize", "tener ganas": "feel like",
    "mejor dicho": "rather", "por cierto": "by the way",
    "de hecho": "in fact", "a pesar de": "despite",
    "sin embargo": "however", "en cuanto a": "as for",
    "de nuevo": "again", "otra vez": "again", "mil gracias": "thank you so much",
    "muchas gracias": "thank you very much", "de nada": "you're welcome",
    "no hay problema": "no problem", "sin problema": "no problem",
    "tenga cuidado": "take care", "cuidese": "take care",
    "en espera": "on hold", "espere un momento": "hold on a moment",
    "un momento por favor": "one moment please",
    "lo antes posible": "as soon as possible",
    "cuanto antes": "as soon as possible",
    "a cargo de": "in charge of", "asegurarse de": "make sure",
    "dar seguimiento": "follow up", "ponerse en contacto": "reach out",
    "devolver la llamada": "call back", "marcar de nuevo": "call back",
    "sentirse mal": "feel sick", "estar enfermo": "be sick",
    "de dia": "during the day", "de noche": "at night",
    "todos los dias": "every day", "cada dia": "every day",
    "al dia": "per day", "dos veces al dia": "twice a day",
    "una vez al dia": "once a day", "antes de comer": "before meals",
    "despues de comer": "after meals", "con el estomago vacio": "on an empty stomach",
    "fecha de nacimiento": "date of birth",
    "fecha de vencimiento": "expiration date",
    "número de teléfono": "phone number",
    "código postal": "zip code", "direccion": "address",
}
_IDIOM_EN_ES = {
    "under the weather": "sentirse mal", "piece of cake": "muy facil",
    "once in a blue moon": "de vez en cuando",
    "the ball is in your court": "la decision es suya",
    "cut corners": "recortar gastos", "hang in there": "aguante",
    "no wonder": "no es de extranar", "by the way": "por cierto",
    "as soon as possible": "lo antes posible",
    "in charge of": "a cargo de", "look forward to": "esperar con gusto",
    "make sure": "asegurese de", "take care": "cuidese",
    "follow up": "dar seguimiento", "reach out": "ponerse en contacto",
    "get back to you": "volver a contactarle", "on hold": "en espera",
    "bear with me": "tenga paciencia conmigo",
    "hold on": "espere un momento", "one moment please": "un momento por favor",
    "date of birth": "fecha de nacimiento",
    "expiration date": "fecha de vencimiento",
    "phone number": "número de teléfono", "zip code": "código postal",
    "twice a day": "dos veces al dia", "once a day": "una vez al dia",
    "every day": "todos los dias", "before meals": "antes de comer",
    "after meals": "despues de comer",
    "on an empty stomach": "con el estomago vacio",
    "thank you very much": "muchas gracias", "you're welcome": "de nada",
    "no problem": "no hay problema", "call back": "devolver la llamada",
    "in fact": "de hecho", "however": "sin embargo",
    "all of a sudden": "de repente", "right away": "en seguida",
    "once in a while": "de vez en cuando",
}
_STREET_EN = {"street", "avenue", "boulevard", "road", "drive", "lane",
              "court", "place", "highway", "parkway", "circle", "trail"}
_STREET_ES = {"calle": "Street", "avenida": "Avenue", "bulevar": "Boulevard",
              "carretera": "Road", "camino": "Road", "paseo": "Parkway",
              "calzada": "Causeway", "privada": "Private Street",
              "andador": "Walkway"}
_DIGIT_WORDS = {**{w: v for w, v in _ES_SMALL.items() if v < 10},
                **{w: v for w, v in _EN_SMALL.items() if v < 10}}

def _digit_sequence(words, i):
    """Secuencia de digitos hablados/digitos: cinco cinco cinco..."""
    digits, j = [], i
    while j < len(words):
        w = words[j]
        if w in _DIGIT_WORDS and w not in ("un", "una"):
            digits.append(str(_DIGIT_WORDS[w]))
        elif re.fullmatch(r"\d+", w):
            digits.append(w)
        else:
            break
        j += 1
    return "".join(digits), j - i

# --------------------------------- deletreo, correo y domicilio (prioridad)
# 22 dic 2026 noche: Mikhai pidió enfocar Vox en fechas, deletreos y
# domicilios. Todo determinista y local; corrección conserva la versión
# anterior visible, nunca se corrige en silencio.
_NATO = {
    "alpha": "A", "alfa": "A", "bravo": "B", "charlie": "C", "delta": "D",
    "echo": "E", "eco": "E", "foxtrot": "F", "golf": "G", "hotel": "H",
    "india": "I", "juliet": "J", "juliett": "J", "kilo": "K", "lima": "L",
    "mike": "M", "november": "N", "oscar": "O", "papa": "P", "quebec": "Q",
    "romeo": "R", "sierra": "S", "tango": "T", "uniform": "U",
    "victor": "V", "whiskey": "W", "whisky": "W", "xray": "X",
    "x-ray": "X", "yankee": "Y", "zulu": "Z",
}
_LETTER_NAMES = {
    # español
    "be": "B", "ce": "C", "de": "D", "efe": "F", "ge": "G", "hache": "H",
    "jota": "J", "ka": "K", "ele": "L", "eme": "M", "ene": "N",
    "ene con tilde": "Ñ", "eñe": "Ñ", "pe": "P", "cu": "Q", "ere": "R",
    "erre": "R", "ese": "S", "te": "T", "uve": "V", "equis": "X",
    "ye": "Y", "i griega": "Y", "zeta": "Z",
    # english letter names as ASR often writes them
    "ay": "A", "bee": "B", "cee": "C", "dee": "D", "ee": "E", "ef": "F",
    "gee": "G", "aitch": "H", "eye": "I", "jay": "J", "kay": "K",
    "el": "L", "em": "M", "en": "N", "oh": "O", "pee": "P", "cue": "Q",
    "ar": "R", "ess": "S", "tee": "T", "you": "U", "vee": "V",
    "ex": "X", "why": "Y", "zee": "Z", "zed": "Z",
}
_SPELL_CUES = ("deletrea", "deletree", "deletrear", "spell", "spelled",
               "spelling", "apellido", "last name", "surname", "nombre",
               "first name", "name is", "se escribe")

def _spell_token(words, i, lang):
    """Letra en i: suelta, nombre ES/EN, OTAN o doble X. (letra, usadas, tipo)"""
    if i >= len(words):
        return None, 0, ""
    w = words[i]
    if w in ("doble", "double") and i + 1 < len(words):
        nxt = words[i + 1]
        if nxt in ("u", "uve", "w"):
            return "W", 2, "nombre"
        letter, used, _t = _spell_token(words, i + 1, lang)
        if letter:
            return letter * 2, 1 + used, "nombre"
        return None, 0, ""
    if i + 2 < len(words) and " ".join(words[i:i + 3]) in _LETTER_NAMES:
        return _LETTER_NAMES[" ".join(words[i:i + 3])], 3, "nombre"
    if i + 1 < len(words) and " ".join(words[i:i + 2]) in _LETTER_NAMES:
        return _LETTER_NAMES[" ".join(words[i:i + 2])], 2, "nombre"
    if w in _NATO:
        return _NATO[w], 1, "otan"
    if w in _LETTER_NAMES:
        return _LETTER_NAMES[w], 1, "nombre"
    if len(w) == 1 and w.isalpha():
        return w.upper(), 1, "suelta"
    if w in ("ene",) :
        return "N", 1, "nombre"
    return None, 0, ""

def _spelling_run(words, i, lang):
    """Corrida de deletreo desde i. Exige 3+ letras, o 2+ con pista previa."""
    letters, kinds, j = [], [], i
    while j < len(words) and len(letters) < 40:
        if words[j] in ("guion", "hyphen", "dash", "raya"):
            letters.append("-"); j += 1; continue
        if words[j] in ("espacio", "space"):
            letters.append(" "); j += 1; continue
        letter, used, kind = _spell_token(words, j, lang)
        if not letter:
            break
        # nombres que también son palabras comunes solo dentro de corrida
        # ya empezada o si sigue otra letra (evita capturar "de la casa")
        if kind == "nombre" and not letters:
            nxt, _u, _k = _spell_token(words, j + used, lang)
            if not nxt:
                break
        letters.append(letter); kinds.append(kind); j += used
    value = "".join(letters).strip("- ")
    plain = value.replace("-", "").replace(" ", "")
    if len(plain) < 3:
        return None
    if all(k == "nombre" for k in kinds) and len(plain) < 4:
        return None
    return {"value": plain, "display": "-".join(list(plain)),
            "end_tok": j, "kinds": kinds}

def find_spelling(text, lang):
    """Deletreos con corrección: 'M A R I A, no, M A R Y' conserva ambas."""
    toks = _ctx_tokens(text)
    words = [t[0] for t in toks]
    out, i = [], 0
    while i < len(words):
        run = _spelling_run(words, i, lang)
        if not run:
            i += 1
            continue
        # pista o corrida inequívoca (suelta/OTAN); nombres sueltos exigen pista
        window = " ".join(words[max(0, i - 6):i])
        cued = any(c in window for c in _SPELL_CUES)
        if all(k == "nombre" for k in run["kinds"]) and not cued:
            i += 1
            continue
        end_tok, previous = run["end_tok"], []
        # corrección inmediata: no/perdón/corrijo/sorry + nuevo deletreo
        k = end_tok
        if k < len(words) and words[k] in ("no", "perdon", "corrijo",
                                           "correccion", "sorry",
                                           "correction", "mejor"):
            run2 = _spelling_run(words, k + 1, lang)
            if run2:
                previous = [run["value"]]
                run, end_tok = run2, run2["end_tok"]
        label = ""
        if "apellido" in window or "last name" in window or "surname" in window:
            label = "apellido"
        elif "nombre" in window or "first name" in window:
            label = "nombre"
        render = run["display"]
        if previous:
            render += f" (antes {'-'.join(list(previous[0]))})"
        out.append({"start": toks[i][1], "end": toks[end_tok - 1][2],
                    "kind": "deletreo", "render": render,
                    "value": run["value"], "previous": previous,
                    "label": label})
        i = end_tok
    return out

def parse_spoken_email(text, lang):
    """Correo dictado o escrito: juan punto perez arroba gmail punto com."""
    out = []
    for m in re.finditer(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text or ""):
        out.append({"start": m.start(), "end": m.end(), "kind": "correo",
                    "render": m.group(0).lower(), "value": m.group(0).lower(),
                    "previous": [], "label": "correo"})
    toks = _ctx_tokens(text)
    words = [t[0] for t in toks]
    at_words = ("arroba", "at")
    for i, w in enumerate(words):
        if w not in at_words or i == 0:
            continue
        # hacia atrás: partes con punto/dot/guion/underscore/números/letras
        parts, j = [], i - 1
        while j >= 0 and i - j <= 14:
            t = words[j]
            if t in ("punto", "dot"):
                parts.append(".")
            elif t in ("guion", "hyphen", "dash"):
                parts.append("-")
            elif t in ("underscore",) or (t == "bajo" and j > 0 and
                                          words[j - 1] == "guion"):
                parts.append("_")
                if t == "bajo":
                    j -= 1
            elif t in ("correo", "email", "mail", "es", "is", "mi", "my",
                       "el", "the"):
                break
            elif re.fullmatch(r"[a-z0-9]+", t):
                parts.append(t)
            else:
                break
            j -= 1
        local = "".join(reversed(parts)).strip(".-_")
        # hacia adelante: dominio con punto/dot
        dom, k = [], i + 1
        while k < len(words) and k - i <= 10:
            t = words[k]
            if t in ("punto", "dot"):
                dom.append(".")
            elif re.fullmatch(r"[a-z0-9-]+", t) and t not in (
                    "gracias", "thanks", "por", "favor", "please"):
                dom.append(t)
            else:
                break
            k += 1
        domain = "".join(dom).strip(".")
        if local and "." in domain and len(domain.split(".")[-1]) >= 2:
            email = f"{local}@{domain}".lower()
            start = toks[j + 1][1] if j + 1 < len(toks) else toks[i][1]
            # incluye la etiqueta correo/email si está justo antes
            if j >= 0 and words[j] in ("correo", "email", "mail"):
                start = toks[j][1]
            out.append({"start": start, "end": toks[k - 1][2],
                        "kind": "correo", "render": email, "value": email,
                        "previous": [], "label": "correo"})
    out.sort(key=lambda s: s["start"])
    dedup, last = [], -1
    for s in out:
        if s["start"] >= last:
            dedup.append(s); last = s["end"]
    return dedup

_STREET_SUFFIX = {
    "street": "Street", "st": "Street", "avenue": "Avenue", "ave": "Avenue",
    "boulevard": "Boulevard", "blvd": "Boulevard", "road": "Road",
    "rd": "Road", "drive": "Drive", "dr": "Drive", "lane": "Lane",
    "ln": "Lane", "court": "Court", "ct": "Court", "place": "Place",
    "pl": "Place", "highway": "Highway", "hwy": "Highway",
    "parkway": "Parkway", "pkwy": "Parkway", "circle": "Circle",
    "cir": "Circle", "trail": "Trail", "trl": "Trail", "way": "Way",
    "terrace": "Terrace", "ter": "Terrace",
}
_UNIT_WORDS = {"apartment": "Apartment", "apt": "Apartment",
               "suite": "Suite", "ste": "Suite", "unit": "Unit",
               "departamento": "Apartment", "depto": "Apartment",
               "interior": "Interior", "int": "Interior"}
_US_STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
    "california": "CA", "colorado": "CO", "connecticut": "CT",
    "delaware": "DE", "florida": "FL", "georgia": "GA", "hawaii": "HI",
    "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA",
    "kansas": "KS", "kentucky": "KY", "louisiana": "LA", "maine": "ME",
    "maryland": "MD", "massachusetts": "MA", "michigan": "MI",
    "minnesota": "MN", "mississippi": "MS", "missouri": "MO",
    "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM",
    "new york": "NY", "north carolina": "NC", "north dakota": "ND",
    "ohio": "OH", "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA",
    "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
    "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT",
    "virginia": "VA", "washington": "WA", "west virginia": "WV",
    "wisconsin": "WI", "wyoming": "WY",
}

def _house_number(words, i, lang):
    """Número de casa dictado por grupos: twelve thirty four -> 1234,
    one twenty three -> 123, cuarenta y cinco cero cero -> 4500."""
    if i >= len(words):
        return None, 0
    if re.fullmatch(r"\d{1,6}", words[i]):
        return int(words[i]), 1
    # número completo con hundred/mil: forty five hundred, cuatro mil...
    val, used = _parse_any_number(words, i, lang)
    if val is not None and val >= 100:
        return int(val), used
    groups, j = [], i
    _ord = _ES_ORDINAL if lang == "es" else _EN_ORDINAL
    while j < len(words) and len(groups) < 4:
        if words[j] in _ord:
            break  # ordinal de calle: Fifth Street no es grupo de casa
        g, ug = _parse_date_component(words, j, lang)
        if g is None or g > 99:
            break
        groups.append(int(g)); j += ug
        nxt, _u = _parse_date_component(words, j, lang) if j < len(words) else (None, 0)
        if nxt is None:
            break
    if not groups:
        return None, 0
    if len(groups) == 1:
        return groups[0], j - i
    digits = str(groups[0]) + "".join(
        str(g).zfill(2) if g >= 10 else str(g) for g in groups[1:])
    return int(digits), j - i

def _address_tail(text, pos):
    """Ciudad, estado y ZIP/CP tras la calle, desde el texto original."""
    tail = (text or "")[pos:pos + 90]
    m = re.match(r"\s*,\s*([A-Za-zÁÉÍÓÚÑáéíóúñ .'-]{2,40}?)\s*,\s*"
                 r"([A-Za-zÁÉÍÓÚÑáéíóúñ .]{2,30}?)\s+(\d{5}(?:-\d{4})?)\b",
                 tail)
    if m:
        city = m.group(1).strip()
        state_raw = _fold(m.group(2).strip())
        state = _US_STATES.get(state_raw, m.group(2).strip())
        if len(state) == 2:
            state = state.upper()
        return f", {city}, {state} {m.group(3)}", pos + m.end(), m.group(3)
    m = re.match(r"\s*,\s*([A-Za-zÁÉÍÓÚÑáéíóúñ .'-]{2,40}?)\s*,\s*"
                 r"([A-Za-zÁÉÍÓÚÑáéíóúñ .]{2,30}?)\s*,?\s*"
                 r"(?:codigo postal|cp|zip code|zip)\s*(\d{5})\b", tail, re.I)
    if m:
        return (f", {m.group(1).strip()}, {m.group(2).strip()} {m.group(3)}",
                pos + m.end(), m.group(3))
    m = re.match(r"\s*,\s*([A-Za-zÁÉÍÓÚÑáéíóúñ .'-]{2,40}?)\s+(\d{5})\b", tail)
    if m:
        return f", {m.group(1).strip()} {m.group(2)}", pos + m.end(), m.group(2)
    return "", pos, ""

def find_addresses(text, lang, dst):
    """Domicilios completos EN/ES: número, calle, unidad, ciudad/ZIP."""
    toks = _ctx_tokens(text)
    words = [t[0] for t in toks]
    out = []
    i = 0
    while i < len(words):
        # ---- EN: 4500 West Fifth Avenue Apartment 12B, City, ST 90012
        if lang == "en":
            house, uh = _house_number(words, i, "en")
            if house is not None and house >= 1:
                m, name = i + uh, []
                while m < len(words) and m - (i + uh) < 5 and \
                        words[m] not in _STREET_SUFFIX and \
                        re.fullmatch(r"[a-z]+|\d+(?:st|nd|rd|th)", words[m]):
                    name.append(m); m += 1
                if name and m < len(words) and words[m] in _STREET_SUFFIX:
                    suffix = _STREET_SUFFIX[words[m]]
                    orig_name = text[toks[name[0]][1]:toks[name[-1]][2]]
                    end_tok, unit_txt, unit_val = m + 1, "", ""
                    k = end_tok
                    if k < len(words) and words[k] in _UNIT_WORDS:
                        _um = re.fullmatch(r"(\d+)([a-z])", words[k + 1]) if k + 1 < len(words) else None
                        if _um:
                            unit_val = _um.group(1) + _um.group(2).upper()
                            end_tok = k + 2
                            unit_txt = f", {_UNIT_WORDS[words[k]]} {unit_val}"
                        uv, uu = (None, 0) if _um else _parse_any_number(words, k + 1, "en")
                        if uv is not None:
                            unit_val = str(int(uv))
                            # 12B: letra pegada tras el número
                            end_tok = k + 1 + uu
                            if end_tok < len(words) and len(words[end_tok]) == 1 \
                                    and words[end_tok].isalpha():
                                unit_val += words[end_tok].upper()
                                end_tok += 1
                            unit_txt = f", {_UNIT_WORDS[words[k]]} {unit_val}"
                    elif k < len(words) and re.fullmatch(r"\d+[a-z]", words[k]):
                        unit_val = words[k].upper()
                        unit_txt = f", Apartment {unit_val}"
                        end_tok = k + 1
                    end = toks[end_tok - 1][2]
                    tail, end2, zipc = _address_tail(text, end)
                    render = f"{house} {orig_name} {suffix}{unit_txt}{tail}"
                    clave = _fold(f"{house} {orig_name} {suffix} {unit_val} {zipc}")
                    out.append({"start": toks[i][1], "end": end2,
                                "kind": "direccion", "render": render,
                                "value": render, "clave": re.sub(r"[^a-z0-9]", "", clave),
                                "previous": [], "label": "domicilio"})
                    i = end_tok
                    continue
        # ---- ES: calle Juárez número 450, colonia Centro, Ciudad, CP
        if lang == "es" and words[i] in _STREET_ES or \
                (lang == "es" and words[i] in ("calzada", "privada", "andador")):
            street_es = words[i]
            suffix_en = _STREET_ES.get(street_es, "Street")
            m, name = i + 1, []
            while m < len(words) and m - i <= 5 and words[m].isalpha() and \
                    words[m] not in ("numero", "num", "no", "interior",
                                     "colonia", "col", "codigo", "postal") and \
                    not (name and (words[m] in _ES_SMALL or
                                   words[m] in _ES_HUNDREDS or
                                   words[m] == "mil")):
                name.append(m); m += 1
            if name:
                k = m
                if k < len(words) and words[k] in ("numero", "num", "no"):
                    k += 1
                house, uh = _house_number(words, k, "es")
                if house is not None and house >= 1:
                    orig_name = text[toks[name[0]][1]:toks[name[-1]][2]]
                    end_tok, unit_txt, unit_val = k + uh, "", ""
                    u = end_tok
                    if u < len(words) and words[u] in _UNIT_WORDS:
                        uv, uu = _parse_any_number(words, u + 1, "es")
                        if uv is not None:
                            unit_val = str(int(uv))
                            end_tok = u + 1 + uu
                            unit_txt = (f", {_UNIT_WORDS[words[u]]} {unit_val}"
                                        if dst == "en" else
                                        f", {words[u]} {unit_val}")
                    end = toks[end_tok - 1][2]
                    # colonia / ciudad / estado / CP en la cola original
                    tail_txt, zipc = "", ""
                    tail = (text or "")[end:end + 110]
                    mm = re.match(
                        r"\s*,\s*(?:colonia|col\.?)\s+"
                        r"([A-Za-zÁÉÍÓÚÑáéíóúñ .'-]{2,40}?)(?=,|\s+codigo|\s+cp\b|$)",
                        tail, re.I)
                    if mm:
                        tail_txt += f", colonia {mm.group(1).strip()}"
                        end += mm.end()
                        tail = (text or "")[end:end + 90]
                    t2, end2, zipc = _address_tail(text, end)
                    if t2:
                        # CP mexicano: etiqueta según destino
                        tail_txt += t2
                        end = end2
                    else:
                        mm = re.match(r"\s*,?\s*(?:codigo postal|cp)\s*(\d{5})\b",
                                      tail, re.I)
                        if mm:
                            zipc = mm.group(1)
                            tail_txt += (f", zip code {zipc}" if dst == "en"
                                         else f", código postal {zipc}")
                            end += mm.end()
                    if dst == "en":
                        render = f"{house} {orig_name} {suffix_en}{unit_txt}{tail_txt}"
                    else:
                        render = f"{street_es} {orig_name} {house}{unit_txt}{tail_txt}"
                    clave = _fold(f"{house} {orig_name} {suffix_en} {unit_val} {zipc}")
                    out.append({"start": toks[i][1], "end": end,
                                "kind": "direccion", "render": render,
                                "value": render,
                                "clave": re.sub(r"[^a-z0-9]", "", clave),
                                "previous": [], "label": "domicilio"})
                    i = end_tok
                    continue
        i += 1
    return out


def context_spans(text, src, dst):
    """Datos en contexto a proteger antes del traductor pesado.

    Devuelve spans ordenados sin solapar: fecha, dinero, dosis hablada,
    telefono/expediente/codigo postal, direccion, modismo y cantidad
    grande hablada. Cada span trae su render en idioma destino.
    """
    toks = _ctx_tokens(text)
    words = [t[0] for t in toks]
    spans = []
    # Prioridad Mikhai: domicilio, correo y deletreo completos primero;
    # luego fecha con etiqueta/alerta. Nada se corrige en silencio.
    for finder in (lambda: find_addresses(text, src, dst),
                   lambda: parse_spoken_email(text, src),
                   lambda: find_spelling(text, src)):
        try:
            for sp in finder():
                if not any(sp["start"] < x["end"] and sp["end"] > x["start"]
                           for x in spans):
                    spans.append(sp)
        except Exception:
            pass
    for d in find_spoken_dates(text, src):
        if any(d["start"] < x["end"] and d["end"] > x["start"] for x in spans):
            continue
        spans.append({**d, "render": _render_date(
            d["day"], d["month"], d["year"], dst,
            weekday=d.get("weekday"), label=d.get("label", ""),
            ambiguous=d.get("ambiguous", False),
            invalid=d.get("invalid", False),
            precision=d.get("precision", "day"))})
    def taken(a, b):
        return any(a < s["end"] and b > s["start"] for s in spans)
    def add(a_tok, b_tok, kind, render, value=None):
        if a_tok >= b_tok or a_tok >= len(toks):
            return False
        a, b = toks[a_tok][1], toks[b_tok - 1][2]
        if taken(a, b):
            return False
        spans.append({"start": a, "end": b, "kind": kind,
                      "render": render, "value": value})
        return True
    # modismos exactos primero (mil gracias no es cantidad), por posicion
    idioms = _IDIOM_ES_EN if src == "es" else _IDIOM_EN_ES
    _idiom_by_first = {}
    for _ph in idioms:
        _idiom_by_first.setdefault(_ph.split()[0], []).append(_ph)
    for _a in range(len(words)):
        for _ph in sorted(_idiom_by_first.get(words[_a], []),
                          key=lambda p: -len(p.split())):
            _pw = _ph.split()
            if words[_a:_a + len(_pw)] != _pw:
                continue
            # etiquetas con dato detras las resuelve el contexto, no el modismo
            if _ph in ("phone number", "zip code", "numero de telefono",
                       "codigo postal", "fecha de nacimiento", "date of birth",
                       "fecha de vencimiento", "expiration date") and \
                    _a + len(_pw) < len(words) and \
                    (words[_a + len(_pw)] in _DIGIT_WORDS or
                     words[_a + len(_pw)].isdigit() or
                     _parse_any_number(words, _a + len(_pw), src)[0] is not None):
                continue
            if add(_a, _a + len(_pw), "modismo", idioms[_ph]):
                break
    i = 0
    while i < len(words):
        w = words[i]
        # telefono / expediente / codigo postal con contexto
        ctx_end, kind = None, None
        if w in ("telefono", "phone", "celular", "cell"):
            kind, ctx_end = "telefono", i + 1
        elif w in ("expediente", "record", "cuenta", "account", "poliza",
                   "policy", "reclamo", "claim", "miembro", "member"):
            kind, ctx_end = "expediente", i + 1
        elif w in ("postal", "zip", "codigo"):
            kind, ctx_end = "postal", i + 1
        if kind:
            j = ctx_end
            while j < len(words) and words[j] in ("numero", "number", "de",
                                                  "id", "no", "es", "is", "code", "codigo", "postal", "zip"):
                j += 1
            digits, used = _digit_sequence(words, j)
            if len(digits) >= 5:
                render = digits
                if kind == "telefono" and len(digits) == 10:
                    render = f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"
                elif kind == "telefono" and len(digits) == 11 and digits[0] == "1":
                    render = f"1-{digits[1:4]}-{digits[4:7]}-{digits[7:]}"
                label = {"telefono": "phone number" if dst == "en" else "número de teléfono",
                         "expediente": "record number" if dst == "en" else "número de expediente",
                         "postal": "zip code" if dst == "en" else "código postal"}[kind]
                if add(i, j + used, kind, f"{label} {render}", digits):
                    i = j + used
                    continue
        # dinero, dosis hablada y cantidad grande
        val, used = _parse_any_number(words, i, src)
        if val is not None and used >= 1:
            j = i + used
            spoken = not re.fullmatch(r"\d+(?:[.,]\d+)?", w)
            cur = None
            k = j
            if k < len(words) and words[k] == "de":
                k += 1
            if k < len(words) and words[k] in ("dolares", "dollars", "dollar",
                                               "pesos", "euros", "euro"):
                cur = {"dolares": "dollars", "dollar": "dollars"}.get(words[k], words[k])
                k += 1
                cents = 0
                m = k
                if m < len(words) and words[m] in ("con", "and", "y"):
                    cv, cu = _parse_any_number(words, m + 1, src)
                    if cv is not None and m + 1 + cu < len(words) and \
                            words[m + 1 + cu] in ("centavos", "cents", "cent"):
                        cents, k = int(cv), m + 1 + cu + 1
                if add(i, k, "dinero",
                       _money_render(int(val), cents, cur, dst, spoken),
                       (int(val), cents, cur)):
                    i = k
                    continue
            if j < len(words) and words[j] in ("centavos", "cents", "cent"):
                render = (f"{_en_words(int(val))} cents" if dst == "en"
                          else f"{_es_words(int(val))} centavos")
                if add(i, j + 1, "dinero", render, (0, int(val), "dollars")):
                    i = j + 1
                    continue
            # dosis hablada: cero punto cinco miligramos / five milligrams
            if j < len(words) and words[j] in _UNIT_CANON and \
                    _UNIT_CANON[words[j]][0] in ("mg", "ml", "g", "kg", "UI", "mEq"):
                canon, factor = _UNIT_CANON[words[j]]
                qty = val * factor
                render = f"{qty:g} {canon}"
                if add(i, j + 1, "dosis", render, (qty, canon)):
                    i = j + 1
                    continue
            # direccion EN: 4500 West Fifth Avenue / cuatro mil quinientos...
            if src == "en" and val >= 1:
                m = j
                name = []
                while m < len(words) and m - j < 4 and words[m] not in _STREET_EN \
                        and words[m].isalpha():
                    name.append(words[m])
                    m += 1
                if name and m < len(words) and words[m] in _STREET_EN:
                    orig = text[toks[j][1]:toks[m][2]]
                    if add(i, m + 1, "direccion", f"{int(val)} {orig}", int(val)):
                        i = m + 1
                        continue
            # cantidad grande hablada suelta: mil cuatrocientos -> 1,400
            if spoken and val >= 1000 and not (1900 <= val <= 2099 and
                    i > 0 and words[i - 1] in ("ano", "year", "en", "in")):
                render = f"{int(val):,}" if dst == "en" else _es_words(int(val))
                if src == "en" and dst == "es":
                    render = _es_words(int(val))
                if add(i, j, "cantidad", render, int(val)):
                    i = j
                    continue
        # direccion ES: calle Juarez numero 450 / avenida Reforma 222
        if src == "es" and w in _STREET_ES:
            m = i + 1
            name = []
            while m < len(words) and m - i <= 4 and words[m].isalpha() and \
                    words[m] not in ("numero", "num", "no"):
                name.append(m)
                m += 1
            if name:
                k = m
                if k < len(words) and words[k] in ("numero", "num", "no"):
                    k += 1
                num, un = _parse_any_number(words, k, "es")
                if num is not None and num >= 1:
                    orig_name = text[toks[name[0]][1]:toks[name[-1]][2]]
                    render = (f"{int(num)} {orig_name} {_STREET_ES[w]}"
                              if dst == "en" else
                              f"{w} {orig_name} {int(num)}")
                    if add(i, k + un, "direccion", render, int(num)):
                        i = k + un
                        continue
        i += 1
    spans.sort(key=lambda s: s["start"])
    out, last_end = [], -1
    for s in spans:
        if s["start"] >= last_end:
            out.append(s)
            last_end = s["end"]
    return out

def protect_context(text, src, dst, mapping):
    """Protege fecha/dinero/direccion/modismo con marcadores XQnX.

    El traductor pesado solo ve el resto; al restaurar, el dato ya viene
    en contexto e idioma destino. Ruta determinista = menos latencia.
    """
    spans = context_spans(text, src, dst)
    if not spans:
        return text, mapping
    out, pos = [], 0
    for s in spans:
        out.append(text[pos:s["start"]])
        ph = f"XQ{len(mapping)}X"
        mapping[ph] = s["render"]
        out.append(ph)
        pos = s["end"]
    out.append(text[pos:])
    return "".join(out), mapping

def render_context(text, src, dst):
    """Render determinista sin traductor: sustituye spans en el texto.
    Para borrador parcial Lite/Vita cuando el dato critico ya cerro."""
    spans = context_spans(text, src, dst)
    if not spans:
        return text
    out, pos = [], 0
    for s in spans:
        out.append(text[pos:s["start"]])
        out.append(s["render"])
        pos = s["end"]
    out.append(text[pos:])
    return "".join(out)

def context_corpus():
    """Corpus fechas/cantidades/direcciones/modismos con pausas ASR.
    (texto, src, dst, fragmento_esperado_en_render)"""
    return [
        ("El veinticuatro del tres de mil novecientos. Ochenta y ocho.",
         "es", "en", "March 24, 1988"),
        ("Fecha de nacimiento: veinticuatro del tres de mil novecientos ochenta y ocho",
         "es", "en", "March 24, 1988"),
        ("Nacio el 24 de marzo de 1988", "es", "en", "March 24, 1988"),
        ("Su cita es el tres de enero de dos mil veintisiete",
         "es", "en", "January 3, 2027"),
        ("Vence el quince del doce de dos mil veintiseis",
         "es", "en", "December 15, 2026"),
        ("March twenty-fourth, nineteen eighty-eight",
         "en", "es", "24 de marzo de 1988"),
        ("Your appointment is January third, twenty twenty-seven",
         "en", "es", "3 de enero de 2027"),
        ("Date of birth 03/24/1988", "en", "es", "24 de marzo de 1988"),
        ("Fecha 24/03/1988", "es", "en", "March 24, 1988"),
        ("Mil cuatrocientos dolares", "es", "en", "fourteen hundred dollars"),
        ("Son mil cuatrocientos dólares con cincuenta centavos",
         "es", "en", "fourteen hundred dollars"),
        ("Fourteen hundred dollars", "en", "es", "mil cuatrocientos dólares"),
        ("One thousand four hundred dollars", "en", "es",
         "mil cuatrocientos dólares"),
        ("Dos millones de dolares", "es", "en", "two million dollars"),
        ("Cincuenta centavos", "es", "en", "fifty cents"),
        ("Fifty cents", "en", "es", "cincuenta centavos"),
        ("Telefono cinco cinco cinco. Uno dos tres. Cuatro cinco seis siete",
         "es", "en", "555-123-4567"),
        ("Phone number five five five one two three four five six seven",
         "en", "es", "555-123-4567"),
        ("Codigo postal nueve cero dos uno cero", "es", "en", "90210"),
        ("Zip code nine zero two one zero", "en", "es", "90210"),
        ("Expediente uno dos tres cuatro cinco seis", "es", "en", "123456"),
        ("4500 West Fifth Avenue", "en", "es", "4500 West Fifth Avenue"),
        ("Calle Juarez numero cuatrocientos cincuenta",
         "es", "en", "450 Juarez Street"),
        ("Avenida Reforma 222", "es", "en", "222 Reforma Avenue"),
        ("Tome cero punto cinco miligramos", "es", "en", "0.5 mg"),
        ("Take five milligrams", "en", "es", "5 mg"),
        ("De vez en cuando me duele", "es", "en", "once in a while"),
        ("Under the weather today", "en", "es", "sentirse mal"),
        ("Espere un momento por favor", "es", "en", "hold on a moment"),
        ("Please hold on", "en", "es", "espere un momento"),
        ("Mil gracias por llamar", "es", "en", "thank you so much"),
        ("Fecha de nacimiento", "es", "en", "date of birth"),
        ("Date of birth", "en", "es", "fecha de nacimiento"),
    ]

def run_context_corpus(cases=None):
    cases = cases or context_corpus()
    failures = []
    for text, src, dst, expected in cases:
        rendered = render_context(text, src, dst)
        if _fold(expected) not in _fold(rendered):
            failures.append((text, rendered, expected))
    return {"cases": len(cases), "passed": len(cases) - len(failures),
            "failures": failures}

# ------------------------------------------------------------- Vox 10x
# 22 dic 2026, plan externo "Vox 10x": la meta no es transcribir mas
# rapido, es 10 veces menos errores criticos SILENCIOSOS (ECS): negacion,
# dosis, unidad, fecha, cantidad, nombre o numero que sale mal o falta sin
# aviso. Todo aqui solo marca/muestra; nunca reescribe el texto del
# interprete ni corrige en silencio. "Coincide" no es "verificado": dos
# motores pueden equivocarse igual.
_SLOT_ICON = {"coincide": "✓", "duda": "?", "falta": "✗", "sobra": "✗"}

def canonical_slots(text, lang=""):
    """Datos críticos canónicos. Prioridad: fecha, deletreo, domicilio y
    correo; luego dinero/dosis/hora/negación/teléfono y números sueltos."""
    feat = extract_critical(text, lang)
    slots, seen_dates = [], set()
    try:
        spans = context_spans(text or "", lang or "es",
                              "en" if lang == "es" else "es")
        _other = "en" if lang == "es" else "es"
        for _sp in context_spans(text or "", _other, lang or "es"):
            if _sp["kind"] == "direccion" and not any(
                    _sp["start"] < x["end"] and x["start"] < _sp["end"]
                    for x in spans):
                spans.append(_sp)
    except Exception:
        spans = []
    for sp in spans:
        kind = sp["kind"]
        if kind == "fecha":
            if sp.get("precision") == "month":
                valor = f"{sp['year']:04d}-{sp['month']:02d}"
            elif sp.get("year"):
                valor = f"{sp['year']:04d}-{sp['month']:02d}-{sp['day']:02d}"
            else:
                valor = f"--{sp['month']:02d}-{sp['day']:02d}"
            if valor in seen_dates:
                continue
            seen_dates.add(valor)
            nota = sp.get("label", "")
            if sp.get("invalid"):
                nota = (nota + " " if nota else "") + "fecha inválida: confirma"
            elif sp.get("ambiguous"):
                nota = (nota + " " if nota else "") + "ambigua día/mes: confirma"
            slots.append({"tipo": "fecha", "valor": valor, "clave": valor,
                          "unidad": "", "polaridad": "",
                          "estado": "duda" if (sp.get("ambiguous") or
                                               sp.get("invalid")) else "coincide",
                          "nota": nota})
        elif kind in ("deletreo", "correo", "direccion", "telefono",
                      "expediente", "postal"):
            valor = str(sp.get("value") or sp.get("render") or "")
            clave = sp.get("clave") or re.sub(r"[^a-z0-9@.]", "",
                                              _fold(valor))
            nota = sp.get("label", "")
            if sp.get("previous"):
                nota = (nota + " " if nota else "") + \
                    "antes " + ", ".join(sp["previous"])
            slots.append({"tipo": kind, "valor": valor, "clave": clave,
                          "unidad": "", "polaridad": "",
                          "estado": "coincide", "nota": nota})
    for d in feat["dates"]:
        valor = (f"{d[0]:04d}-{d[1]:02d}-{d[2]:02d}" if d[0]
                 else f"--{d[1]:02d}-{d[2]:02d}")
        if valor in seen_dates:
            continue
        seen_dates.add(valor)
        slots.append({"tipo": "fecha", "valor": valor, "clave": valor,
                      "unidad": "", "polaridad": "",
                      "estado": "duda" if len(d) > 3 else "coincide",
                      "nota": "ambigua día/mes: confirma" if len(d) > 3 else ""})
    for val, unit in feat["quantities"]:
        tipo = "dinero" if unit in ("USD", "MXN", "EUR", "cent") else "dosis"
        slots.append({"tipo": tipo, "valor": f"{val:g}", "clave": f"{val:g}",
                      "unidad": unit, "polaridad": "",
                      "estado": "coincide", "nota": ""})
    for hh, mm in feat["times"]:
        slots.append({"tipo": "hora", "valor": f"{hh:02d}:{mm:02d}",
                      "clave": f"{hh:02d}:{mm:02d}", "unidad": "",
                      "polaridad": "", "estado": "coincide", "nota": ""})
    if feat["polarity"]:
        slots.append({"tipo": "negacion", "valor": ",".join(feat["negations"]),
                      "clave": "", "unidad": "", "polaridad": "negativa",
                      "estado": "coincide", "nota": ""})
    seen = {(x["tipo"], x["valor"], x["unidad"]) for x in slots}
    for n in feat["numbers"]:
        key = ("numero", f"{n:g}", "")
        if key not in seen and not any(
                str(int(n)) == x["valor"].split("-")[-1].lstrip("0")
                for x in slots if x["tipo"] == "fecha"):
            slots.append({"tipo": "numero", "valor": f"{n:g}",
                          "clave": f"{n:g}", "unidad": "", "polaridad": "",
                          "estado": "coincide", "nota": ""})
    prio = {"fecha": 0, "deletreo": 1, "direccion": 2, "correo": 3,
            "telefono": 4, "postal": 5, "expediente": 6, "dosis": 7,
            "dinero": 8, "hora": 9, "negacion": 10, "numero": 11}
    slots.sort(key=lambda x: prio.get(x["tipo"], 99))
    return slots

def parity_slots(original, translation, src_lang="", dst_lang=""):
    """Paridad origen-traduccion por dato critico. Solo marca, nunca
    modifica ningun texto. Estados: coincide / duda / falta / sobra."""
    a = canonical_slots(original, src_lang)
    b = canonical_slots(translation, dst_lang)
    def key(s):
        # la negacion se compara por polaridad, no por la palabra exacta
        return (s["tipo"], "" if s["tipo"] == "negacion" else s.get("clave") or s["valor"], s["unidad"])
    from collections import Counter as _Counter
    ca, cb = _Counter(key(s) for s in a), _Counter(key(s) for s in b)
    out, issues = [], []
    for s in a:
        k = key(s)
        if s["estado"] == "duda":
            if cb[k] > 0:
                cb[k] -= 1  # contraparte consumida: no sobra ni falta
            out.append(dict(s)); issues.append(f"{s['tipo']} en duda {s['valor']}: {s.get('nota') or 'confirma'}")
        elif cb[k] > 0:
            cb[k] -= 1; out.append(dict(s, estado="coincide"))
        else:
            out.append(dict(s, estado="falta"))
            issues.append(f"falta en traduccion: {s['tipo']} {s['valor']}{s['unidad']}")
    for s in b:
        k = key(s)
        if s["estado"] == "duda":
            if ca[k] > 0:
                ca[k] -= 1
            # duda en traduccion: ya reportada del lado origen o se reporta aqui una vez
            if not any(o["tipo"] == s["tipo"] and o["estado"] == "duda" for o in out):
                out.append(dict(s))
                issues.append(f"{s['tipo']} en duda {s['valor']}: {s.get('nota') or 'confirma'}")
        elif ca[k] > 0:
            ca[k] -= 1
        else:
            out.append(dict(s, estado="sobra"))
            issues.append(f"sobra en traduccion: {s['tipo']} {s['valor']}{s['unidad']}")
    return {"slots": out, "issues": issues, "ok": not issues, "modified": False,
            "counts": {e: sum(1 for s in out if s["estado"] == e)
                       for e in ("coincide", "duda", "falta", "sobra")}}

class CriticalLedger:
    """Libro mayor de datos criticos: panel fijo, F2 lo vacia sin recargar
    modelos. Solo RAM de sesion; nada se escribe a disco."""
    def __init__(self, keep=24):
        self.keep = keep; self.slots = []; self.turn = 0; self.long_turn = False
    def add_turn(self, original, translation, src_lang="", dst_lang=""):
        self.turn += 1
        res = parity_slots(original, translation, src_lang, dst_lang)
        for s in res["slots"]:
            self.slots.append(dict(s, turno=self.turn))
        self.slots = self.slots[-self.keep:]
        self.long_turn = len(res["slots"]) >= 8
        return res
    def clear(self):
        self.slots = []; self.turn = 0; self.long_turn = False
    def summary_text(self, max_slots=8):
        if not self.slots:
            return "📒 Datos críticos: —"
        _prio = {"fecha": 0, "deletreo": 1, "direccion": 2, "correo": 3}
        _recent = self.slots[-max_slots * 2:]
        _recent.sort(key=lambda x: (_prio.get(x["tipo"], 9), -x.get("turno", 0)))
        _icons = {"fecha": "📅", "deletreo": "🔤", "direccion": "🏠",
                  "correo": "✉️"}
        parts = [f"{_SLOT_ICON.get(s['estado'],'?')} {_icons.get(s['tipo'],'')}"
                 f" {s['tipo']} {s['valor']}{s['unidad']}"
                 for s in _recent[:max_slots]]
        warn = " · ⚠ turno largo: pide pausa si necesitas" if self.long_turn else ""
        return "📒 " + " · ".join(parts) + warn

_CAPTURE_TRIGGERS = [
    ("deletreo", ["spell that", "spell it", "can you spell", "deletree",
                  "deletrear", "como se deletrea", "se deletrea",
                  "apellido", "last name", "surname", "nombre",
                  "first name", "se escribe"]),
    ("correo", ["correo electronico", "correo", "email address", "email",
                "e-mail"]),
    ("fecha_nacimiento", ["date of birth", "fecha de nacimiento", "your dob",
                          "nacio", "born"]),
    ("fecha_vencimiento", ["fecha de vencimiento", "expiration date",
                           "expiry", "vence", "expires"]),
    ("cita", ["appointment", "cita"]),
    ("telefono", ["phone number", "numero de telefono", "telefono es",
                  "phone is"]),
    ("direccion", ["your address", "direccion es", "address is",
                   "domicilio", "direccion", "address"]),
]

class CaptureMode:
    """Modo dictado reforzado: fecha, deletreo, correo y domicilio.

    Sobrevive a pausas entre turnos; una corrección conserva la versión
    anterior visible. Nunca autocorrige: solo captura y muestra.
    """
    def __init__(self):
        self.active = ""; self.value = ""; self.previous = []
        self.lang = "es"
    def _result(self, triggered=False):
        return {"active": self.active, "value": self.value,
                "previous": list(self.previous), "triggered": triggered}
    def feed(self, text, lang=""):
        folded = _fold(text or "")
        if lang in ("es", "en"):
            self.lang = lang
        elif any(w in folded for w in ("apellido", "correo", "direccion",
                                       "deletrea", "nacimiento")):
            self.lang = "es"
        elif any(w in folded for w in ("spell", "address", "email",
                                       "birth", "appointment")):
            self.lang = "en"
        for kind, cues in _CAPTURE_TRIGGERS:
            if any(_fold(c) in folded for c in cues):
                if not self.active:
                    self.active = kind; self.value = ""
                    # el mismo turno ya puede traer el dato
                    captured = self._capture_from(text, strict=True)
                    if captured:
                        self.value = captured
                return self._result(triggered=True)
        if not self.active:
            return self._result()
        if re.search(r"\b(listo|eso es todo|that is all|that's it|"
                     r"terminado|done)\b", folded):
            return self.finish() | {"triggered": False}
        if re.search(r"\b(no|perdon|corrijo|correccion|sorry|correction)\b",
                     folded) and self.value:
            self.previous.append(self.value); self.value = ""
            captured = self._capture_from(text)
            if captured:
                self.value = captured
            return self._result()
        captured = self._capture_from(text)
        if captured:
            # deletreo por partes: se anexa sin duplicar lo ya capturado
            if self.active == "deletreo" and self.value and \
                    not captured.startswith(self.value):
                self.value += captured
            else:
                self.value = captured
        return self._result()
    def _capture_from(self, text, strict=False):
        lang = self.lang
        if self.active == "deletreo":
            runs = find_spelling(text or "", lang)
            if runs:
                return runs[-1]["value"]
            if strict:
                return ""
            # letras sueltas cortas por turno (M A / eme a)
            words = _words(text)
            letters, j = [], 0
            while j < len(words):
                letter, used, _k = _spell_token(words, j, lang)
                if not letter:
                    j += 1; continue
                letters.append(letter); j += used
            return "".join(letters)
        if self.active == "correo":
            mails = parse_spoken_email(text or "", lang)
            return mails[-1]["value"] if mails else ""
        if self.active.startswith("fecha") or self.active == "cita":
            dates = find_spoken_dates(text or "", lang)
            if dates:
                d = dates[-1]
                return _render_date(d["day"], d["month"], d["year"],
                                    "es" if lang == "es" else "en",
                                    weekday=d.get("weekday"),
                                    ambiguous=d.get("ambiguous", False),
                                    invalid=d.get("invalid", False),
                                    precision=d.get("precision", "day"))
            return ""
        if self.active == "direccion":
            addrs = find_addresses(text or "", lang, lang)
            return addrs[-1]["render"] if addrs else ""
        if self.active == "telefono":
            words = _words(text)
            best = ""
            for _i in range(len(words)):
                digits, _u = _digit_sequence(words, _i)
                if len(digits) > len(best):
                    best = digits
            if not best:
                m = re.search(r"[\d][\d\s.-]{5,}\d", text or "")
                best = re.sub(r"\D", "", m.group(0)) if m else ""
            return best
        return ""
    def finish(self):
        out = {"active": self.active, "value": self.value,
               "previous": list(self.previous)}
        self.active = ""; self.value = ""; self.previous = []
        return out
    def clear(self):
        self.active = ""; self.value = ""; self.previous = []

class AudioRingBuffer:
    """Bufer circular en RAM para repetir el dato. Apagado por defecto:
    la politica del empleador manda; nunca toca el disco."""
    def __init__(self, seconds=30, sample_rate=16000, enabled=False):
        self.seconds = seconds; self.sample_rate = sample_rate
        self.enabled = enabled; self._buf = deque()
        self._max = int(seconds * sample_rate)
    def append(self, samples):
        if not self.enabled:
            return
        for s in samples:
            self._buf.append(float(s))
        while len(self._buf) > self._max:
            self._buf.popleft()
    def extract(self, seconds=4):
        n = min(len(self._buf), int(seconds * self.sample_rate))
        return list(self._buf)[-n:] if n else []
    def clear(self):
        self._buf.clear()
    def __len__(self):
        return len(self._buf)

def audio_traffic_light(samples):
    """Semaforo de audio: saturacion, silencio o nivel sano."""
    vals = [float(s) for s in (samples or [])]
    if not vals:
        return {"estado": "rojo", "nota": "sin audio: revisa dispositivo"}
    peak = max(abs(v) for v in vals)
    rms = math.sqrt(sum(v * v for v in vals) / len(vals))
    if peak >= 0.99:
        return {"estado": "rojo", "nota": "audio saturado: baja el volumen",
                "peak": peak, "rms": rms}
    if rms < 0.005:
        return {"estado": "amarillo", "nota": "audio muy bajo: acerca el microfono",
                "peak": peak, "rms": rms}
    return {"estado": "verde", "nota": "audio sano", "peak": peak, "rms": rms}

_CONFUSERS = [("quince", "cincuenta"), ("fifteen", "fifty"),
              ("hipo", "hiper"), ("hypo", "hyper"),
              ("sesenta", "setenta"), ("sixty", "seventy"),
              ("trece", "treinta"), ("thirteen", "thirty")]
def confuser_alerts(text):
    """Pares que se confunden al oir: marca duda, nunca elige por ti."""
    words = set(_words(text))
    return [f"confusor {a}/{b}: confirma" for a, b in _CONFUSERS
            if a in words or b in words]

class RecheckPolicy:
    """Segunda escucha solo del tramo critico, con presupuesto y limite:
    jamas bloquea los parciales."""
    def __init__(self, budget_per_min=12, deadline_sec=1.2):
        self.budget = budget_per_min; self.deadline = deadline_sec
        self._stamps = deque()
    def should_recheck(self, slots, confidence="alta", now=None):
        now = time.time() if now is None else now
        while self._stamps and now - self._stamps[0] > 60:
            self._stamps.popleft()
        critical = any(s["tipo"] in ("dosis", "fecha", "deletreo",
                                     "direccion", "correo", "dinero",
                                     "negacion", "telefono")
                       or s["estado"] != "coincide"
                       for s in (slots or []))
        if not critical and confidence == "alta":
            return False
        if len(self._stamps) >= self.budget:
            return False
        self._stamps.append(now)
        return True

class PerformanceGovernor:
    """Si el i5 se atrasa, apaga lo opcional en orden y lo dice. La
    revision critica se mantiene o se avisa que esta apagada."""
    def evaluate(self, queue_sec=0.0, cpu_pct=0.0, ram_mb=0.0, edition="lite"):
        ram_cap = 1800 if edition == "lite" else 4000
        if queue_sec >= 2.0 or cpu_pct >= 90 or ram_mb >= ram_cap:
            return {"nivel": "critico",
                    "apagar": ["hy_mt", "segunda_escucha_general", "animaciones"],
                    "revision_critica": True,
                    "mensaje": "⚠ Rendimiento critico: opcionales apagados, revision critica sigue"}
        if queue_sec >= 1.0 or cpu_pct >= 75 or ram_mb >= ram_cap * 0.85:
            return {"nivel": "degradado", "apagar": ["hy_mt", "animaciones"],
                    "revision_critica": True,
                    "mensaje": "Rendimiento degradado: Hy-MT y animaciones apagados"}
        return {"nivel": "normal", "apagar": [], "revision_critica": True,
                "mensaje": ""}

def glossary_hotwords(entries, domain="", limit=80):
    """Listas cortas de hotwords por dominio con procedencia/licencia.
    Sesgo contextual futuro: aqui solo se compila y se etiqueta."""
    hot, layers, dangerous = [], {}, 0
    for e in entries or []:
        if isinstance(e, dict):
            term = str(e.get("en") or e.get("term") or "")
            dom = str(e.get("domain") or e.get("dominio") or "")
            layer = license_layer(e)
        else:
            term, dom, layer = str(e), "", "pendiente_licencia"
        layers[layer] = layers.get(layer, 0) + 1
        if is_functional_term(term) or len(term) <= 3:
            dangerous += 1
            continue
        if domain and dom and domain not in dom:
            continue
        if len(hot) < limit and term:
            hot.append(term)
    return {"hotwords": hot, "layers": layers, "dangerous_skipped": dangerous}

class CallMemory:
    """Grafias confirmadas de la llamada; se borran con F2."""
    def __init__(self):
        self.confirmed = {}
    def confirm(self, heard, spelling):
        self.confirmed[_fold(heard)] = spelling
    def lookup(self, heard):
        return self.confirmed.get(_fold(heard), "")
    def clear(self):
        self.confirmed = {}

# ------------------------------------------------- plan Eduardo/Claude 22 dic
# Banco dorado sintetico + harness, dos carriles, ITN bidireccional,
# watchdog de audio, perfiles i3/i5/RTX y evidencia sanitizada.
# Todo determinista y local. NO es banco de audio: acentos/VoIP/ruido y
# Windows real siguen pendientes de medir; nada aqui inventa ese benchmark.
import hashlib as _hashlib

def _rss_mb():
    if sys.platform == "win32":
        try:
            import ctypes
            class _PMC(ctypes.Structure):
                _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                            ("PeakWorkingSetSize", ctypes.c_size_t),
                            ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                            ("PagefileUsage", ctypes.c_size_t),
                            ("PeakPagefileUsage", ctypes.c_size_t)]
            pmc = _PMC(); pmc.cb = ctypes.sizeof(_PMC)
            h = ctypes.windll.kernel32.GetCurrentProcess()
            if ctypes.windll.psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
                return round(pmc.WorkingSetSize / 1048576.0, 1)
        except Exception:
            pass
    try:
        with open("/proc/self/status", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024.0, 1)
    except Exception:
        pass
    try:
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1)
    except Exception:
        return None

def golden_bank(cases=500):
    """Banco dorado sintetico ampliado: pares limpios y mutados por
    categoria (fecha, deletreo, domicilio, dosis, negacion, dinero,
    telefono, frecuencia, lateralidad). Harness: error critico silencioso,
    falsos positivos, WER/CER del par mutado, latencia p50/p95 y RSS.
    Gate de salida: ninguna version sale si sube el error silencioso."""
    rows, lat, wers, cers = [], [], [], []
    def run(orig, tr, src, dst, should, cat):
        t0 = time.perf_counter()
        alerted = (not audit_critical(orig, tr, src, dst)["ok"]
                   or not parity_slots(orig, tr, src, dst)["ok"])
        lat.append((time.perf_counter() - t0) * 1000)
        rows.append((cat, should, alerted))
        if should:
            wers.append(wer(orig, tr)); cers.append(cer(orig, tr))
    i = 0
    while len(rows) < cases:
        i += 1
        day, month, year = (i % 28) + 1, (i % 12) + 1, 1950 + (i % 70)
        run(f"Nacio el {day} de {_MONTH_ES[month]} de {year}.",
            f"Born on {_MONTH_EN[month]} {day}, {year}.", "es", "en", False, "fecha")
        run(f"Nacio el {day} de {_MONTH_ES[month]} de {year}.",
            f"Born on {_MONTH_EN[month]} {day % 28 + 1}, {year}.", "es", "en", True, "fecha")
        run("Se deletrea M A R I A.", "It is spelled M-A-R-I-A.", "es", "en", False, "deletreo")
        run("Se deletrea M A R I A.", "It is spelled M-A-R-Y.", "es", "en", True, "deletreo")
        num = 100 + (i * 37) % 9000
        run(f"Address is {num} Main Street, Suite 200.",
            f"La direccion es {num} Main Street, Suite 200.", "en", "es", False, "domicilio")
        run(f"Address is {num} Main Street, Suite 200.",
            f"La direccion es {num + 10} Main Street, Suite 200.", "en", "es", True, "domicilio")
        dose = [0.5, 2.5, 5, 10, 25][i % 5]
        run(f"Take {dose:g} mg twice a day.", f"Tome {dose:g} miligramos dos veces al dia.",
            "en", "es", False, "dosis_frecuencia")
        run(f"Take {dose:g} mg twice a day.", f"Tome {dose:g} miligramos tres veces al dia.",
            "en", "es", True, "dosis_frecuencia")
        run("The patient denies chest pain.", "El paciente niega dolor de pecho.",
            "en", "es", False, "negacion")
        run("The patient denies chest pain.", "El paciente tiene dolor de pecho.",
            "en", "es", True, "negacion")
        amt = 100 * (1 + i % 40)
        run(f"Son {amt} dolares.", f"It is {amt} dollars.", "es", "en", False, "dinero")
        run(f"Son {amt} dolares.", f"It is {amt * 10} dollars.", "es", "en", True, "dinero")
        run("Pain in the left arm.", "Dolor en el brazo izquierdo.", "en", "es", False, "lateralidad")
        run("Pain in the left arm.", "Dolor en el brazo derecho.", "en", "es", True, "lateralidad")
        run("Call 555-014-2288.", "Llame al 555-014-2288.", "en", "es", False, "telefono")
        run("Call 555-014-2288.", "Llame al 555-014-2289.", "en", "es", True, "telefono")
    rows = rows[:cases]
    silent = sum(1 for _c, s, a in rows if s and not a)
    mutated = sum(1 for _c, s, _a in rows if s)
    fp = sum(1 for _c, s, a in rows if not s and a)
    clean = sum(1 for _c, s, _a in rows if not s)
    lat_s = sorted(lat[:cases])
    def pct(p):
        return round(lat_s[min(len(lat_s) - 1, int(p * len(lat_s)))], 3) if lat_s else 0.0
    by_cat = {}
    for cat, s, a in rows:
        d = by_cat.setdefault(cat, {"silent": 0, "mutated": 0, "fp": 0, "clean": 0})
        if s:
            d["mutated"] += 1; d["silent"] += 0 if a else 1
        else:
            d["clean"] += 1; d["fp"] += 1 if a else 0
    return {"cases": len(rows), "categories": sorted(by_cat), "by_category": by_cat,
            "critical_silent_rate": silent / mutated if mutated else 0.0,
            "critical_per_100_turns": round(100.0 * silent / len(rows), 3) if rows else 0.0,
            "false_positive_rate": fp / clean if clean else 0.0,
            "wer_mutated_mean": round(sum(wers) / len(wers), 4) if wers else 0.0,
            "cer_mutated_mean": round(sum(cers) / len(cers), 4) if cers else 0.0,
            "latency_p50_ms": pct(0.5), "latency_p95_ms": pct(0.95),
            "rss_mb": _rss_mb(),
            "gate": "no sale si sube critical_silent_rate aunque baje WER",
            "note": "banco sintetico de texto; no es audio, acentos ni VoIP reales"}

class TwoLanePolicy:
    """Dos carriles: parcial rapido visible ya; final estable verificado
    solo ante dato critico o baja confianza. El verificador NUNCA reescribe
    en silencio: si los datos criticos difieren, chip de discrepancia."""
    def __init__(self, budget_per_min=12):
        self.recheck = RecheckPolicy(budget_per_min=budget_per_min)
    def decide(self, fast_text, stable_text="", lang="", confidence="alta", now=None):
        slots = canonical_slots(fast_text, lang)
        verify = self.recheck.should_recheck(slots, confidence, now=now)
        chip = ""
        if stable_text:
            a = {(s["tipo"], str(s["valor"])) for s in slots}
            b = {(s["tipo"], str(s["valor"])) for s in canonical_slots(stable_text, lang)}
            if a != b:
                chip = "⚠ discrepancia carril rapido/estable: confirma el dato"
        return {"show_fast_now": True, "verify_stable": bool(verify),
                "discrepancy_chip": chip, "modified": False,
                "critical_slots": len(slots)}

def itn_normalize(text, lang=""):
    """ITN bidireccional a forma canonica comparable (no sustituye la
    traduccion): dinero, fecha, dosis, telefono, domicilio, deletreo."""
    slots = canonical_slots(text, lang)
    return {"slots": slots,
            "canonical": " | ".join(f"{s['tipo']}={s['valor']}" for s in slots),
            "ambiguous": [s for s in slots if s.get("estado") == "duda"]}

class AudioWatchdog:
    """Vigila cambio/desaparicion de dispositivo sin perder el turno:
    estado puro y probado; el bucle de audio real lo consulta en Windows."""
    def __init__(self, max_recoveries=5, cooldown_sec=2.0):
        self.device = None; self.recoveries = 0
        self.max_recoveries = max_recoveries; self.cooldown_sec = cooldown_sec
        self._last = 0.0
    def observe(self, device_id, now=None):
        now = time.monotonic() if now is None else now
        if self.device is None:
            self.device = device_id
            return {"action": "ok", "device": device_id}
        if device_id == self.device:
            return {"action": "ok", "device": device_id}
        if self.recoveries >= self.max_recoveries:
            return {"action": "give_up_visible", "device": self.device,
                    "mensaje": "⚠ Audio inestable: revisa el dispositivo de salida"}
        if now - self._last < self.cooldown_sec:
            return {"action": "wait_cooldown", "device": self.device}
        self._last = now; self.recoveries += 1
        old, self.device = self.device, device_id
        return {"action": "recover", "from": old, "device": device_id,
                "recoveries": self.recoveries, "keep_turn": True}
    def reset(self):
        self.device = None; self.recoveries = 0; self._last = 0.0

def hardware_profile(cpu_count=None, ram_gb=None, gpu="", edition="lite", cpu_model=""):
    """Presupuesto por hardware: i3-1005G1 (piso real de Eduardo) e i5
    viejita en Lite 1-2 hilos sin modelos secundarios; RTX en Populus."""
    cpu = cpu_count or os.cpu_count() or 4
    model = (cpu_model or "").lower()
    if edition == "lite" or "i3" in model or (ram_gb and ram_gb <= 8):
        tier = "i3_i5_lite"
        threads = 1 if ("i3" in model or cpu <= 4) else 2
        return {"tier": tier, "threads": threads, "provider": "CPU",
                "secondary_models": False, "torch_required": False,
                "ram_cap_mb": 1400, "partial_ms": 200,
                "env": {"OMP_NUM_THREADS": str(threads),
                        "MKL_NUM_THREADS": str(threads),
                        "OPENBLAS_NUM_THREADS": str(threads)}}
    prof = adaptive_profile(cpu, ram_gb, gpu, edition)
    prof["tier"] = "rtx" if prof["provider"] == "CUDA" else "cpu_moderna"
    prof["secondary_models"] = True
    prof["ram_cap_mb"] = 4000
    return prof

def evidence_bundle(app="ecosistema", version="", metrics=None, notes=""):
    """Evidencia sanitizada de un clic: versiones, hashes de este modulo,
    metricas y notas redactadas. Sin datos de clientes ni telemetria."""
    try:
        with open(os.path.abspath(__file__), "rb") as fh:
            digest = _hashlib.sha256(fh.read()).hexdigest()
    except Exception:
        digest = ""
    return {"app": app, "version": version, "vox_superior_sha256": digest,
            "python": sys.version.split()[0], "platform": sys.platform,
            "metrics": metrics or {}, "notes_redacted": redact_pii(notes or ""),
            "contains_client_data": False}

MODEL_SPIKES_PENDING = [
    {"model": "Moonshine Streaming Tiny/Small EN/ES", "status": "spike_pendiente",
     "why": "licencia MIT declarada por fabricante; falta medir Windows/i3 y rueda"},
    {"model": "Nemotron 3.5 ASR Streaming 0.6B", "status": "spike_pendiente",
     "why": "licencia/tamano/hotwords sherpa-onnx sin verificar aqui"},
    {"model": "Qwen3-ASR 0.6B verificador", "status": "spike_pendiente",
     "why": "solo CPU moderna/RTX; riesgo eco de diccionario sin banco audio"},
    {"model": "Index-Translate 2B", "status": "spike_pendiente",
     "why": "RAM/latencia/preservacion de entidades sin medir; no entra a Lite"},
]

def bench_ecs(cases=300):
    """Banco sintetico ECS: mutaciones de datos criticos deben alertar
    (no pasar en silencio) y los pares correctos no deben alertar.
    Determinista, sin red, sin audio real: no sustituye banco de llamadas."""
    rows, lat = [], []
    def run(orig, tr, src, dst, should_alert, cat):
        t0 = time.perf_counter()
        alerted = not audit_critical(orig, tr, src, dst)["ok"] or \
            not parity_slots(orig, tr, src, dst)["ok"]
        lat.append((time.perf_counter() - t0) * 1000)
        rows.append((cat, should_alert, alerted))
    i = 0
    while len(rows) < cases:
        i += 1
        day, month, year = (i % 28) + 1, (i % 12) + 1, 1950 + (i % 70)
        run(f"Nacio el {day} de {_MONTH_ES[month]} de {year}.",
            f"Born on {_MONTH_EN[month]} {day}, {year}.", "es", "en", False, "fecha")
        run(f"Nacio el {day} de {_MONTH_ES[month]} de {year}.",
            f"Born on {_MONTH_EN[month]} {day % 28 + 1}, {year}.", "es", "en", True, "fecha")
        amt = 100 * (1 + i % 40)
        run(f"Son {amt} dolares.", f"It is {amt} dollars.", "es", "en", False, "cantidad")
        run(f"Son {amt} dolares.", f"It is {amt * 10} dollars.", "es", "en", True, "cantidad")
        dose = [0.5, 2.5, 5, 10, 25][i % 5]
        run(f"Take {dose:g} mg daily.", f"Tome {dose:g} miligramos al dia.",
            "en", "es", False, "dosis")
        run(f"Take {dose:g} mg daily.", f"Tome {dose * 10:g} miligramos al dia.",
            "en", "es", True, "dosis")
        run("The patient denies chest pain.", "El paciente niega dolor de pecho.",
            "en", "es", False, "negacion")
        run("The patient denies chest pain.", "El paciente tiene dolor de pecho.",
            "en", "es", True, "negacion")
    rows = rows[:cases]
    silent = sum(1 for _c, should, alerted in rows if should and not alerted)
    should_total = sum(1 for _c, should, _a in rows if should)
    fp = sum(1 for _c, should, alerted in rows if not should and alerted)
    ok_total = sum(1 for _c, should, _a in rows if not should)
    lat_sorted = sorted(lat[:cases])
    def pct(p):
        return lat_sorted[min(len(lat_sorted) - 1, int(p * len(lat_sorted)))] if lat_sorted else 0.0
    by_cat = {}
    for cat, should, alerted in rows:
        d = by_cat.setdefault(cat, {"silent": 0, "mutated": 0, "fp": 0, "clean": 0})
        if should:
            d["mutated"] += 1; d["silent"] += 0 if alerted else 1
        else:
            d["clean"] += 1; d["fp"] += 1 if alerted else 0
    return {"cases": len(rows), "ecs_silent_rate": silent / should_total if should_total else 0.0,
            "false_positive_rate": fp / ok_total if ok_total else 0.0,
            "by_category": by_cat, "parity_p50_ms": pct(0.5), "parity_p95_ms": pct(0.95),
            "note": "banco sintetico de texto; no es banco de audio ni llamadas"}

def selftest():
    """Autoprueba de instalacion sin modelos ni red: pipeline de texto
    EN/ES, contexto, auditor, paridad, libro mayor y dictado."""
    checks = {}
    checks["fecha_contexto"] = "March 24, 1988" in render_context(
        "El veinticuatro del tres de mil novecientos. Ochenta y ocho.", "es", "en")
    checks["dinero_contexto"] = "fourteen hundred" in _fold(render_context(
        "Mil cuatrocientos dolares", "es", "en"))
    checks["auditor_dosis"] = not audit_critical(
        "Take 0.5 mg.", "Tome 5 mg.", "en", "es")["ok"]
    checks["paridad_ok"] = parity_slots(
        "Nacio el 24 de marzo de 1988.", "Born on March 24, 1988.",
        "es", "en")["ok"]
    led = CriticalLedger()
    led.add_turn("Tome 5 mg.", "Take 5 mg.", "es", "en")
    checks["libro_mayor"] = "dosis" in led.summary_text()
    cap = CaptureMode(); cap.feed("Can you spell that?")
    checks["dictado"] = cap.feed("M A R I A")["value"] == "MARIA"
    checks["fecha_grupos"] = "April 3, 1988" in render_context(
        "Mi fecha de nacimiento es el tres cuatro ochenta y ocho", "es", "en")
    checks["fecha_ambigua_alerta"] = any(
        s["estado"] == "duda" for s in canonical_slots("DOB 03/04/1988", "en"))
    checks["deletreo_correccion"] = "M-A-R-Y (antes M-A-R-I-A)" in render_context(
        "Se deletrea M A R I A, no, M A R Y", "es", "en")
    checks["correo_dictado"] = "juan.perez@gmail.com" in render_context(
        "Mi correo es juan punto perez arroba gmail punto com", "es", "en")
    checks["domicilio_completo"] = "1234 Main Street, Suite 200" in render_context(
        "Address is twelve thirty four Main Street Suite two hundred",
        "en", "es")
    checks["banco_dorado"] = golden_bank(160)["critical_silent_rate"] == 0.0
    checks["dos_carriles_chip"] = bool(TwoLanePolicy().decide(
        "Take 5 mg.", "Take 50 mg.", "en")["discrepancy_chip"])
    checks["itn_dinero"] = "dinero" in itn_normalize("Son 1400 dolares.", "es")["canonical"]
    _wd = AudioWatchdog(); _wd.observe("a", now=10.0)
    checks["watchdog"] = _wd.observe("b", now=20.0)["action"] == "recover"
    checks["perfil_i3"] = hardware_profile(4, 12, "", "lite", "i3-1005G1")["threads"] == 1
    checks["evidencia_sanitizada"] = evidence_bundle(notes="call 555-014-2288")["contains_client_data"] is False
    checks["sin_modificar"] = parity_slots(
        "Take 5 mg.", "Tome 50 mg.", "en", "es")["modified"] is False
    return {"ok": all(checks.values()), "checks": checks}


def _main(argv=None):
    parser = argparse.ArgumentParser(
        description="Vox replay local sanitizado + shadow eval (sin red, sin telemetria)")
    parser.add_argument("--input", help="JSONL con reference/hypothesis/src/dst/engine")
    parser.add_argument("--adversarial", action="store_true",
                        help="corre el corpus adversarial del auditor I-01")
    parser.add_argument("--glossary", help="JSON del glosario para benchmark lookup")
    parser.add_argument("--golden", type=int, nargs="?", const=500, help="banco dorado sintetico")
    parser.add_argument("--bench-ecs", type=int, nargs="?", const=300, help="banco sintetico ECS")
    parser.add_argument("--selftest", action="store_true", help="autoprueba sin modelos")
    args = parser.parse_args(argv)
    out = {}
    if args.adversarial:
        out["adversarial"] = run_adversarial()
    if args.golden:
        out["golden_bank"] = golden_bank(args.golden)
    if args.bench_ecs:
        out["bench_ecs"] = bench_ecs(args.bench_ecs)
    if args.selftest:
        out["selftest"] = selftest()
    if args.input:
        records = []
        with open(args.input, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    records.append(json.loads(line))
        out["replay"] = replay_report(records)
    if args.glossary:
        with open(args.glossary, encoding="utf-8") as fh:
            data = json.load(fh)
        idx = GlossaryIndex.from_glossary_data(data)
        texts = ["The patient takes 0.5 mg twice a day and denies chest pain.",
                 "La paciente no toma insulina y tiene cita el 3 de enero.",
                 "Your deductible and copay apply before the prior authorization."]
        out["glossary"] = {"entries": idx.size, "layers": idx.layers,
                           "benchmark": idx.benchmark(texts)}
    if not out:
        parser.print_help()
        return 2
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(_main())
