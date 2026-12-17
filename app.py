import os
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from flask import Flask, request, jsonify

try:
    from ddgs import DDGS
except Exception:
    DDGS = None

app = Flask(__name__)


def obtener_fecha_hora_actual():
    try:
        ahora = datetime.now(ZoneInfo("Europe/Madrid"))
    except Exception:
        ahora = datetime.now()

    dias = [
        "lunes", "martes", "miércoles", "jueves",
        "viernes", "sábado", "domingo"
    ]
    meses = [
        "enero", "febrero", "marzo", "abril", "mayo", "junio",
        "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"
    ]
    dia_semana = dias[ahora.weekday()]
    nombre_mes = meses[ahora.month - 1]
    return f"{dia_semana}, {ahora.day} de {nombre_mes} de {ahora.year}, {ahora.strftime('%H:%M')}"


def buscar_en_duckduckgo(consulta, max_resultados=4):
    if DDGS is None:
        return ""
    try:
        resultados = []
        with DDGS() as ddgs:
            for r in ddgs.text(consulta, max_results=max_resultados):
                titulo = (r.get("title") or "").strip()
                resumen = (r.get("body") or "").strip()
                if titulo or resumen:
                    resultados.append(f"- {titulo}: {resumen}")
        return "\n".join(resultados)
    except Exception as e:
        print("ERROR DUCKDUCKGO:", e, flush=True)
        return ""


def preguntar_gemini(texto):
    api_key = os.environ.get("GEMINI_API_KEY", "")
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-3.5-flash-lite:generateContent?key={api_key}"
    )
    fecha_actual = obtener_fecha_hora_actual()
    contexto_web = buscar_en_duckduckgo(texto, max_resultados=4)

    instruccion = (
        "Eres Chati, un asistente de voz en un altavoz inteligente Echo Spot. "
        "Responde de forma breve, natural y clara para leer en voz alta, sin markdown, asteriscos ni símbolos raros. "
        f"La fecha y hora actual es: {fecha_actual}. "
        "Si se proporcionan resultados de búsqueda web, úsalos para dar información actualizada y precisa."
    )

    if contexto_web:
        contenido_usuario = (
            f"Pregunta del usuario: {texto}\n\n"
            f"Resultados recientes de búsqueda en internet:\n{contexto_web}"
        )
    else:
        contenido_usuario = texto

    payload = {
        "systemInstruction": {
            "parts": [{"text": instruccion}]
        },
        "contents": [
            {
                "parts": [{"text": contenido_usuario}]
            }
        ]
    }

    try:
        resp = requests.post(url, json=payload, timeout=25)
        data = resp.json()
    except Exception as e:
        print("ERROR PETICION GEMINI:", e, flush=True)
        return "No he podido conectar con Gemini ahora mismo."

    candidatos = data.get("candidates", [])
    if not candidatos:
        print("ERROR GEMINI:", resp.status_code, data, flush=True)
        return "No he podido obtener respuesta de Gemini ahora mismo."

    partes = candidatos[0].get("content", {}).get("parts", [])
    textos = [p.get("text", "") for p in partes if "text" in p]
    return " ".join(textos).strip() or "No he recibido texto de respuesta."


def respuesta_alexa(texto, terminar_sesion=False):
    respuesta = {
        "outputSpeech": {
            "type": "PlainText",
            "text": texto
        },
        "shouldEndSession": terminar_sesion
    }
    if not terminar_sesion:
        respuesta["reprompt"] = {
            "outputSpeech": {
                "type": "PlainText",
                "text": "¿Qué más quieres preguntar?"
            }
        }
    return jsonify({
        "version": "1.0",
        "response": respuesta
    })


@app.route("/", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        return "Servicio Chati activo", 200

    datos = request.get_json(silent=True) or {}
    peticion = datos.get("request", {})
    tipo = peticion.get("type", "")

    if tipo == "LaunchRequest":
        return respuesta_alexa("Hola, soy Chati. ¿Qué quieres preguntar?", terminar_sesion=False)

    if tipo == "IntentRequest":
        intent = peticion.get("intent", {})
        if intent.get("name") == "PreguntaIntent":
            slots = intent.get("slots", {})
            consulta = (slots.get("consulta", {}) or {}).get("value", "")
            if not consulta:
                return respuesta_alexa("No te he entendido bien la pregunta. Repítela, por favor.", terminar_sesion=False)
            respuesta = preguntar_gemini(consulta)
            return respuesta_alexa(respuesta, terminar_sesion=False)

    return respuesta_alexa("Hasta luego.", terminar_sesion=True)
