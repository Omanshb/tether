"""
Triage Agent for analyzing call transcripts and determining urgency.

IMPORTANT: This agent analyzes calls FOR THE DOCTOR ONLY.
It NEVER communicates with patients or provides medical advice.
All outputs go to the doctor's dashboard for their professional judgment.
"""
from typing import Dict, Any, Optional, Tuple, List
from dataclasses import dataclass
from datetime import datetime

from app.models.call import ExtractedCallData
from app.services.triage_service import _patient_text_for_lexicons


@dataclass
class UrgencyFactors:
    """Breakdown of factors contributing to urgency score"""
    pain_score: int = 0
    sentiment_score: int = 0
    symptom_score: int = 0
    side_effect_score: int = 0
    adherence_score: int = 0
    emergency_score: int = 0
    patient_history_score: int = 0
    sleep_score: int = 0
    mobility_score: int = 0
    total: int = 0
    factors: List[str] = None
    
    def __post_init__(self):
        if self.factors is None:
            self.factors = []


class TriageAgent:
    """
    Analyzes call transcripts to extract information and determine urgency.
    
    All outputs go to the DOCTOR'S dashboard, never to patients.
    
    Urgency Levels:
    - 0-25: LOW - Routine, no immediate action needed
    - 26-50: MEDIUM - Review within 24 hours  
    - 51-75: HIGH - Same-day review recommended
    - 76-100: CRITICAL - Immediate attention required
    """
    
    # Emergency keywords that trigger automatic critical urgency
    EMERGENCY_KEYWORDS = {
        # Cardiovascular emergencies
        "chest pain": 100,
        "heart attack": 100,
        "can't breathe": 100,
        "difficulty breathing": 90,
        "shortness of breath": 70,
        "irregular heartbeat": 60,
        "racing heart": 50,
        
        # Neurological emergencies
        "stroke": 100,
        "loss of consciousness": 100,
        "passed out": 90,
        "fainted": 80,
        "severe headache": 70,
        "confusion": 60,
        "slurred speech": 90,
        "numbness on one side": 85,
        "can't move": 90,
        
        # Mental health emergencies
        "suicidal": 100,
        "want to die": 100,
        "kill myself": 100,
        "end my life": 100,
        "self harm": 90,
        "hurting myself": 90,
        
        # Bleeding/trauma
        "severe bleeding": 100,
        "won't stop bleeding": 90,
        "blood in stool": 70,
        "blood in urine": 70,
        "vomiting blood": 95,
        "coughing blood": 90,
        
        # Allergic reactions
        "allergic reaction": 85,
        "throat swelling": 95,
        "can't swallow": 90,
        "face swelling": 80,
        "hives everywhere": 70,
        
        # Infection signs
        "high fever": 70,
        "fever 104": 85,
        "fever 103": 75,
        
        # Post-surgical concerns
        "wound infection": 75,
        "wound opening": 80,
        "pus": 70,
        "incision bleeding": 75,
        
        # General severe symptoms
        "unbearable pain": 80,
        "worst pain": 75,
        "can't stand": 65,
        "can't walk": 70,
    }
    
    # Urgency level thresholds
    URGENCY_LEVELS = {
        (0, 25): "low",
        (26, 50): "medium",
        (51, 75): "high",
        (76, 100): "critical"
    }
    
    # Sentiment to score mapping
    SENTIMENT_SCORES = {
        "distressed": 30,
        "concerned": 15,
        "neutral": 0,
        "positive": -5
    }
    
    def calculate_urgency_score(
        self,
        extracted_data: ExtractedCallData,
        transcript: str,
        patient_risk_score: Optional[float] = None,
        patient_conditions: Optional[List[str]] = None
    ) -> Tuple[int, str, bool, Optional[str]]:
        """
        Calculate urgency score for DOCTOR prioritization.
        
        Args:
            extracted_data: Structured data extracted from call
            transcript: Raw transcript text
            patient_risk_score: Patient's existing risk score (0-100)
            patient_conditions: List of patient's known conditions
            
        Returns:
            Tuple of (score, level, should_escalate, escalation_reason)
        """
        factors = UrgencyFactors()
        escalation_reasons = []
        
        transcript_lower = transcript.lower()
        # Match emergencies on patient/caller text only — assistant scripts often
        # mention symptoms in disclaimers ("chest pain", "can't breathe", etc.).
        patient_scan = _patient_text_for_lexicons(transcript) or transcript_lower
        
        # 1. Check for emergency keywords (highest priority)
        emergency_detected = self._check_emergency_keywords(patient_scan, factors, escalation_reasons)
        if emergency_detected and factors.emergency_score >= 90:
            # Immediate critical escalation for severe emergencies
            return (100, "critical", True, escalation_reasons[0] if escalation_reasons else "Emergency detected")
        
        # 2. Pain level scoring (0-40 points)
        self._score_pain_level(extracted_data, factors, escalation_reasons)
        
        # 3. Sentiment scoring (0-30 points)
        self._score_sentiment(extracted_data, factors, escalation_reasons)
        
        # 4. New symptoms scoring (0-30 points)
        self._score_new_symptoms(extracted_data, factors, escalation_reasons)
        
        # 5. Side effects scoring (0-20 points)
        self._score_side_effects(extracted_data, factors, escalation_reasons)
        
        # 6. Medication adherence scoring (0-20 points)
        self._score_medication_adherence(extracted_data, factors, escalation_reasons)
        
        # 7. Sleep quality scoring (0-10 points)
        self._score_sleep_quality(extracted_data, factors)
        
        # 8. Mobility changes scoring (0-15 points)
        self._score_mobility(extracted_data, factors, escalation_reasons)
        
        # 9. Patient history factor (0-15 points)
        self._score_patient_history(patient_risk_score, patient_conditions, factors)
        
        # Calculate total score
        factors.total = (
            factors.pain_score +
            factors.sentiment_score +
            factors.symptom_score +
            factors.side_effect_score +
            factors.adherence_score +
            factors.emergency_score +
            factors.patient_history_score +
            factors.sleep_score +
            factors.mobility_score
        )
        
        # Clamp score to 0-100
        score = max(0, min(100, factors.total))
        
        # Determine level
        level = self._get_urgency_level(score)
        
        # Escalate on composite risk score; keep hard clinical flags that can be urgent
        # even when the numeric sum stays ≤ 50 (e.g. stopped meds alone was ~20 points).
        should_escalate = score > 50 or extracted_data.medication_adherence == "stopped"
        
        # Build escalation reason
        escalation_reason = None
        if should_escalate:
            if escalation_reasons:
                escalation_reason = "; ".join(escalation_reasons[:3])
            else:
                escalation_reason = f"Urgency score {score}/100 requires review"
        
        return (score, level, should_escalate, escalation_reason)
    
    def _check_emergency_keywords(
        self,
        transcript_lower: str,
        factors: UrgencyFactors,
        escalation_reasons: List[str]
    ) -> bool:
        """Check for emergency keywords in transcript"""
        max_emergency_score = 0
        detected_emergency = None
        
        for keyword, score in self.EMERGENCY_KEYWORDS.items():
            if keyword in transcript_lower:
                if score > max_emergency_score:
                    max_emergency_score = score
                    detected_emergency = keyword
        
        if detected_emergency:
            factors.emergency_score = max_emergency_score
            factors.factors.append(f"emergency_keyword:{detected_emergency}")
            escalation_reasons.append(f"Emergency keyword detected: '{detected_emergency}'")
            return True
        
        return False
    
    def _score_pain_level(
        self,
        extracted_data: ExtractedCallData,
        factors: UrgencyFactors,
        escalation_reasons: List[str]
    ):
        """Score based on reported pain level"""
        pain = extracted_data.pain_level
        if pain is None:
            return
        
        if pain >= 9:
            factors.pain_score = 45
            escalation_reasons.append(f"Severe pain reported: {pain}/10")
            factors.factors.append(f"pain_severe:{pain}")
        elif pain >= 8:
            factors.pain_score = 40
            escalation_reasons.append(f"High pain level: {pain}/10")
            factors.factors.append(f"pain_high:{pain}")
        elif pain >= 7:
            factors.pain_score = 30
            factors.factors.append(f"pain_moderate_high:{pain}")
        elif pain >= 5:
            factors.pain_score = 20
            factors.factors.append(f"pain_moderate:{pain}")
        elif pain >= 3:
            factors.pain_score = 10
            factors.factors.append(f"pain_mild:{pain}")
        else:
            factors.pain_score = 0
            factors.factors.append(f"pain_minimal:{pain}")
    
    def _score_sentiment(
        self,
        extracted_data: ExtractedCallData,
        factors: UrgencyFactors,
        escalation_reasons: List[str]
    ):
        """Score based on patient sentiment"""
        sentiment = extracted_data.sentiment
        if not sentiment:
            return
        
        score = self.SENTIMENT_SCORES.get(sentiment, 0)
        factors.sentiment_score = max(0, score)
        factors.factors.append(f"sentiment:{sentiment}")
        
        # Do not add a standalone escalation reason for mood — misclassified sentiment
        # was forcing escalation via `len(escalation_reasons) > 0` before; score already reflects it.
    
    def _score_new_symptoms(
        self,
        extracted_data: ExtractedCallData,
        factors: UrgencyFactors,
        escalation_reasons: List[str]
    ):
        """Score based on new symptoms reported"""
        symptoms = extracted_data.new_symptoms or []
        if not symptoms:
            return
        
        # Score based on number of symptoms
        num_symptoms = len(symptoms)
        factors.symptom_score = min(30, num_symptoms * 10)
        
        if num_symptoms >= 3:
            escalation_reasons.append(f"Multiple new symptoms: {', '.join(symptoms[:3])}")
        elif num_symptoms > 0:
            factors.factors.append(f"new_symptoms:{num_symptoms}")
    
    def _score_side_effects(
        self,
        extracted_data: ExtractedCallData,
        factors: UrgencyFactors,
        escalation_reasons: List[str]
    ):
        """Score based on medication side effects"""
        side_effects = extracted_data.side_effects or []
        if not side_effects:
            return
        
        # Serious side effects that warrant higher scores
        serious_effects = ["severe", "unbearable", "allergic", "breathing", "swelling", "bleeding"]
        
        has_serious = any(
            any(serious in effect.lower() for serious in serious_effects)
            for effect in side_effects
        )
        
        if has_serious:
            factors.side_effect_score = 20
            escalation_reasons.append(f"Serious side effects: {', '.join(side_effects[:2])}")
        else:
            factors.side_effect_score = min(15, len(side_effects) * 5)
        
        factors.factors.append(f"side_effects:{len(side_effects)}")
    
    def _score_medication_adherence(
        self,
        extracted_data: ExtractedCallData,
        factors: UrgencyFactors,
        escalation_reasons: List[str]
    ):
        """Score based on medication adherence"""
        adherence = extracted_data.medication_adherence
        if not adherence or adherence == "not_discussed":
            return
        
        if adherence == "stopped":
            factors.adherence_score = 20
            escalation_reasons.append("Patient stopped taking medication")
            factors.factors.append("adherence:stopped")
        elif adherence == "missing_doses":
            factors.adherence_score = 15
            factors.factors.append("adherence:missing")
        elif adherence == "taking_as_prescribed":
            factors.adherence_score = 0
            factors.factors.append("adherence:compliant")
    
    def _score_sleep_quality(
        self,
        extracted_data: ExtractedCallData,
        factors: UrgencyFactors
    ):
        """Score based on sleep quality"""
        # Check if extracted_data has sleep_quality attribute
        sleep_quality = getattr(extracted_data, 'sleep_quality', None)
        if not sleep_quality or sleep_quality == "not_discussed":
            return
        
        if sleep_quality == "poor":
            factors.sleep_score = 10
            factors.factors.append("sleep:poor")
        elif sleep_quality == "fair":
            factors.sleep_score = 5
            factors.factors.append("sleep:fair")
    
    def _score_mobility(
        self,
        extracted_data: ExtractedCallData,
        factors: UrgencyFactors,
        escalation_reasons: List[str]
    ):
        """Score based on mobility status"""
        mobility = getattr(extracted_data, 'mobility_status', None)
        if not mobility or mobility == "not_discussed":
            return
        
        if mobility == "declined":
            factors.mobility_score = 15
            escalation_reasons.append("Mobility has declined")
            factors.factors.append("mobility:declined")
        elif mobility == "stable":
            factors.mobility_score = 0
            factors.factors.append("mobility:stable")
        elif mobility == "improved":
            factors.mobility_score = -5
            factors.factors.append("mobility:improved")
    
    def _score_patient_history(
        self,
        patient_risk_score: Optional[float],
        patient_conditions: Optional[List[str]],
        factors: UrgencyFactors
    ):
        """Score based on patient's history and existing risk"""
        # Existing risk score factor
        if patient_risk_score and patient_risk_score > 70:
            factors.patient_history_score += 10
            factors.factors.append("history:high_risk")
        elif patient_risk_score and patient_risk_score > 50:
            factors.patient_history_score += 5
            factors.factors.append("history:moderate_risk")
        
        # High-risk conditions
        if patient_conditions:
            high_risk_conditions = [
                "heart disease", "cardiac", "diabetes", "copd",
                "cancer", "kidney disease", "liver disease", "immunocompromised"
            ]
            for condition in patient_conditions:
                if any(risk in condition.lower() for risk in high_risk_conditions):
                    factors.patient_history_score += 5
                    factors.factors.append(f"condition:{condition[:20]}")
                    break
    
    def _get_urgency_level(self, score: int) -> str:
        """Get urgency level string from score"""
        for (low, high), level in self.URGENCY_LEVELS.items():
            if low <= score <= high:
                return level
        return "medium"
    
    def get_urgency_breakdown(
        self,
        extracted_data: ExtractedCallData,
        transcript: str,
        patient_risk_score: Optional[float] = None,
        patient_conditions: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Get detailed breakdown of urgency calculation.
        Useful for debugging and displaying to doctor.
        """
        factors = UrgencyFactors()
        escalation_reasons = []
        
        transcript_lower = transcript.lower()
        patient_scan = _patient_text_for_lexicons(transcript) or transcript_lower
        
        self._check_emergency_keywords(patient_scan, factors, escalation_reasons)
        self._score_pain_level(extracted_data, factors, escalation_reasons)
        self._score_sentiment(extracted_data, factors, escalation_reasons)
        self._score_new_symptoms(extracted_data, factors, escalation_reasons)
        self._score_side_effects(extracted_data, factors, escalation_reasons)
        self._score_medication_adherence(extracted_data, factors, escalation_reasons)
        self._score_sleep_quality(extracted_data, factors)
        self._score_mobility(extracted_data, factors, escalation_reasons)
        self._score_patient_history(patient_risk_score, patient_conditions, factors)
        
        factors.total = (
            factors.pain_score +
            factors.sentiment_score +
            factors.symptom_score +
            factors.side_effect_score +
            factors.adherence_score +
            factors.emergency_score +
            factors.patient_history_score +
            factors.sleep_score +
            factors.mobility_score
        )
        
        return {
            "score_breakdown": {
                "pain": factors.pain_score,
                "sentiment": factors.sentiment_score,
                "symptoms": factors.symptom_score,
                "side_effects": factors.side_effect_score,
                "adherence": factors.adherence_score,
                "emergency": factors.emergency_score,
                "history": factors.patient_history_score,
                "sleep": factors.sleep_score,
                "mobility": factors.mobility_score
            },
            "total_raw": factors.total,
            "total_clamped": max(0, min(100, factors.total)),
            "factors": factors.factors,
            "escalation_reasons": escalation_reasons,
            "level": self._get_urgency_level(max(0, min(100, factors.total)))
        }


# Singleton instance
triage_agent = TriageAgent()
