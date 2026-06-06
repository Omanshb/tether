"""
Tests for triage agent
"""
import pytest
from app.agents.triage_agent import triage_agent
from app.models.call import ExtractedCallData


def test_urgency_score_low():
    """Test low urgency scoring"""
    data = ExtractedCallData(
        pain_level=2,
        sentiment="positive",
        medication_adherence="taking as prescribed"
    )
    
    score, level, escalate, reason = triage_agent.calculate_urgency_score(
        data,
        "Patient says they're feeling great.",
        None
    )
    
    assert level == "low"
    assert not escalate


def test_urgency_score_high_pain():
    """Test high urgency with high pain level"""
    data = ExtractedCallData(
        pain_level=9,
        sentiment="distressed",
        medication_adherence="taking as prescribed"
    )
    
    score, level, escalate, reason = triage_agent.calculate_urgency_score(
        data,
        "Patient reports severe pain.",
        None
    )
    
    assert score > 50
    assert escalate
    assert "pain" in reason.lower()


def test_emergency_keywords():
    """Test automatic escalation for emergency keywords"""
    data = ExtractedCallData()
    
    score, level, escalate, reason = triage_agent.calculate_urgency_score(
        data,
        "I'm having chest pain and difficulty breathing.",
        None
    )
    
    assert level == "critical"
    assert escalate
    assert "emergency" in reason.lower() or "chest pain" in reason.lower()


def test_distressed_alone_does_not_force_escalate():
    """Mis-tagged mood should not escalate when score stays at routine levels."""
    data = ExtractedCallData(
        pain_level=0,
        sentiment="distressed",
        medication_adherence="taking_as_prescribed",
    )
    score, level, escalate, reason = triage_agent.calculate_urgency_score(
        data,
        "Patient: Fine.\nAssistant: I can't book appointments.",
        None,
    )
    assert not escalate
    assert score <= 50


def test_stopped_medication_still_escalates():
    data = ExtractedCallData(
        pain_level=2,
        sentiment="neutral",
        medication_adherence="stopped",
    )
    _, _, escalate, reason = triage_agent.calculate_urgency_score(
        data, "Patient: I stopped the pills.", None
    )
    assert escalate
    assert reason and "stopped" in reason.lower()

