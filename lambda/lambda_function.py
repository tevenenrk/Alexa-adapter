"""Skill Alexy: dyktujesz notatkę na zegarku, Gemini ją porządkuje, trafia do Google Keep.

Punkt wejścia dla AWS Lambda / skilla "Alexa-hosted": ``lambda_function.lambda_handler``.
Ten sam ``skill`` jest używany przez ``server.py`` (własny serwer HTTPS).

Uwaga: Alexa nie obsługuje języka polskiego, więc skill działa w en-US –
komunikaty głosowe są po angielsku. Dyktowany tekst Gemini może przetłumaczyć
na polski (ustawienie ``note_language``).
"""

from __future__ import annotations

import logging
import threading
from typing import Optional

from ask_sdk_core.dispatch_components import AbstractExceptionHandler, AbstractRequestHandler
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_core.skill_builder import SkillBuilder
from ask_sdk_core.utils import get_user_id, is_intent_name, is_request_type
from ask_sdk_model import Response
from ask_sdk_model.dialog import ElicitSlotDirective
from ask_sdk_model.ui import SimpleCard

from config import Config
from note_pipeline import NotePipeline

logging.getLogger().setLevel(logging.INFO)
log = logging.getLogger(__name__)

SKILL_TITLE = "Keep Notes"
NOTE_SLOT = "note"

CONFIG = Config.load()
_pipeline: Optional[NotePipeline] = None


def get_pipeline() -> NotePipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = NotePipeline(CONFIG)
    return _pipeline


def _user_allowed(handler_input: HandlerInput) -> bool:
    if not CONFIG.allowed_user_ids:
        return True
    user_id = get_user_id(handler_input)
    if user_id in CONFIG.allowed_user_ids:
        return True
    log.warning("Odrzucono nieznanego użytkownika: %s", user_id)
    return False


def _speak(handler_input: HandlerInput, text: str, card: Optional[str] = None,
           title: str = SKILL_TITLE) -> Response:
    rb = handler_input.response_builder.speak(text).set_should_end_session(True)
    if card:
        rb.set_card(SimpleCard(title, card))
    return rb.response


def _for_speech(text: str) -> str:
    return text.replace("&", " and ").replace("<", " ").replace(">", " ")


class LaunchRequestHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return is_request_type("LaunchRequest")(handler_input)

    def handle(self, handler_input):
        speech = "What should I note? Say, for example: note buy milk."
        return (handler_input.response_builder
                .speak(speech).ask("Say: note, and then your note.").response)


class CreateNoteIntentHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return is_intent_name("CreateNoteIntent")(handler_input)

    def handle(self, handler_input):
        log.info("CreateNoteIntent od użytkownika %s", get_user_id(handler_input))
        if not _user_allowed(handler_input):
            return _speak(handler_input, "Sorry, this skill is private.")

        intent = handler_input.request_envelope.request.intent
        slot = (intent.slots or {}).get(NOTE_SLOT)
        text = ((slot.value if slot else None) or "").strip()
        if not text:
            return (handler_input.response_builder
                    .speak("What should I note?")
                    .ask("Tell me your note.")
                    .add_directive(ElicitSlotDirective(slot_to_elicit=NOTE_SLOT,
                                                       updated_intent=intent))
                    .response)

        missing = CONFIG.missing()
        if missing:
            log.error("Brak konfiguracji: %s", ", ".join(missing))
            return _speak(handler_input,
                          "The note adapter is not configured yet. Check the skill settings.",
                          card="Brak ustawień: " + ", ".join(missing) + "\n\n" + text)

        if CONFIG.async_mode:
            # Własny serwer: odpowiadamy od razu, notatka powstaje w tle.
            threading.Thread(target=_create_in_background, args=(text,), daemon=True).start()
            return _speak(handler_input, "Got it. Saving your note.", card=text)

        try:
            result = get_pipeline().create_note(text)
        except Exception:
            log.exception("Nie udało się zapisać notatki")
            return _speak(handler_input,
                          "Sorry, I couldn't save the note to Google Keep.",
                          card="Nie zapisano notatki:\n" + text)

        note = result.note
        body = "\n".join("• " + i for i in note.items) if note.is_list else note.text
        return _speak(handler_input, "Saved: " + _for_speech(note.title) + ".",
                      card=body, title=note.title)


def _create_in_background(text: str) -> None:
    try:
        get_pipeline().create_note(text)
    except Exception:
        log.exception("Nie udało się zapisać notatki (tryb w tle): %r", text)


class HelpIntentHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return is_intent_name("AMAZON.HelpIntent")(handler_input)

    def handle(self, handler_input):
        speech = ("Say: note, followed by what you want to remember. "
                  "I'll tidy it up with Gemini and save it in Google Keep. What should I note?")
        return handler_input.response_builder.speak(speech).ask("What should I note?").response


class CancelOrStopIntentHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return (is_intent_name("AMAZON.CancelIntent")(handler_input)
                or is_intent_name("AMAZON.StopIntent")(handler_input))

    def handle(self, handler_input):
        return _speak(handler_input, "Okay.")


class FallbackIntentHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return is_intent_name("AMAZON.FallbackIntent")(handler_input)

    def handle(self, handler_input):
        speech = "Start with the word note. For example: note call mom tomorrow."
        return handler_input.response_builder.speak(speech).ask(speech).response


class SessionEndedRequestHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return is_request_type("SessionEndedRequest")(handler_input)

    def handle(self, handler_input):
        return handler_input.response_builder.response


class CatchAllExceptionHandler(AbstractExceptionHandler):
    def can_handle(self, handler_input, exception):
        return True

    def handle(self, handler_input, exception):
        log.error("Nieobsłużony błąd", exc_info=exception)
        return _speak(handler_input, "Sorry, something went wrong.")


sb = SkillBuilder()
if CONFIG.alexa_skill_id:
    sb.skill_id = CONFIG.alexa_skill_id  # odrzuca żądania z innych skilli
sb.add_request_handler(LaunchRequestHandler())
sb.add_request_handler(CreateNoteIntentHandler())
sb.add_request_handler(HelpIntentHandler())
sb.add_request_handler(CancelOrStopIntentHandler())
sb.add_request_handler(FallbackIntentHandler())
sb.add_request_handler(SessionEndedRequestHandler())
sb.add_exception_handler(CatchAllExceptionHandler())

lambda_handler = sb.lambda_handler()
