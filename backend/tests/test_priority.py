import pytest

from app.models import Priority
from app.services.priority import classify


@pytest.mark.parametrize(
    "subject,description,category,expected",
    [
        ("Unknown charges", "I see transactions I did not make, this is fraud. $20,000 stolen.", "Fraud", Priority.CRITICAL),
        ("Portal unavailable", "The portal is unavailable for all customers, widespread outage.", "Service Outage", Priority.CRITICAL),
        ("Data leak", "I could see another user's data, this is a data breach.", "Security", Priority.CRITICAL),
        ("Payment problem", "My payment failed at checkout.", "Payments", Priority.HIGH),
        ("Locked", "I am locked out of my account.", "Account Access", Priority.HIGH),
        ("Refund", "Still waiting for my refund after 3 weeks.", "Refunds", Priority.HIGH),
        ("Slow page", "The statement page is slow.", "Technical", Priority.MEDIUM),
        ("Rude staff", "The staff was rude and I am disappointed.", "Complaint", Priority.MEDIUM),
        ("Address", "Please update my address.", "Profile Update", Priority.LOW),
        ("Question", "How do I download a statement?", "General Enquiry", Priority.LOW),
    ],
)
def test_classification_levels(subject, description, category, expected):
    assert classify(subject, description, category).priority == expected


def test_negation_prevents_false_critical():
    r = classify("Charge question", "This is not fraud, I just want to understand a charge.", "General Enquiry")
    assert r.priority == Priority.LOW


def test_category_alone_is_not_critical():
    # Choosing the "Fraud" category without any supporting evidence stays below CRITICAL.
    assert classify("Hello", "Just checking in about something.", "Fraud").priority != Priority.CRITICAL


def test_scope_changes_outage_priority():
    individual = classify("Portal", "The portal is not working for me.", "Service Outage")
    widespread = classify("Portal", "The portal is down for all customers.", "Service Outage")
    assert individual.priority == Priority.HIGH and widespread.priority == Priority.CRITICAL


def test_reason_is_explainable():
    r = classify("Fraud", "Unauthorized transaction of $15,000 was stolen.", "Fraud")
    assert r.priority.value in r.reason and "Main driver" in r.reason
