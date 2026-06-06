"""
Vapi API integration service

IMPORTANT: The voice agent ONLY collects information.
It NEVER provides medical advice to patients.
"""
import json
import logging
import httpx
from typing import Any, Dict

from app.config import settings

logger = logging.getLogger(__name__)
from app.agents.voice_agent import VoiceAgentPromptBuilder


def _format_vapi_call_error(status_code: int, body: str) -> str:
    """Turn raw Vapi error bodies into actionable messages where we recognize them."""
    msg = body
    try:
        data = json.loads(body)
        if isinstance(data, dict) and data.get("message"):
            msg = str(data["message"])
    except (json.JSONDecodeError, TypeError):
        pass

    if status_code == 400 and (
        "daily outbound" in msg.lower()
        or "import your own twilio" in msg.lower()
    ):
        return (
            f"Vapi API error: {status_code} — {msg} "
            "To remove the daily cap: Vapi Dashboard → Integrations / Twilio → connect your Twilio account → "
            "Phone Numbers → import (or buy via Twilio) a number → copy that phone number's **ID** into "
            "`VAPI_PHONE_NUMBER_ID` in `backend/.env`, then restart the API. "
            "Alternatively wait for Vapi's daily limit to reset on the current number."
        )

    return f"Vapi API error: {status_code} - {body}"


class VapiService:
    """
    Service for interacting with Vapi voice AI API.
    
    IMPORTANT: The voice agent ONLY collects information.
    It NEVER provides medical advice to patients.

    Reads `VAPI_*` from `settings` on each request (no cached phone number id).
    """
    
    BASE_URL = "https://api.vapi.ai"

    @staticmethod
    def _effective_speech_language(patient_language: str) -> str:
        """Transcriber + prompt locale: default English; `auto` follows patient profile."""
        cfg = (settings.VAPI_CALL_LANGUAGE or "en").strip().lower()
        if cfg == "auto":
            pl = (patient_language or "en").strip().lower()
            return pl[:8] if pl else "en"
        return (cfg or "en")[:8]

    async def create_call(
        self,
        phone_number: str,
        patient_name: str,
        doctor_name: str,
        context: str,
        medication_profile_block: str,
        relevant_history: str = "",
        language: str = "en",
    ) -> Dict[str, Any]:
        """
        Initiate an outbound call to a patient.

        Args:
            medication_profile_block: Pre-formatted chart meds (from profile), injected
                into the prompt so the agent does not re-survey the full med list on the call.
        """
        phone_number_id = (settings.VAPI_PHONE_NUMBER_ID or "").strip()
        assistant_id = (settings.VAPI_ASSISTANT_ID or "").strip()
        api_key = (settings.VAPI_API_KEY or "").strip()

        if not api_key:
            raise ValueError("VAPI_API_KEY is unset in backend/.env")

        if not phone_number_id:
            raise ValueError(
                "VAPI_PHONE_NUMBER_ID is unset. Add a phone number in the Vapi dashboard, "
                "copy its id into backend/.env, and restart the API. For outbound scale beyond "
                "Vapi-managed daily limits, import a Twilio-backed number and use that id."
            )

        speech_lang = self._effective_speech_language(language)
        if (settings.VAPI_CALL_LANGUAGE or "").strip().lower() != "auto":
            logger.info("Vapi call speech language=%s (VAPI_CALL_LANGUAGE; patient chart was %s)", speech_lang, language)
        system_prompt = VoiceAgentPromptBuilder.build_prompt(
            doctor_name=doctor_name,
            patient_name=patient_name,
            context=context,
            medication_profile_block=medication_profile_block,
            relevant_history=relevant_history,
            language=speech_lang,
        )
        
        first_message = VoiceAgentPromptBuilder.build_first_message(
            patient_name=patient_name,
            doctor_name=doctor_name
        )

        end_call_message = (
            "Thank you for your time. Take care and Dr. "
            + doctor_name.replace("Dr. ", "")
            + " will follow up with you soon. Goodbye!"
        )

        base = (settings.PUBLIC_BASE_URL or "").strip().rstrip("/")
        if not base:
            logger.warning(
                "PUBLIC_BASE_URL is unset — set it to your ngrok/tunnel URL so Vapi can "
                "POST status-update and end-of-call-report to /api/webhooks/vapi. "
                "Otherwise use dashboard call-status polling. See config.py."
            )

        server: Dict[str, Any] | None = None
        if base:
            server = {"url": f"{base}/api/webhooks/vapi"}
            if settings.WEBHOOK_SECRET:
                server["secret"] = settings.WEBHOOK_SECRET

        if assistant_id:
            # Dashboard assistant for voice; overrides for this call only.
            # Vapi rejects partial nested objects: `model` must include `provider` (and
            # typically `model`), and `transcriber` must include `provider` — not just
            # `language` or `messages` alone.
            overrides: Dict[str, Any] = {
                "model": {
                    "provider": "openai",
                    "model": "gpt-4o-mini",
                    "messages": [
                        {
                            "role": "system",
                            "content": system_prompt,
                        }
                    ],
                },
                "firstMessage": first_message,
                "endCallMessage": end_call_message,
                "transcriber": {
                    "provider": "deepgram",
                    "model": "nova-2",
                    "language": speech_lang,
                },
                "maxDurationSeconds": 300,
                "silenceTimeoutSeconds": 30,
            }
            if server:
                overrides["server"] = server

            call_payload = {
                "assistantId": assistant_id,
                "phoneNumberId": phone_number_id,
                "customer": {"number": phone_number},
                "assistantOverrides": overrides,
            }
            logger.info(
                "Vapi outbound call using dashboard assistantId=%s (voice/model from Vapi)",
                assistant_id,
            )
        else:
            # No assistant id: full transient assistant (fixed voice — dashboard changes ignored).
            assistant_cfg: Dict[str, Any] = {
                "model": {
                    "provider": "openai",
                    "model": "gpt-4o-mini",
                    "messages": [
                        {
                            "role": "system",
                            "content": system_prompt,
                        }
                    ],
                },
                "voice": {
                    "provider": "11labs",
                    "voiceId": "21m00Tcm4TlvDq8ikWAM",
                },
                "firstMessage": first_message,
                "endCallMessage": end_call_message,
                "transcriber": {
                    "provider": "deepgram",
                    "model": "nova-2",
                    "language": speech_lang,
                },
                "maxDurationSeconds": 300,
                "silenceTimeoutSeconds": 30,
            }
            if server:
                assistant_cfg["server"] = server

            call_payload = {
                "phoneNumberId": phone_number_id,
                "customer": {"number": phone_number},
                "assistant": assistant_cfg,
            }
            logger.warning(
                "VAPI_ASSISTANT_ID is unset — using transient assistant with built-in voice; "
                "set VAPI_ASSISTANT_ID in .env to use your Vapi dashboard assistant (incl. voice)."
            )
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.BASE_URL}/call",
                json=call_payload,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json"
                },
                timeout=30.0
            )
            
            if response.status_code != 201 and response.status_code != 200:
                raise Exception(_format_vapi_call_error(response.status_code, response.text))
            
            return response.json()
    
    async def get_call(self, call_id: str) -> Dict[str, Any]:
        """Get call details and status from Vapi"""
        api_key = (settings.VAPI_API_KEY or "").strip()
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.BASE_URL}/call/{call_id}",
                headers={
                    "Authorization": f"Bearer {api_key}"
                },
                timeout=30.0
            )
            
            if response.status_code != 200:
                raise Exception(f"Vapi API error: {response.status_code}")
            
            return response.json()
    
    async def end_call(self, call_id: str) -> Dict[str, Any]:
        """End an ongoing call"""
        api_key = (settings.VAPI_API_KEY or "").strip()
        async with httpx.AsyncClient() as client:
            response = await client.delete(
                f"{self.BASE_URL}/call/{call_id}",
                headers={
                    "Authorization": f"Bearer {api_key}"
                },
                timeout=30.0
            )
            
            return response.json() if response.status_code == 200 else {"status": "ended"}


# Singleton instance
vapi_service = VapiService()
