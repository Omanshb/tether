"""
Triage service using Fireworks.ai for call analysis.

IMPORTANT: This service analyzes calls FOR THE DOCTOR.
It NEVER provides medical advice to patients.
All outputs go to the doctor's dashboard.
"""
import httpx
import json
import re
from typing import Dict, Any, List, Optional

from app.config import settings


def _patient_text_for_lexicons(transcript: str) -> str:
    """
    Text spoken by the patient/caller only (lowercased).

    Assistant lines often contain words like \"can't\" (e.g. scheduling disclaimers)
    that must not drive sentiment or keyword rules.
    """
    if not transcript or not transcript.strip():
        return ""
    chunks: list[str] = []
    for raw in transcript.splitlines():
        line = raw.strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith("assistant:"):
            continue
        if low.startswith("patient:"):
            chunks.append(line.split(":", 1)[1].strip())
        elif low.startswith("user:"):
            chunks.append(line.split(":", 1)[1].strip())
    joined = " ".join(chunks).lower().strip()
    if joined:
        return joined
    # No role prefixes (unexpected format) — fall back to full transcript
    return transcript.lower()


class TriageService:
    """
    Analyzes call transcripts and determines urgency FOR DOCTOR REVIEW.
    
    This service:
    - Extracts structured data from transcripts
    - Generates call summaries
    - NEVER communicates with patients
    - NEVER provides medical advice
    """
    
    BASE_URL = "https://api.fireworks.ai/inference/v1"
    
    def __init__(self):
        self.api_key = settings.FIREWORKS_API_KEY
        self.model = settings.FIREWORKS_MODEL
    
    async def analyze_transcript(
        self,
        transcript: str,
        patient_context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Analyze a call transcript and extract structured data.
        
        Returns:
            {
                "extracted_data": {...},
                "summary": str
            }
        """
        if not transcript or len(transcript.strip()) < 10:
            return {
                "extracted_data": {},
                "summary": "Call had minimal or no transcript content."
            }
        
        # Try LLM extraction first, fall back to rule-based if it fails
        extracted_data = await self._extract_with_llm(transcript, patient_context)
        
        if not extracted_data:
            extracted_data = self._extract_with_rules(transcript, patient_context)
        else:
            extracted_data = self._reconcile_sentiment_with_pain(extracted_data)
        
        # Generate summary
        summary = await self._generate_summary(transcript, patient_context, extracted_data)
        
        return {
            "extracted_data": extracted_data,
            "summary": summary
        }
    
    async def _extract_with_llm(
        self,
        transcript: str,
        patient_context: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Extract structured data using Fireworks LLM"""
        
        extraction_prompt = f"""You are a medical data extraction assistant. Analyze this patient check-in call transcript and extract structured information.

PATIENT CONTEXT:
- Name: {patient_context.get('name', 'Unknown')}
- Known Conditions: {', '.join(patient_context.get('conditions', [])) or 'None listed'}
- Current Medications: {', '.join(patient_context.get('medications', [])) or 'None listed'}

TRANSCRIPT:
{transcript[:4000]}

INSTRUCTIONS:
Extract the following information from the transcript. Be precise and only include information explicitly stated or clearly implied.

Return a JSON object with these exact fields:
{{
    "pain_level": <integer 1-10 if mentioned, null if not discussed>,
    "sentiment": "<positive|neutral|concerned|distressed> — classify from the **patient/caller's** words and tone only. Ignore the assistant's scripted lines (e.g. \"I can't book appointments\" is not patient distress). If the patient clearly reports pain at 0 or 1 out of 10 and no emotional crisis language, use positive or neutral, not distressed.",
    "medication_adherence": "<taking_as_prescribed|missing_doses|stopped|not_discussed>",
    "side_effects": ["list any side effects the patient mentions experiencing"],
    "new_symptoms": ["list any new symptoms or complaints not related to known conditions"],
    "patient_questions": ["list any questions the patient asked that need doctor follow-up"],
    "appointment_requested": <true ONLY if the patient explicitly asks the practice to book, reschedule, or cancel an in-person/telehealth visit (e.g. "I need to schedule an appointment", "can you move my visit"). false if the assistant offered scheduling (ignore), or if they only answered check-in questions, or discussed follow-up in the abstract without asking the office to schedule>,
    "key_quotes": ["2-3 important direct quotes from the patient that the doctor should see"],
    "mood_indicators": ["any words or phrases indicating emotional state: anxious, frustrated, hopeful, etc."],
    "sleep_quality": "<good|fair|poor|not_discussed>",
    "mobility_status": "<improved|stable|declined|not_discussed>",
    "appetite_status": "<good|reduced|not_discussed>",
    "concerns_summary": "one sentence summary of patient's main concerns"
}}

Return ONLY valid JSON, no explanations or markdown."""

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.BASE_URL}/chat/completions",
                    json={
                        "model": self.model,
                        "messages": [
                            {
                                "role": "system",
                                "content": "You are a precise medical data extraction assistant. Output only valid JSON."
                            },
                            {
                                "role": "user",
                                "content": extraction_prompt
                            }
                        ],
                        "temperature": 0.1,
                        "max_tokens": 1500
                    },
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json"
                    },
                    timeout=60.0
                )
                
                if response.status_code != 200:
                    print(f"⚠️ Fireworks API error: {response.status_code} - {response.text[:200]}")
                    return None
                
                result = response.json()
                content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
                
                # Parse JSON from response
                extracted = self._parse_json_response(content)
                if extracted:
                    print(f"✅ LLM extraction successful: pain={extracted.get('pain_level')}, sentiment={extracted.get('sentiment')}")
                    return extracted
                
                return None
                
        except Exception as e:
            print(f"⚠️ Error in LLM extraction: {str(e)}")
            return None
    
    @staticmethod
    def _reconcile_sentiment_with_pain(extracted: Dict[str, Any]) -> Dict[str, Any]:
        """
        If numeric pain is none or minimal, 'distressed' is usually a model error
        (e.g. weighting the assistant's lines like \"I can't book...\").
        """
        p = extracted.get("pain_level")
        if p is None:
            return extracted
        try:
            pi = int(p)
        except (TypeError, ValueError):
            return extracted
        s = str(extracted.get("sentiment") or "").strip().lower()
        if pi <= 1 and s == "distressed":
            out = dict(extracted)
            out["sentiment"] = "neutral"
            return out
        return extracted

    def _parse_json_response(self, content: str) -> Optional[Dict[str, Any]]:
        """Parse JSON from LLM response, handling various formats"""
        try:
            # Try direct parse first
            return json.loads(content.strip())
        except json.JSONDecodeError:
            pass
        
        # Try to extract JSON from markdown code blocks
        patterns = [
            r'```json\s*([\s\S]*?)\s*```',
            r'```\s*([\s\S]*?)\s*```',
            r'\{[\s\S]*\}'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, content)
            if match:
                try:
                    json_str = match.group(1) if '```' in pattern else match.group(0)
                    return json.loads(json_str.strip())
                except (json.JSONDecodeError, IndexError):
                    continue
        
        print(f"⚠️ Could not parse JSON from: {content[:200]}...")
        return None
    
    def _extract_with_rules(
        self,
        transcript: str,
        patient_context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Rule-based extraction as fallback when LLM fails"""
        transcript_lower = transcript.lower()
        patient_lower = _patient_text_for_lexicons(transcript)
        
        # Extract pain level (0–10; do not clamp 0 up to 1)
        pain_level = None
        pain_patterns = [
            r'pain.*?(\d+)\s*(?:out of|\/)\s*10',
            r'(\d+)\s*(?:out of|\/)\s*10.*pain',
            r'pain level.*?(\d+)',
            r'rate.*pain.*?(\d+)',
            r'(?:a|about|around)\s+(\d+).*pain',
        ]
        for pattern in pain_patterns:
            match = re.search(pattern, transcript_lower)
            if match:
                pain_level = min(10, max(0, int(match.group(1))))
                break
        
        # Determine sentiment from **patient** text only (assistant script contains "can't", etc.)
        sentiment = "neutral"
        positive_words = ["great", "good", "better", "wonderful", "fine", "excellent", "happy", "glad", "improving"]
        concerned_words = ["worried", "concerned", "nervous", "anxious", "scared", "uncertain"]
        # Avoid bare "can't" — matches assistant scheduling lines and benign "can't complain"
        distressed_words = [
            "terrible", "awful", "horrible", "worst", "unbearable", "desperate", "miserable",
        ]
        distressed_phrases = [
            "can't cope", "can't stand it", "can't take it", "can't handle",
            "can't sleep", "can't eat", "can't breathe", "worst pain",
        ]
        
        positive_count = sum(1 for word in positive_words if word in patient_lower)
        concerned_count = sum(1 for word in concerned_words if word in patient_lower)
        distressed_count = sum(1 for word in distressed_words if word in patient_lower)
        distressed_count += sum(1 for phrase in distressed_phrases if phrase in patient_lower)
        
        if distressed_count > 0 or (pain_level is not None and pain_level >= 8):
            sentiment = "distressed"
        elif concerned_count > positive_count:
            sentiment = "concerned"
        elif positive_count > 0:
            sentiment = "positive"
        
        # Check medication adherence
        medication_adherence = "not_discussed"
        if any(phrase in transcript_lower for phrase in ["taking", "take my", "every day", "as prescribed"]):
            medication_adherence = "taking_as_prescribed"
        elif any(phrase in transcript_lower for phrase in ["stopped", "quit", "don't take", "haven't been taking"]):
            medication_adherence = "stopped"
        elif any(phrase in transcript_lower for phrase in ["missed", "forgot", "sometimes skip", "not always"]):
            medication_adherence = "missing_doses"
        
        # Extract side effects
        side_effects = []
        side_effect_keywords = ["nausea", "dizzy", "dizziness", "headache", "tired", "fatigue", 
                                "stomach", "vomiting", "rash", "itching", "drowsy", "insomnia"]
        for keyword in side_effect_keywords:
            if keyword in transcript_lower:
                side_effects.append(keyword)
        
        # Check for new symptoms
        new_symptoms = []
        symptom_keywords = ["new", "started", "developed", "noticed", "began"]
        symptom_types = ["pain", "ache", "swelling", "bleeding", "fever", "cough", "rash", "numbness"]
        for symptom in symptom_types:
            if symptom in transcript_lower:
                for keyword in symptom_keywords:
                    if f"{keyword}" in transcript_lower and symptom in transcript_lower:
                        new_symptoms.append(symptom)
                        break
        
        # Explicit visit-booking language only (assistant may mention scheduling in transcript)
        booking_phrases = (
            "schedule an appointment",
            "book an appointment",
            "make an appointment",
            "need an appointment",
            "want an appointment",
            "get an appointment",
            "reschedule my appointment",
            "cancel my appointment",
            "move my appointment",
            "can i schedule",
            "can you schedule",
            "when can i come in to see",
            "need to come in to see the doctor",
        )
        appointment_requested = any(p in transcript_lower for p in booking_phrases)
        
        # Extract potential quotes (sentences with "I" statements)
        key_quotes = []
        sentences = re.split(r'[.!?]', transcript)
        for sentence in sentences:
            sentence = sentence.strip()
            if sentence.lower().startswith(("user:", "patient:")) or "i " in sentence.lower()[:20]:
                cleaned = re.sub(r'^(user|patient):\s*', '', sentence, flags=re.IGNORECASE).strip()
                if 10 < len(cleaned) < 150:
                    key_quotes.append(cleaned)
            if len(key_quotes) >= 3:
                break
        
        # Sleep quality
        sleep_quality = "not_discussed"
        if any(phrase in transcript_lower for phrase in ["sleep well", "slept great", "good sleep"]):
            sleep_quality = "good"
        elif any(phrase in transcript_lower for phrase in ["couldn't sleep", "insomnia", "can't sleep", "trouble sleeping"]):
            sleep_quality = "poor"
        elif "sleep" in transcript_lower:
            sleep_quality = "fair"
        
        return {
            "pain_level": pain_level,
            "sentiment": sentiment,
            "medication_adherence": medication_adherence,
            "side_effects": side_effects,
            "new_symptoms": new_symptoms,
            "patient_questions": [],
            "appointment_requested": appointment_requested,
            "key_quotes": key_quotes[:3],
            "mood_indicators": [sentiment],
            "sleep_quality": sleep_quality,
            "mobility_status": "not_discussed",
            "appetite_status": "not_discussed",
            "concerns_summary": f"Patient reported pain level {pain_level}/10." if pain_level else "See transcript for details."
        }
    
    async def _generate_summary(
        self,
        transcript: str,
        patient_context: Dict[str, Any],
        extracted_data: Dict[str, Any]
    ) -> str:
        """Generate a concise summary of the call for the doctor"""
        
        # Build context from extracted data
        pain_info = f"Pain: {extracted_data.get('pain_level')}/10" if extracted_data.get('pain_level') else ""
        sentiment_info = f"Mood: {extracted_data.get('sentiment', 'unknown')}"
        
        summary_prompt = f"""Write a 2-3 sentence clinical summary of this patient check-in call for the doctor's review.

Patient: {patient_context.get('name', 'Unknown')}
Known Conditions: {', '.join(patient_context.get('conditions', [])) or 'None'}
Extracted Data: {pain_info} | {sentiment_info}

Key Information:
- Side Effects Reported: {', '.join(extracted_data.get('side_effects', [])) or 'None'}
- New Symptoms: {', '.join(extracted_data.get('new_symptoms', [])) or 'None'}
- Medication Adherence: {extracted_data.get('medication_adherence', 'Unknown')}
- Patient explicitly asked office to book/reschedule/cancel a visit: {extracted_data.get('appointment_requested', False)}

Transcript excerpt:
{transcript[:1500]}

Write a professional, concise summary focusing on actionable information:"""

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.BASE_URL}/chat/completions",
                    json={
                        "model": self.model,
                        "messages": [
                            {
                                "role": "system",
                                "content": "You are a medical assistant writing brief clinical summaries. Be concise and professional."
                            },
                            {
                                "role": "user",
                                "content": summary_prompt
                            }
                        ],
                        "temperature": 0.3,
                        "max_tokens": 250
                    },
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json"
                    },
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    result = response.json()
                    summary = result.get("choices", [{}])[0].get("message", {}).get("content", "")
                    if summary:
                        return summary.strip()
                        
        except Exception as e:
            print(f"⚠️ Error generating summary: {str(e)}")
        
        # Fallback summary
        parts = []
        if extracted_data.get('pain_level'):
            parts.append(f"Patient reported pain level {extracted_data['pain_level']}/10")
        if extracted_data.get('sentiment'):
            parts.append(f"overall {extracted_data['sentiment']} mood")
        if extracted_data.get('side_effects'):
            parts.append(f"mentioned side effects: {', '.join(extracted_data['side_effects'])}")
        if extracted_data.get('appointment_requested'):
            parts.append("explicitly asked the office to book or change a visit")
        
        if parts:
            return f"{patient_context.get('name', 'Patient')} check-in: {'. '.join(parts)}."
        return "Call completed. Review transcript for details."
    
    async def analyze_for_embedding(
        self,
        transcript: str,
        patient_context: Dict[str, Any],
        extracted_data: Dict[str, Any]
    ) -> str:
        """
        Generate a text representation suitable for embedding.
        This combines the transcript with extracted insights for semantic search.
        """
        parts = [
            f"Patient: {patient_context.get('name', 'Unknown')}",
            f"Conditions: {', '.join(patient_context.get('conditions', []))}",
        ]
        
        if extracted_data.get('pain_level'):
            parts.append(f"Pain level: {extracted_data['pain_level']}/10")
        if extracted_data.get('sentiment'):
            parts.append(f"Sentiment: {extracted_data['sentiment']}")
        if extracted_data.get('side_effects'):
            parts.append(f"Side effects: {', '.join(extracted_data['side_effects'])}")
        if extracted_data.get('new_symptoms'):
            parts.append(f"New symptoms: {', '.join(extracted_data['new_symptoms'])}")
        if extracted_data.get('concerns_summary'):
            parts.append(f"Summary: {extracted_data['concerns_summary']}")
        if extracted_data.get('key_quotes'):
            parts.append(f"Key quotes: {' | '.join(extracted_data['key_quotes'])}")
        
        # Add truncated transcript
        parts.append(f"Transcript: {transcript[:1000]}")
        
        return "\n".join(parts)


# Singleton instance
triage_service = TriageService()
