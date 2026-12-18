import streamlit as st
from PIL import Image
import openai
import base64
import io
import os
import tempfile
import json
from datetime import datetime
import pandas as pd
from fpdf import FPDF

st.set_page_config(
    page_title="Ficha de Diagnóstico Patológico en Madera - IOCC257",
    page_icon="🪵",
    layout="centered"
)

st.title("🪵 Sistema Experto de Evaluación Patológica en Madera")
st.markdown("*Ficha de inspección técnica con base de conocimiento local, sección transversal y visión asistida (IOCC257 - UACh)*")
st.markdown("---")

# ==========================================
# 1. BASE DE CONOCIMIENTO TÉCNICO LOCAL
# ==========================================
MATRIZ_ESPECIES = {
    "No se sabe / Por verificar": {
        "durabilidad_natural": "No determinada en terreno (se aplica criterio conservador hasta identificación)",
        "umbral_humedad_critico": 20.0,
        "patogenos_frecuentes": [
            "Pudrición parda o blanca (según humedad retenida y ventilación)",
            "Deterioro mecánico/fisuración o ataque de insectos xilófagos (a verificar)"
        ],
        "nota_tecnica": "Al no contar con especie identificada, se adopta un umbral conservador de 20% de humedad y se recomienda identificación botánica/anatómica o ensayo complementario."
    },
    "Pino radiata (Pino insigne)": {
        "durabilidad_natural": "Baja / No durable en contacto con suelo o humedad alta sin impregnación",
        "umbral_humedad_critico": 20.0,
        "patogenos_frecuentes": [
            "Pudrición parda / cúbica (ej. Coniophora puteana, Gloeophyllum sepiarium)",
            "Hongos cromógenos / mancha azul (asociados a humedad elevada)",
            "Insectos xilófagos (según condición de secado y exposición)"
        ],
        "nota_tecnica": "La albura es permeable; sobre ~20% de humedad con temperatura favorable el deterioro fúngico puede avanzar rápido y afectar rigidez y resistencia."
    },
    "Coigüe (Nothofagus dombeyi)": {
        "durabilidad_natural": "Moderada a baja según proporción de albura y exposición continua",
        "umbral_humedad_critico": 20.0,
        "patogenos_frecuentes": [
            "Pudrición parda o blanca en zonas de acumulación de agua o uniones mal ventiladas",
            "Fisuración y alabeo por ciclos de humectación y secado"
        ],
        "nota_tecnica": "El duramen ofrece mejor base que la albura, pero apoyos, bases de pilares y uniones mal ventiladas concentran humedad y degradan fibras."
    },
    "Roble / Raulí (Nothofagus obliqua / alpina)": {
        "durabilidad_natural": "Moderada a buena en duramen, pero vulnerable en albura y ante humedad persistente",
        "umbral_humedad_critico": 22.0,
        "patogenos_frecuentes": [
            "Pudrición localizada en albura o zonas con filtración crónica",
            "Grietas por secado / tensiones internas y deterioro en uniones"
        ],
        "nota_tecnica": "Mejor comportamiento relativo que maderas blandas sin tratar, pero la humedad sostenida sobre su umbral favorece ataque fúngico y pérdida de sección."
    },
    "Eucalipto / Madera aserrada general": {
        "durabilidad_natural": "Variable según especie y tratamiento",
        "umbral_humedad_critico": 20.0,
        "patogenos_frecuentes": [
            "Pudrición fúngica asociada a humedad retenida",
            "Agrietamiento superficial o fendas por cambios bruscos de humedad"
        ],
        "nota_tecnica": "Verificar si la humedad es superficial o persistente en la masa y si hay concentraciones de humedad en apoyos."
    }
}

CRITICIDAD_ELEMENTO = {
    "Pilar o columna": {
        "factor_riesgo": 1.20,
        "umbral_urgente_pct": 20.0,
        "umbral_intervencion_pct": 8.0,
        "requiere_seccion": True,
        "enfoque_elemento": "Elemento de carga vertical/compresión: pérdida de sección en base, capitel o empalmes compromete estabilidad y apoyo."
    },
    "Viga principal": {
        "factor_riesgo": 1.15,
        "umbral_urgente_pct": 22.0,
        "umbral_intervencion_pct": 9.0,
        "requiere_seccion": True,
        "enfoque_elemento": "Elemento portante a flexión/corte: vigilar bordes traccionados, apoyos y zonas de corte o perforaciones."
    },
    "Entramado de piso / vigueta": {
        "factor_riesgo": 1.05,
        "umbral_urgente_pct": 25.0,
        "umbral_intervencion_pct": 10.0,
        "requiere_seccion": False,
        "enfoque_elemento": "Elemento de entrepiso: evaluar deformaciones, humedad por filtraciones/escurrimientos y continuidad de apoyos."
    },
    "Entramado de cielo": {
        "factor_riesgo": 0.90,
        "umbral_urgente_pct": 30.0,
        "umbral_intervencion_pct": 12.0,
        "requiere_seccion": False,
        "enfoque_elemento": "Elemento de cielo/techumbre secundaria: suele tener menor solicitación de carga viva; revisar cubiertas y encuentros."
    },
    "Tabique / revestimiento": {
        "factor_riesgo": 0.85,
        "umbral_urgente_pct": 35.0,
        "umbral_intervencion_pct": 15.0,
        "requiere_seccion": False,
        "enfoque_elemento": "Elemento de cierre o partición (salvo tabique portante): priorizar control de humedad, sellos y durabilidad."
    }
}

if "ficha_elementos" not in st.session_state:
    st.session_state.ficha_elementos = []
if "ficha_cerrada" not in st.session_state:
    st.session_state.ficha_cerrada = False
if "datos_proyecto" not in st.session_state:
    st.session_state.datos_proyecto = {
        "obra": "Estructura en evaluación (IOCC257)",
        "sector": "General",
        "inspector": "No especificado"
    }

def _acotar_porcentaje(valor):
    try:
        num = float(valor)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(100.0, num))

def generar_orientacion_preliminar_proyecto(elementos):
    if not elementos:
        return {
            "pasos": ["Registrar elementos inspeccionados para generar orientaciones preliminares."],
            "que_mas_revisar": ["Definir sectorización y muestreo representativo del proyecto."]
        }

    urgentes = [e for e in elementos if e["Categoría"].startswith("URGENTE")]
    intervenciones = [e for e in elementos if e["Categoría"].startswith("INTERVENCIÓN")]
    preventivos = [e for e in elementos if e["Categoría"].startswith("ESTÉTICO")]

    humedades_altas = [e for e in elementos if e["Humedad (%)"] >= 20.0]
    sin_especie = [e for e in elementos if e["Especie"] == "No se sabe / Por verificar"]
    pilares_vigas = [e for e in elementos if e["Elemento"] in ["Pilar o columna", "Viga principal"]]
    entramados_cierre = [e for e in elementos if e["Elemento"] in ["Entramado de piso / vigueta", "Entramado de cielo", "Tabique / revestimiento"]]

    pasos = []
    if urgentes:
        cods_u = ", ".join(e["Código"] for e in urgentes)
        pasos.append(
            f"Prioridad 1 (Urgente - {cods_u}): Aislar o acotar zonas afectadas, evaluar apuntalamiento/apeo provisorio "
            "si hay compromiso portante y solicitar revisión estructural/reemplazo antes de mantener cargas en servicio."
        )
    if intervenciones:
        cods_i = ", ".join(e["Código"] for e in intervenciones)
        pasos.append(
            f"Prioridad 2 (Intervención/Refuerzo - {cods_i}): Detener aportes de humedad, medir profundidad real del deterioro "
            "(punzón calibrado, resistógrafo o cala exploratoria) y definir refuerzo o recambio parcial."
        )
    if preventivos:
        cods_p = ", ".join(e["Código"] for e in preventivos)
        pasos.append(
            f"Prioridad 3 (Preventivo/Estético - {cods_p}): Mantener control higrométrico, ventilación y terminaciones protectoras, "
            "programando inspecciones de seguimiento."
        )
    if not pasos:
        pasos.append("Ejecutar verificación de campo de respaldo antes de definir intervenciones.")

    que_mas_revisar = []
    if humedades_altas:
        que_mas_revisar.append(
            "Rutas de humedad en el proyecto: inspeccionar elementos adyacentes, encuentros de cubierta/canales, "
            "filtraciones perimetrales o condensación en zonas poco ventiladas."
        )
    if pilares_vigas:
        que_mas_revisar.append(
            "Apoyos, bases y uniones estructurales: revisar otros pilares o vigas en condiciones similares de exposición, "
            "estado de anclajes/placas metálicas y transmisión de cargas en apoyos."
        )
    if entramados_cierre:
        que_mas_revisar.append(
            "Continuidad en entramados y cerramientos: revisar zonas ocultas de cielos, entrepisos o tabiques cercanos "
            "a baños, cocinas, fachadas expuestas o instalaciones."
        )
    if sin_especie:
        que_mas_revisar.append(
            "Identificación de madera: verificar especie y condición de tratamiento/preservación en piezas catalogadas como "
            "'No se sabe / Por verificar' para ajustar criterios de durabilidad."
        )
    que_mas_revisar.append(
        "Cobertura de muestreo: contrastar estos hallazgos con el plano o levantamiento general del proyecto para "
        "detectar si el problema es puntual o responde a un patrón repetitivo."
    )

    return {
        "pasos": pasos,
        "que_mas_revisar": que_mas_revisar
    }

def evaluar_reglas_ingenieria(especie, elemento, humedad, resistencia, perdida_visual_pct, senales_visuales, seccion_info=None):
    datos_esp = MATRIZ_ESPECIES[especie]
    datos_elem = CRITICIDAD_ELEMENTO[elemento]

    humedad_segura = max(0.0, float(humedad))
    perdida_base_segura = _acotar_porcentaje(perdida_visual_pct)

    umbral_humedad = datos_esp["umbral_humedad_critico"]
    humedad_critica = humedad_segura >= umbral_humedad
    resistencia_baja = "Baja" in resistencia
    resistencia_media = "Media" in resistencia

    zona_critica = bool(senales_visuales.get("dano_en_zona_critica", False))
    signos_deterioro = bool(senales_visuales.get("signos_visibles_deterioro", False))
    contradiccion = bool(senales_visuales.get("contradiccion_con_campo", False))

    ajuste_visual = 0.0
    motivos_ajuste = []

    if especie == "No se sabe / Por verificar":
        motivos_ajuste.append("Especie no identificada: umbral conservador 20.0%")

    if zona_critica and signos_deterioro:
        ajuste_visual += 6.0
        motivos_ajuste.append("+6.0% por daño visible en zona crítica (apoyo, base, unión o nudo)")
    elif zona_critica:
        ajuste_visual += 3.0
        motivos_ajuste.append("+3.0% por proximidad a zona crítica")
    elif signos_deterioro:
        ajuste_visual += 2.0
        motivos_ajuste.append("+2.0% por signos visibles de alteración/humedad en la foto")

    if contradiccion:
        ajuste_visual += 4.0
        motivos_ajuste.append("+4.0% por discrepancia entre foto y lectura/firmeza ingresada")

    base_mas_ajuste = _acotar_porcentaje(perdida_base_segura + ajuste_visual)
    perdida_ponderada = _acotar_porcentaje(base_mas_ajuste * datos_elem["factor_riesgo"])

    if abs(datos_elem["factor_riesgo"] - 1.0) >= 0.05:
        motivos_ajuste.append(f"Factor de elemento ({elemento}): x{datos_elem['factor_riesgo']:.2f}")

    detalle_seccion = None
    if seccion_info and datos_elem["requiere_seccion"]:
        b_mm = max(1.0, float(seccion_info["ancho_mm"]))
        h_mm = max(1.0, float(seccion_info["alto_mm"]))
        area_inicial_cm2 = (b_mm * h_mm) / 100.0
        fraccion_perdida = _acotar_porcentaje(perdida_ponderada) / 100.0
        area_perdida_cm2 = max(0.0, area_inicial_cm2 * fraccion_perdida)
        area_remanente_cm2 = max(0.0, area_inicial_cm2 - area_perdida_cm2)
        detalle_seccion = {
            "texto_dimensiones": f"{b_mm:.0f} × {h_mm:.0f} mm",
            "area_inicial_cm2": area_inicial_cm2,
            "area_perdida_cm2": area_perdida_cm2,
            "area_remanente_cm2": area_remanente_cm2
        }

    umbral_urgente = datos_elem["umbral_urgente_pct"]
    umbral_intervencion = datos_elem["umbral_intervencion_pct"]

    if (
        perdida_ponderada >= umbral_urgente
        or (resistencia_baja and (perdida_ponderada >= umbral_intervencion or zona_critica))
        or (elemento in ["Pilar o columna", "Viga principal"] and zona_critica and signos_deterioro and resistencia_media and perdida_ponderada >= 15.0)
    ):
        categoria = "URGENTE — Cambio / Sustitución Estructural de Pieza"
        nivel_alerta = "error"
        accion_principal = (
            f"Se recomienda intervención urgente en '{elemento}': evaluar reemplazo de la pieza o tramo afectado "
            "(con apeo/apuntalamiento previo si cumple función portante) y verificar capacidad estructural."
        )
    elif (
        perdida_ponderada >= umbral_intervencion
        or resistencia_media
        or (humedad_critica and (perdida_ponderada >= 5.0 or zona_critica or signos_deterioro))
        or contradiccion
    ):
        categoria = "INTERVENCIÓN / REFUERZO — Corrección de Humedad y Verificación Focalizada"
        nivel_alerta = "warning"
        accion_principal = (
            f"Conviene ir más allá de lo estético en '{elemento}': controlar la fuente de humedad, "
            "verificar profundidad real del daño en el punto crítico (punzón calibrado / resistógrafo / anclajes) "
            "y definir refuerzo o recambio parcial."
        )
    else:
        aviso_hum = (
            f" Nota: humedad ({humedad_segura:.1f}%) alcanza o supera el umbral de referencia ({umbral_humedad:.0f}%), "
            "por lo que conviene vigilar cambios de humedad aunque hoy no haya pérdida de sección relevante."
            if humedad_critica else ""
        )
        categoria = "ESTÉTICO / PREVENTIVO — Monitoreo y Control de Humedad"
        nivel_alerta = "info"
        accion_principal = (
            f"En '{elemento}' no se evidencia pérdida de sección relevante ni deterioro crítico asociado. "
            f"Mantener control de humedad/ventilación, terminación protectora y seguimiento periódico.{aviso_hum}"
        )

    return {
        "categoria": categoria,
        "nivel_alerta": nivel_alerta,
        "accion_principal": accion_principal,
        "perdida_ponderada": perdida_ponderada,
        "ajuste_visual": ajuste_visual,
        "motivos_ajuste": motivos_ajuste,
        "umbral_humedad": umbral_humedad,
        "nota_especie": datos_esp["nota_tecnica"],
        "enfoque_elemento": datos_elem["enfoque_elemento"],
        "detalle_seccion": detalle_seccion
    }

def imagen_a_jpeg_bytes(img, max_size=(900, 900), quality=82):
    copia = img.copy()
    if copia.mode in ("RGBA", "P"):
        copia = copia.convert("RGB")
    copia.thumbnail(max_size)
    buf = io.BytesIO()
    copia.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()

def convertir_imagen_base64(img):
    jpeg_bytes = imagen_a_jpeg_bytes(img)
    return base64.b64encode(jpeg_bytes).decode("utf-8")

def analizar_imagen_con_ia(api_key, img, especie, elemento, humedad, resistencia, seccion_info=None):
    b64 = convertir_imagen_base64(img)
    info_esp = MATRIZ_ESPECIES[especie]
    info_elem = CRITICIDAD_ELEMENTO[elemento]
    texto_sec = (
        f"Sección declarada: {seccion_info['ancho_mm']:.0f} x {seccion_info['alto_mm']:.0f} mm."
        if seccion_info and info_elem["requiere_seccion"]
        else "Sin sección específica ingresada (entramado/revestimiento)."
    )

    prompt = f"""
    Eres un asistente técnico de apoyo para diagnóstico patológico en madera (curso IOCC257).
    Analiza la foto del elemento "{elemento}" ({info_elem["enfoque_elemento"]}).
    Datos ingresados: especie = {especie}; humedad = {humedad}%; resistencia al punzón = {resistencia}. {texto_sec}
    Patógenos de referencia para la especie: {", ".join(info_esp["patogenos_frecuentes"])}.

    Responde ÚNICAMENTE en formato JSON válido con estas claves:
    {{
      "perdida_seccion_estimada_pct": <número de 0 a 100 estimando pérdida de sección visible/asociada al daño>,
      "dano_en_zona_critica": <true o false si el daño afecta apoyo, base, unión, nudo, empalme o borde crítico>,
      "signos_visibles_deterioro": <true o false si se observan fibras disgregadas, manchas de humedad, pudrición, fisuras abiertas o corrosión en apoyo>,
      "contradiccion_con_campo": <true o false si lo que se ve en la foto contradice la humedad ingresada o la resistencia declarada>,
      "evidencia_visual": "<descripción concreta de lo observado en la foto, incluyendo ubicación y estado superficial>",
      "coherencia_con_datos": "<cómo se relaciona o contrasta lo visible en la foto con {humedad}% de humedad y '{resistencia}'>",
      "patogeno_probable": "<patógeno o mecanismo más compatible según foto, especie y elemento>",
      "ensayos_recomendados": "<pruebas puntuales recomendadas según lo visto en la imagen>"
    }}
    """

    api_key_limpia = "".join(ch for ch in api_key.strip() if ord(ch) < 128)
    client = openai.OpenAI(api_key=api_key_limpia)
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}
                ]
            }
        ],
        max_tokens=650
    )
    return json.loads(resp.choices[0].message.content)

# ==========================================
# GENERACIÓN DE INFORME PDF CON FOTOS
# ==========================================
def _limpiar_texto_pdf(texto):
    if texto is None:
        return ""
    s = str(texto)
    reemplazos = {
        "—": "-",
        "–": "-",
        "“": '"',
        "”": '"',
        "’": "'",
        "×": "x",
        "•": "-",
    }
    for k, v in reemplazos.items():
        s = s.replace(k, v)
    return s.encode("latin-1", errors="replace").decode("latin-1")

def _escribir_bloque_pdf(pdf, texto, h=4.4, x_fijo=None):
    if x_fijo is not None:
        pdf.set_x(x_fijo)
    else:
        pdf.set_x(pdf.l_margin)
    ancho_disp = pdf.w - pdf.r_margin - pdf.get_x()
    if ancho_disp < 15:
        pdf.ln(h)
        pdf.set_x(pdf.l_margin)
        ancho_disp = pdf.w - pdf.r_margin - pdf.get_x()
    pdf.multi_cell(ancho_disp, h, _limpiar_texto_pdf(texto))

class InformePDF(FPDF):
    def header(self):
        self.set_fill_color(30, 41, 59)
        self.rect(0, 0, 210, 24, "F")
        self.set_text_color(255, 255, 255)
        self.set_font("Helvetica", "B", 13)
        self.set_xy(10, 6)
        self.cell(0, 7, _limpiar_texto_pdf("FICHA DE DIAGNOSTICO PATOLOGICO EN MADERA"), ln=1)
        self.set_font("Helvetica", "", 9)
        self.set_x(10)
        self.cell(0, 5, _limpiar_texto_pdf("Evaluacion Tecnica Estructural - Curso IOCC257"), ln=1)
        self.set_text_color(0, 0, 0)
        self.ln(8)

    def footer(self):
        self.set_y(-13)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            0, 8,
            _limpiar_texto_pdf(f"Pagina {self.page_no()}/{{nb}} - Documento de apoyo tecnico preliminar (requiere verificacion en terreno)"),
            align="C"
        )

def generar_pdf_ficha(elementos, datos_proyecto=None):
    pdf = InformePDF(orientation="P", unit="mm", format="A4")
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    dp = datos_proyecto or {}
    obra = dp.get("obra", "Estructura en evaluacion")
    sector = dp.get("sector", "General")
    inspector = dp.get("inspector", "No especificado")

    fecha_str = datetime.now().strftime("%d-%m-%Y %H:%M")
    urgentes = sum(1 for r in elementos if r["Categoría"].startswith("URGENTE"))
    intervenciones = sum(1 for r in elementos if r["Categoría"].startswith("INTERVENCIÓN"))
    preventivos = sum(1 for r in elementos if r["Categoría"].startswith("ESTÉTICO"))
    orientacion = generar_orientacion_preliminar_proyecto(elementos)

    # 1. Resumen
    pdf.set_font("Helvetica", "B", 11)
    _escribir_bloque_pdf(pdf, "1. Resumen de Inspeccion", h=7)
    pdf.set_font("Helvetica", "", 9.5)
    _escribir_bloque_pdf(pdf, f"Proyecto / Obra: {obra}   |   Sector: {sector}", h=5.5)
    _escribir_bloque_pdf(pdf, f"Inspector: {inspector}   |   Fecha de emision: {fecha_str}", h=5.5)
    _escribir_bloque_pdf(
        pdf,
        f"Total elementos: {len(elementos)}   |   Urgentes: {urgentes}   |   Intervencion / Refuerzo: {intervenciones}   |   Estetico / Preventivo: {preventivos}",
        h=5.5
    )
    pdf.ln(3)

    # 2. Orientación preliminar a nivel de proyecto
    pdf.set_font("Helvetica", "B", 11)
    _escribir_bloque_pdf(pdf, "2. Orientacion Preliminar y Que Mas Revisar (Proyecto en Revision)", h=7)
    pdf.set_font("Helvetica", "B", 9)
    _escribir_bloque_pdf(pdf, "Pasos preliminares sugeridos:", h=5)
    pdf.set_font("Helvetica", "", 8.5)
    for paso in orientacion["pasos"]:
        _escribir_bloque_pdf(pdf, f"- {paso}", h=4.3)

    pdf.ln(1.5)
    pdf.set_font("Helvetica", "B", 9)
    _escribir_bloque_pdf(pdf, "Que mas revisar en el proyecto:", h=5)
    pdf.set_font("Helvetica", "", 8.5)
    for item_rev in orientacion["que_mas_revisar"]:
        _escribir_bloque_pdf(pdf, f"- {item_rev}", h=4.3)
    pdf.ln(3)

    # 3. Cuadro resumen
    pdf.set_font("Helvetica", "B", 11)
    _escribir_bloque_pdf(pdf, "3. Cuadro Resumen de Elementos", h=7)

    anchos = [22, 38, 38, 24, 22, 46]
    headers = ["Codigo", "Elemento", "Especie", "Seccion", "Hum. / Perd.", "Diagnostico"]
    pdf.set_fill_color(226, 232, 240)
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_x(pdf.l_margin)
    for w, h in zip(anchos, headers):
        pdf.cell(w, 7, _limpiar_texto_pdf(h), border=1, fill=True, align="C")
    pdf.ln()

    pdf.set_font("Helvetica", "", 7.5)
    for item in elementos:
        hum_perd = f"{item['Humedad (%)']:.1f}% / {item['Pérdida pond. (%)']:.1f}%"
        cat_corta = item["Categoría"].split("—")[0].strip()
        fila = [
            item["Código"],
            item["Elemento"],
            item["Especie"],
            item["Sección inicial"],
            hum_perd,
            cat_corta
        ]
        lineas_max = max(
            max(1, len(_limpiar_texto_pdf(val)) // max(1, int(w / 2.1)))
            for w, val in zip(anchos, fila)
        )
        alto_fila = max(6.5, lineas_max * 3.8)
        if pdf.get_y() + alto_fila > pdf.page_break_trigger:
            pdf.add_page()
            pdf.set_font("Helvetica", "B", 8)
            pdf.set_fill_color(226, 232, 240)
            pdf.set_x(pdf.l_margin)
            for w, h in zip(anchos, headers):
                pdf.cell(w, 7, _limpiar_texto_pdf(h), border=1, fill=True, align="C")
            pdf.ln()
            pdf.set_font("Helvetica", "", 7.5)

        x_ini = pdf.l_margin
        y_ini = pdf.get_y()
        for w, val in zip(anchos, fila):
            pdf.set_xy(x_ini, y_ini)
            pdf.multi_cell(w, 3.8, _limpiar_texto_pdf(val), border=1)
            x_ini += w
        pdf.set_xy(pdf.l_margin, y_ini + alto_fila)

    pdf.ln(5)

    # 4. Detalle técnico y fotografía de cada elemento
    if pdf.get_y() + 25 > pdf.page_break_trigger:
        pdf.add_page()
    pdf.set_font("Helvetica", "B", 11)
    _escribir_bloque_pdf(pdf, "4. Detalle Tecnico y Registro Fotografico por Elemento", h=7)

    for idx, item in enumerate(elementos, start=1):
        tiene_foto = bool(item.get("foto_jpeg_bytes"))
        alto_estimado = 88 if tiene_foto else 52
        if pdf.get_y() + alto_estimado > pdf.page_break_trigger:
            pdf.add_page()

        pdf.set_fill_color(241, 245, 249)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_x(pdf.l_margin)
        ancho_enc = pdf.w - pdf.l_margin - pdf.r_margin
        pdf.cell(ancho_enc, 6.5, _limpiar_texto_pdf(f"{idx}. [{item['Código']}] {item['Elemento']} ({item['Especie']})"), fill=True, ln=1)

        datos_extra = f"Seccion inicial: {item['Sección inicial']}"
        if item.get("Área inicial (cm²)") is not None:
            datos_extra += f" | Area inicial: {item['Área inicial (cm²)']} cm2 | Area rem. est.: {item['Área remanente est. (cm²)']} cm2"

        if tiene_foto:
            tmp_path = None
            try:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as tmp_file:
                    tmp_file.write(item["foto_jpeg_bytes"])
                    tmp_path = tmp_file.name

                y_bloque = pdf.get_y() + 1.5
                ancho_img = 48.0
                alto_img = 36.0
                if y_bloque + alto_img > pdf.page_break_trigger:
                    pdf.add_page()
                    y_bloque = pdf.get_y() + 1.5

                x_img = pdf.l_margin
                x_txt = x_img + ancho_img + 4.0
                pdf.image(tmp_path, x=x_img, y=y_bloque, w=ancho_img, h=alto_img)

                pdf.set_xy(x_txt, y_bloque)
                pdf.set_font("Helvetica", "", 8.3)
                _escribir_bloque_pdf(pdf, datos_extra, h=4.2, x_fijo=x_txt)
                _escribir_bloque_pdf(
                    pdf,
                    f"Humedad: {item['Humedad (%)']}% | Resistencia: {item['Resistencia']}",
                    h=4.2,
                    x_fijo=x_txt
                )
                _escribir_bloque_pdf(
                    pdf,
                    f"Perdida pond.: {item['Pérdida pond. (%)']}% (Ajuste visual: {item['Ajuste visual (%)']:+.1f}%)",
                    h=4.2,
                    x_fijo=x_txt
                )
                _escribir_bloque_pdf(pdf, f"Clasificacion: {item['Categoría']}", h=4.2, x_fijo=x_txt)

                y_despues_texto = pdf.get_y() + 1.5
                y_despues_foto = y_bloque + alto_img + 2.0
                pdf.set_xy(pdf.l_margin, max(y_despues_texto, y_despues_foto))
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
        else:
            pdf.set_font("Helvetica", "", 8.5)
            _escribir_bloque_pdf(pdf, datos_extra, h=4.4)
            _escribir_bloque_pdf(
                pdf,
                f"Humedad: {item['Humedad (%)']}% | Resistencia: {item['Resistencia']} | Perdida pond.: {item['Pérdida pond. (%)']}% (Ajuste visual: {item['Ajuste visual (%)']:+.1f}%)",
                h=4.4
            )
            _escribir_bloque_pdf(pdf, f"Clasificacion: {item['Categoría']}", h=4.4)

        pdf.set_font("Helvetica", "", 8.5)
        _escribir_bloque_pdf(pdf, f"Trazabilidad: {item['Trazabilidad']}", h=4.4)
        _escribir_bloque_pdf(pdf, f"Patogeno probable: {item['Patógeno probable']}", h=4.4)
        _escribir_bloque_pdf(pdf, f"Evidencia visual: {item['Evidencia visual']}", h=4.4)
        _escribir_bloque_pdf(pdf, f"Cruce visual vs. campo: {item['Cruce visual vs. campo']}", h=4.4)
        _escribir_bloque_pdf(pdf, f"Ensayos recomendados: {item['Ensayos recomendados']}", h=4.4)
        pdf.ln(4)

    salida = pdf.output()
    if isinstance(salida, (bytes, bytearray)):
        return bytes(salida)
    return salida.encode("latin-1")

# ==========================================
# 2. BARRA LATERAL
# ==========================================
st.sidebar.header("⚙️ Configuración y Modo")
modo_operacion = st.sidebar.radio(
    "Modo de diagnóstico:",
    ["Con Visión IA (OpenAI)", "Solo Reglas Locales (Sin API / Offline)"]
)

api_key_input = ""
if modo_operacion == "Con Visión IA (OpenAI)":
    api_key_input = st.sidebar.text_input("OpenAI API Key:", type="password")
    if not api_key_input:
        st.sidebar.info("Ingresa tu API Key para análisis visual o usa 'Solo Reglas Locales'.")

st.sidebar.markdown("---")
st.sidebar.markdown(f"**Elementos en ficha:** {len(st.session_state.ficha_elementos)}")

# ==========================================
# 3. DATOS GENERALES DEL PROYECTO Y ELEMENTO
# ==========================================
st.subheader("0. Datos Generales del Proyecto / Obra")
col_p1, col_p2, col_p3 = st.columns(3)
with col_p1:
    obra_input = st.text_input("Proyecto / Obra", value=st.session_state.datos_proyecto["obra"])
with col_p2:
    sector_input = st.text_input("Sector / Nivel", value=st.session_state.datos_proyecto["sector"])
with col_p3:
    inspector_input = st.text_input("Inspector / Evaluador", value=st.session_state.datos_proyecto["inspector"])

st.session_state.datos_proyecto = {
    "obra": obra_input.strip() or "Estructura en evaluación",
    "sector": sector_input.strip() or "General",
    "inspector": inspector_input.strip() or "No especificado"
}

st.markdown("---")
st.subheader("1. Identificación del Elemento y Parámetros")

codigo_elemento = st.text_input(
    "Identificador / código del elemento (opcional)",
    value=f"ELEM-{len(st.session_state.ficha_elementos) + 1:02d}"
)

col_e1, col_e2 = st.columns(2)
with col_e1:
    especie = st.selectbox("Tipo de madera (especie)", list(MATRIZ_ESPECIES.keys()))
with col_e2:
    elemento = st.selectbox("Elemento estructural evaluado", list(CRITICIDAD_ELEMENTO.keys()))

seccion_info = None
if CRITICIDAD_ELEMENTO[elemento]["requiere_seccion"]:
    st.markdown("**Sección transversal inicial del elemento (solo pilares y vigas):**")
    col_s1, col_s2 = st.columns(2)
    with col_s1:
        ancho_mm = st.number_input("Ancho b (mm)", min_value=20.0, max_value=1000.0, value=150.0, step=5.0)
    with col_s2:
        alto_mm = st.number_input("Alto h (mm)", min_value=20.0, max_value=1000.0, value=150.0, step=5.0)
    seccion_info = {"ancho_mm": ancho_mm, "alto_mm": alto_mm}

col1, col2 = st.columns(2)
with col1:
    humedad = st.slider("Humedad registrada (%)", min_value=8.0, max_value=60.0, value=20.0, step=0.5)
with col2:
    resistencia = st.selectbox(
        "Resistencia al punzonamiento",
        [
            "Alta (Firme / sin penetración)",
            "Media (Ligeramente blanda / fibras algo cedentes)",
            "Baja (Blanda / hundimiento o desgarro fácil)"
        ]
    )

perdida_manual = None
senales_manuales = {
    "dano_en_zona_critica": False,
    "signos_visibles_deterioro": False,
    "contradiccion_con_campo": False
}

if modo_operacion == "Solo Reglas Locales (Sin API / Offline)":
    perdida_manual = st.slider("Pérdida de sección estimada (%)", min_value=0, max_value=100, value=10, step=1)
    senales_manuales["dano_en_zona_critica"] = st.checkbox("Daño en zona crítica (apoyo, base, unión, nudo)")
    senales_manuales["signos_visibles_deterioro"] = st.checkbox("Signos visibles de deterioro/humedad")
    senales_manuales["contradiccion_con_campo"] = st.checkbox("Incoherencia con datos de campo")

st.markdown("---")

# ==========================================
# 4. REGISTRO FOTOGRÁFICO
# ==========================================
st.subheader("2. Registro Fotográfico")
foto_archivo = st.file_uploader("Sube o selecciona una fotografía:", type=["jpg", "jpeg", "png"])

imagen_cargada = None
foto_jpeg_bytes = None
if foto_archivo is not None:
    try:
        bytes_img = foto_archivo.read()
        imagen_cargada = Image.open(io.BytesIO(bytes_img))
        foto_jpeg_bytes = imagen_a_jpeg_bytes(imagen_cargada, max_size=(900, 900), quality=82)
        st.image(foto_jpeg_bytes, caption="Fotografía cargada", width="stretch")
    except Exception as e:
        st.error(f"Error al leer la imagen: {e}")

st.markdown("---")

# ==========================================
# 5. EVALUACIÓN Y AGREGAR A LA FICHA
# ==========================================
if st.button("🔍 Evaluar y Agregar Elemento a la Ficha"):
    if modo_operacion == "Con Visión IA (OpenAI)" and not api_key_input:
        st.error("Ingresa tu OpenAI API Key en la barra lateral o cambia a 'Solo Reglas Locales'.")
    elif modo_operacion == "Con Visión IA (OpenAI)" and imagen_cargada is None:
        st.warning("Sube una fotografía para realizar el análisis visual.")
    else:
        evidencia_visual = "No evaluada visualmente (modo reglas locales)."
        coherencia = "Evaluación basada en parámetros ingresados."
        patogeno_top = MATRIZ_ESPECIES[especie]["patogenos_frecuentes"][0]
        ensayos = "Medición higrométrica en puntos críticos y verificación mecánica/resistográfica según corresponda."

        if modo_operacion == "Con Visión IA (OpenAI)":
            with st.spinner("Analizando imagen y contrastando con matriz técnica..."):
                try:
                    datos_ia = analizar_imagen_con_ia(
                        api_key_input, imagen_cargada, especie, elemento, humedad, resistencia, seccion_info
                    )
                    perdida_base = _acotar_porcentaje(datos_ia.get("perdida_seccion_estimada_pct", 10.0))
                    senales = {
                        "dano_en_zona_critica": datos_ia.get("dano_en_zona_critica", False),
                        "signos_visibles_deterioro": datos_ia.get("signos_visibles_deterioro", False),
                        "contradiccion_con_campo": datos_ia.get("contradiccion_con_campo", False),
                    }
                    evidencia_visual = datos_ia.get("evidencia_visual", evidencia_visual)
                    coherencia = datos_ia.get("coherencia_con_datos", coherencia)
                    patogeno_top = datos_ia.get("patogeno_probable", patogeno_top)
                    ensayos = datos_ia.get("ensayos_recomendados", ensayos)
                except Exception as e:
                    st.error(f"Error al consultar la API: {e}")
                    st.stop()
        else:
            perdida_base = _acotar_porcentaje(perdida_manual)
            senales = senales_manuales

        dictamen = evaluar_reglas_ingenieria(
            especie, elemento, humedad, resistencia, perdida_base, senales, seccion_info
        )

        registro = {
            "Código": codigo_elemento.strip() or f"ELEM-{len(st.session_state.ficha_elementos) + 1:02d}",
            "Elemento": elemento,
            "Especie": especie,
            "Sección inicial": dictamen["detalle_seccion"]["texto_dimensiones"] if dictamen["detalle_seccion"] else "No aplica",
            "Área inicial (cm²)": round(dictamen["detalle_seccion"]["area_inicial_cm2"], 1) if dictamen["detalle_seccion"] else None,
            "Área remanente est. (cm²)": round(dictamen["detalle_seccion"]["area_remanente_cm2"], 1) if dictamen["detalle_seccion"] else None,
            "Humedad (%)": humedad,
            "Resistencia": resistencia,
            "Pérdida pond. (%)": round(dictamen["perdida_ponderada"], 1),
            "Ajuste visual (%)": round(dictamen["ajuste_visual"], 1),
            "Categoría": dictamen["categoria"],
            "Patógeno probable": patogeno_top,
            "Evidencia visual": evidencia_visual,
            "Cruce visual vs. campo": coherencia,
            "Ensayos recomendados": ensayos,
            "Trazabilidad": " | ".join(dictamen["motivos_ajuste"]) if dictamen["motivos_ajuste"] else "Sin ajustes adicionales",
            "foto_jpeg_bytes": foto_jpeg_bytes
        }

        st.session_state.ficha_elementos.append(registro)
        st.session_state.ficha_cerrada = False
        st.success(f"Elemento '{registro['Código']}' agregado a la ficha.")

        st.subheader("📋 Último Elemento Evaluado")
        if dictamen["nivel_alerta"] == "error":
            st.error(f"**{dictamen['categoria']}**")
        elif dictamen["nivel_alerta"] == "warning":
            st.warning(f"**{dictamen['categoria']}**")
        else:
            st.info(f"**{dictamen['categoria']}**")

        c1, c2, c3 = st.columns(3)
        c1.metric("Pérdida ponderada", f"{dictamen['perdida_ponderada']:.1f}%", delta=f"{dictamen['ajuste_visual']:+.1f}% visual")
        c2.metric("Humedad registrada", f"{humedad:.1f}%")
        c3.metric("Umbral especie", f"{dictamen['umbral_humedad']:.0f}%")

        if dictamen["detalle_seccion"]:
            ds = dictamen["detalle_seccion"]
            s1, s2, s3 = st.columns(3)
            s1.metric("Sección inicial", ds["texto_dimensiones"])
            s2.metric("Área inicial", f"{ds['area_inicial_cm2']:.1f} cm²")
            s3.metric("Área remanente est.", f"{ds['area_remanente_cm2']:.1f} cm²", delta=f"-{ds['area_perdida_cm2']:.1f} cm²")

        st.markdown(f"**Trazabilidad:** {registro['Trazabilidad']}")
        st.markdown(f"**Dictamen de acción:** {dictamen['accion_principal']}")
        st.markdown(f"**Criterio del elemento:** {dictamen['enfoque_elemento']}")
        st.markdown(f"**Criterio de especie:** {dictamen['nota_especie']}")
        st.markdown(f"**Patógeno / mecanismo principal:** {patogeno_top}")
        st.markdown(f"**Evidencia visual:** {evidencia_visual}")
        st.markdown(f"**Cruce visual vs. datos de campo:** {coherencia}")
        st.markdown(f"**Ensayos complementarios sugeridos:** {ensayos}")

# ==========================================
# 6. FICHA ACUMULADA Y CIERRE POR EL USUARIO
# ==========================================
st.markdown("---")
st.subheader("🗂️ Ficha de Inspección")

if not st.session_state.ficha_elementos:
    st.info("Aún no has agregado elementos a la ficha. Evalúa un elemento arriba para comenzar.")
else:
    df_ficha = pd.DataFrame(st.session_state.ficha_elementos)
    st.dataframe(
        df_ficha[["Código", "Elemento", "Especie", "Sección inicial", "Humedad (%)", "Pérdida pond. (%)", "Categoría"]],
        use_container_width=True
    )

    col_f1, col_f2, col_f3 = st.columns(3)
    with col_f1:
        if st.button("✅ Finalizar ficha de inspección"):
            st.session_state.ficha_cerrada = True
    with col_f2:
        if st.button("↩️ Quitar último elemento"):
            st.session_state.ficha_elementos.pop()
            st.session_state.ficha_cerrada = False
            st.rerun()
    with col_f3:
        if st.button("🗑️ Vaciar ficha"):
            st.session_state.ficha_elementos = []
            st.session_state.ficha_cerrada = False
            st.rerun()

    if st.session_state.ficha_cerrada:
        dp = st.session_state.datos_proyecto
        st.success("Ficha finalizada por el usuario. Resumen consolidado y orientación preliminar listos:")
        st.caption(f"Proyecto/Obra: **{dp['obra']}** | Sector: **{dp['sector']}** | Inspector: **{dp['inspector']}**")

        urgentes = sum(1 for r in st.session_state.ficha_elementos if r["Categoría"].startswith("URGENTE"))
        intervenciones = sum(1 for r in st.session_state.ficha_elementos if r["Categoría"].startswith("INTERVENCIÓN"))
        preventivos = sum(1 for r in st.session_state.ficha_elementos if r["Categoría"].startswith("ESTÉTICO"))
        orientacion = generar_orientacion_preliminar_proyecto(st.session_state.ficha_elementos)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total elementos", len(st.session_state.ficha_elementos))
        m2.metric("Urgentes", urgentes)
        m3.metric("Intervención", intervenciones)
        m4.metric("Estético / Prev.", preventivos)

        st.markdown("### 🧭 Orientación Preliminar del Proyecto (Pasos y Qué Más Revisar)")
        st.caption("Orientación inicial automática basada en los elementos registrados; sujeta a verificación en terreno y criterio profesional.")

        st.markdown("**Pasos preliminares sugeridos:**")
        for p in orientacion["pasos"]:
            st.markdown(f"- {p}")

        st.markdown("**Qué más revisar en el proyecto:**")
        for q in orientacion["que_mas_revisar"]:
            st.markdown(f"- {q}")

        lineas_reporte = [
            "FICHA DE DIAGNÓSTICO PATOLÓGICO EN MADERA — IOCC257",
            f"Proyecto / Obra: {dp['obra']} | Sector: {dp['sector']} | Inspector: {dp['inspector']}",
            f"Total de elementos evaluados: {len(st.session_state.ficha_elementos)}",
            f"Urgentes: {urgentes} | Intervención: {intervenciones} | Estético/Preventivo: {preventivos}",
            "-" * 60,
            "ORIENTACIÓN PRELIMINAR DEL PROYECTO (PASOS A SEGUIR):",
        ] + [f"  * {p}" for p in orientacion["pasos"]] + [
            "QUÉ MÁS REVISAR EN EL PROYECTO:",
        ] + [f"  * {q}" for q in orientacion["que_mas_revisar"]] + [
            "-" * 60
        ]
        for idx, item in enumerate(st.session_state.ficha_elementos, start=1):
            lineas_reporte.extend([
                f"{idx}. [{item['Código']}] {item['Elemento']} — Especie: {item['Especie']}",
                f"   Sección inicial: {item['Sección inicial']} | Humedad: {item['Humedad (%)']}% | Pérdida pond.: {item['Pérdida pond. (%)']}%",
                f"   Clasificación: {item['Categoría']}",
                f"   Trazabilidad: {item['Trazabilidad']}",
                f"   Patógeno probable: {item['Patógeno probable']}",
                f"   Evidencia visual: {item['Evidencia visual']}",
                f"   Cruce visual vs. campo: {item['Cruce visual vs. campo']}",
                f"   Ensayos recomendados: {item['Ensayos recomendados']}",
                "-" * 60
            ])

        texto_reporte = "\n".join(lineas_reporte)
        pdf_bytes = generar_pdf_ficha(st.session_state.ficha_elementos, dp)

        col_d1, col_d2 = st.columns(2)
        with col_d1:
            st.download_button(
                label="📄 Descargar Informe (.pdf)",
                data=pdf_bytes,
                file_name="ficha_diagnostico_madera_iocc257.pdf",
                mime="application/pdf"
            )
        with col_d2:
            st.download_button(
                label="📥 Descargar Ficha (.txt)",
                data=texto_reporte.encode("utf-8"),
                file_name="ficha_diagnostico_madera_iocc257.txt",
                mime="text/plain"
            )