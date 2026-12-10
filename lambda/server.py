"""Opcjonalnie: adapter jako własny serwer HTTPS (zamiast AWS Lambda / Alexa-hosted).

Uruchomienie:  python server.py   (nasłuchuje na 0.0.0.0:$PORT, domyślnie 8080)
Endpoint dla Alexy:  https://twoja-domena/alexa

Alexa wymaga HTTPS z poprawnym certyfikatem – np. Cloudflare Tunnel, Caddy albo nginx.
Każde żądanie jest sprawdzane (podpis Amazona), więc nikt obcy nie doda Ci notatek.
Na serwerze ustaw ASYNC_MODE=true: Alexa dostaje odpowiedź od razu, a notatka
powstaje w tle, więc nie grozi limit 8 sekund.
"""

from __future__ import annotations

import json
import logging
import os

from ask_sdk_core.serialize import DefaultSerializer
from ask_sdk_model import RequestEnvelope
from flask import Flask, Response, request

from alexa_verifier import AlexaRequestVerifier, VerificationError
from lambda_function import CONFIG, sb

log = logging.getLogger(__name__)

app = Flask(__name__)
skill = sb.create()
serializer = DefaultSerializer()
verifier = AlexaRequestVerifier()
# Tylko do testów lokalnych (np. curl). NIGDY nie włączaj na publicznym serwerze.
SKIP_VERIFY = os.environ.get("SKIP_ALEXA_VERIFICATION", "").lower() == "true"


@app.post("/alexa")
def alexa():
    body = request.get_data()
    try:
        payload = json.loads(body)
        if not SKIP_VERIFY:
            verifier.verify(request.headers, body, payload.get("request", {}).get("timestamp"))
    except (VerificationError, ValueError) as exc:
        log.warning("Odrzucono żądanie: %s", exc)
        return Response("Bad request", status=400)

    envelope = serializer.deserialize(payload=body.decode("utf-8"), obj_type=RequestEnvelope)
    response = skill.invoke(request_envelope=envelope, context=None)
    return app.response_class(json.dumps(serializer.serialize(response)),
                              mimetype="application/json")


@app.get("/health")
def health():
    return {"ok": True, "missing_config": CONFIG.missing()}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
