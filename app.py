import os
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from flask import Flask, request, jsonify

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

def preguntar_gemini(texto):
    api_key = os.environ.get("GEMINI_API_KEY", "")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent?key={api_key}"
    fecha_actual = obtener_fecha_hora_actual()

    payload = {
        "systemInstruction": {
            "parts": [
                {
                    "text": (
                        "Eres Chati, un asistente de voz en un altavoz inteligente Echo Spot. "
                        "Responde de forma breve, natural y clara para leer en voz alta, sin markdown ni símbolos raros. "
                        f"La fecha y hora actual es: {fecha_actual}."
                    )
                }
            ]
        },
        "contents": [
            {
                "parts": [
                    {"text": texto}
                ]
            }
        ],
        "tools": [
            {"google_search": {}}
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
