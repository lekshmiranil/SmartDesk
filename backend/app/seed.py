"""Demo data. Runs once on an empty database.

Priorities are NOT hard-coded here: each ticket goes through the real priority engine, so the
demo data also exercises (and showcases) the classifier. Ages are relative to "now" so the
escalation indicator is demonstrable whenever the app is first started."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Role, Status, Ticket, TicketEvent, User, utcnow
from .services import priority as engine

USERS = [
    ("Priya Sharma", "priya.sharma@smartdesk.example", Role.AGENT),
    ("Marcus Lee", "marcus.lee@smartdesk.example", Role.AGENT),
    ("Aisha Khan", "aisha.khan@smartdesk.example", Role.AGENT),
    ("Daniel Brooks", "daniel.brooks@smartdesk.example", Role.MANAGER),
    ("Elena Rossi", "elena.rossi@smartdesk.example", Role.ADMIN),
]

P, I, R = Status.PENDING, Status.IN_PROGRESS, Status.RESOLVED

# (customer, email, subject, description, category, hours_ago, status, assignee index or None, resolution notes)
TICKETS = [
    # ---- critical-type ----
    ("Rahul Mehta", "rahul.mehta@example.com", "Unauthorized transactions on my savings account",
     "I noticed three transactions totalling $14,800 that I did not make. My account has been compromised and the money was stolen. Please freeze my account immediately.",
     "Fraud", 7, P, None, None),
    ("Sophie Laurent", "sophie.laurent@example.com", "Another customer's statements visible in my portal",
     "I logged in and could see another person's account statements. This looks like a data leak affecting multiple customers.",
     "Security", 2, I, 1, None),
    ("Operations Desk", "ops.desk@example.com", "Online banking unavailable for all customers",
     "Since 9 AM our online portal is unavailable. Many customers are calling because they cannot access their accounts. This is a widespread outage.",
     "Service Outage", 1.5, P, None, None),
    ("Ananya Iyer", "ananya.iyer@example.com", "Stolen debit card used abroad",
     "My debit card was stolen yesterday and someone has already withdrawn ₹85,000 from an ATM overseas. This is fraud and I need the card blocked now.",
     "Fraud", 26, I, 0, None),
    ("Tomas Novak", "tomas.novak@example.com", "Someone accessed my account and added a payee",
     "I received an email saying my password was changed. I did not make this change. Someone accessed my account and added a new payee.",
     "Security", 5, P, 2, None),
    ("Brightwave Logistics", "finance@brightwave.example", "Duplicate supplier payment, funds missing",
     "Our company was charged twice for a $52,000 supplier payment and the money is missing from our account. Our finance team needs urgent help.",
     "Fraud", 10, P, 1, None),
    ("Grace Okafor", "grace.okafor@example.com", "Clicked phishing link, account hacked",
     "I clicked a phishing link and entered my credentials. My account was hacked and the attacker changed my contact details.",
     "Security", 50, R, 0, "Account secured, credentials reset, attacker session revoked and fraud team notified. Customer confirmed access restored."),
    # ---- high ----
    ("Liam Carter", "liam.carter@example.com", "Payment failed but money was deducted",
     "My card payment failed repeatedly when paying my insurance premium, though the money was deducted from my bank.",
     "Payments", 5, P, None, None),
    ("Nisha Verma", "nisha.verma@example.com", "Locked out of account before salary day",
     "My account has been locked after a password reset and I can't log in. I need to access my funds this week.",
     "Account Access", 30, I, 0, None),
    ("Oliver Grant", "oliver.grant@example.com", "Refund still not received after 3 weeks",
     "I returned my order and was promised a refund within 5 days. It has now been 3 weeks and I have contacted you several times.",
     "Refunds", 72, P, None, None),
    ("Zenith Payroll Ltd", "hr@zenith.example", "Payroll transfer payment failed",
     "Our payroll transfer payment failed with a gateway error. 40 employees have not been paid.",
     "Payments", 8, I, 1, None),
    ("Meera Pillai", "meera.pillai@example.com", "Online banking portal not working for me",
     "The portal is not working for me on any device and I am unable to access my accounts since this morning.",
     "Service Outage", 6, P, 2, None),
    ("David Kim", "david.kim@example.com", "Account suspended without notice",
     "My account has been suspended and nobody has told me why. I am unable to pay bills that are due.",
     "Account Access", 20, P, None, None),
    ("Fatima Noor", "fatima.noor@example.com", "Flight refund of $2,400 delayed",
     "I cancelled my flight booking 10 days ago and the refund of $2,400 has not arrived.",
     "Refunds", 48, I, 2, None),
    ("Jonas Weber", "jonas.weber@example.com", "Card declined while travelling",
     "My card was declined abroad and I cannot pay for my hotel.",
     "Payments", 30, R, 1, "Lifted the international usage block and confirmed a successful test transaction with the customer."),
    ("Chloe Martin", "chloe.martin@example.com", "Locked out since the app update",
     "I'm locked out of my account since the latest app update and cannot sign in.",
     "Account Access", 3, P, 0, None),
    ("Arjun Nair", "arjun.nair@example.com", "Direct debit failed twice, late fee charged",
     "My direct debit payment failed twice and I have now been charged a late fee.",
     "Payments", 14, P, None, None),
    # ---- medium ----
    ("Hannah Brooks", "hannah.brooks@example.com", "Rude behaviour at downtown branch",
     "The staff at the downtown branch were rude and dismissive. I am very disappointed with the service.",
     "Complaint", 22, P, None, None),
    ("Ethan Wright", "ethan.wright@example.com", "Monthly statement PDF not loading",
     "The statement page is slow and the PDF is not loading in Chrome. Other browsers work.",
     "Technical", 40, P, None, None),
    ("Isabella Rossi", "isabella.rossi@example.com", "Notification settings toggle glitch",
     "On the notification settings page there is a glitch where the toggle resets after saving.",
     "Technical", 36, P, 2, None),
    ("Kabir Singh", "kabir.singh@example.com", "No reply to my email for a week",
     "I emailed support last week about a charge on my statement and I am still waiting for a response.",
     "Complaint", 96, I, 0, None),
    ("Lucy Hart", "lucy.hart@example.com", "Poor service at the call centre",
     "I was kept on hold for 45 minutes and the agent was unhelpful. Unacceptable.",
     "Complaint", 70, R, 1, "Apologised to the customer, shared feedback with call-centre leads and answered the original question."),
    ("Mohammed Aziz", "mohammed.aziz@example.com", "Cheque scanning feature shows an error",
     "The cheque scanning feature has a bug and shows an error after the second photo.",
     "Technical", 28, P, None, None),
    ("Priscilla Dang", "priscilla.dang@example.com", "Monthly fee higher than advertised",
     "The monthly fee of $25 is higher than the one advertised in your brochure. I would like an explanation.",
     "Complaint", 15, P, None, None),
    ("Samuel Ortiz", "samuel.ortiz@example.com", "Transaction alerts arrive hours late",
     "Transaction alert emails arrive hours late. Slow notifications make it hard to track my spending.",
     "Technical", 60, I, 2, None),
    ("Vikram Rao", "vikram.rao@example.com", "Loan query unanswered for ten days",
     "I submitted a loan query ten days ago and have not received any response.",
     "Complaint", 120, P, None, None),
    ("Noah Fischer", "noah.fischer@example.com", "Mobile app slow after login",
     "The mobile app is slow for the first minute after login. It works normally afterwards.",
     "Technical", 54, R, 0, "Reproduced on older Android versions; fix is scheduled in the next app release. Customer informed of the workaround."),
    # ---- low ----
    ("Amelia Clarke", "amelia.clarke@example.com", "Change my mailing address",
     "I moved last month, please update my address on file.",
     "Profile Update", 18, P, None, None),
    ("George Papas", "george.papas@example.com", "Question about savings interest rates",
     "How do I find the current interest rate on the premium savings account?",
     "General Enquiry", 5, P, None, None),
    ("Yuki Tanaka", "yuki.tanaka@example.com", "Update my phone number",
     "Please update my phone number to +81 90 1234 5678.",
     "Profile Update", 70, R, 1, "Phone number updated after identity verification by phone."),
    ("Rosa Alvarez", "rosa.alvarez@example.com", "Branch opening hours on public holidays",
     "Wondering whether the branches are open on bank holidays.",
     "General Enquiry", 9, P, None, None),
    ("Peter Novak", "peter.novak@example.com", "Statement language preference",
     "Please switch my statement language preferences to Spanish.",
     "Profile Update", 25, I, 2, None),
    ("Sara Lindqvist", "sara.lindqvist@example.com", "Information about credit card benefits",
     "Could you send information about the new credit card benefits?",
     "General Enquiry", 80, R, 0, "Sent the benefits brochure and a link to the comparison page."),
    ("Ben Hughes", "ben.hughes@example.com", "Clarification on a $19 charge (not fraud)",
     "This is not fraud, I just want to understand a $19 charge on my statement.",
     "General Enquiry", 12, P, None, None),
    ("Tara Bose", "tara.bose@example.com", "Add a nickname to my profile",
     "Can I add a nickname to my profile? I would like to edit my profile details.",
     "Profile Update", 2, P, None, None),
]


def seed_if_empty(db: Session) -> None:
    if db.scalar(select(func.count(Ticket.id))) or db.scalar(select(func.count(User.id))):
        return

    users = [User(name=n, email=e, role=r) for n, e, r in USERS]
    db.add_all(users)
    db.flush()
    agents = users[:3]
    manager = users[3]
    now = utcnow()

    for customer, email, subject, description, category, hours_ago, status, assignee_idx, notes in TICKETS:
        result = engine.classify(subject, description, category)
        created = now - timedelta(hours=hours_ago)
        assignee = agents[assignee_idx] if assignee_idx is not None else None
        ticket = Ticket(
            customer_name=customer, customer_email=email, subject=subject, description=description,
            category=category, priority=result.priority, system_priority=result.priority,
            priority_score=result.score, priority_reason=result.reason, status=status,
            assignee=assignee, created_at=created, updated_at=created,
        )
        db.add(ticket)
        db.flush()
        events = [TicketEvent(ticket=ticket, field="created", new_value=result.priority.value,
                              note=f"Auto-classified {result.priority.value}", created_at=created)]
        last = created
        if assignee:  # a manager assigned it shortly after creation
            assigned_at = created + timedelta(minutes=2)
            events.append(TicketEvent(ticket=ticket, actor=manager, field="assignee", new_value=assignee.name,
                                      note="Assigned on creation", created_at=assigned_at))
            last = assigned_at
        if status in (I, R):
            started = created + timedelta(minutes=min(60, hours_ago * 20))
            events.append(TicketEvent(ticket=ticket, actor=assignee, field="status", old_value="PENDING",
                                      new_value="IN_PROGRESS", created_at=started))
            last = started
        if status == R:
            resolved = created + (now - created) * 0.6
            ticket.resolution_notes, ticket.resolved_at = notes, resolved
            events.append(TicketEvent(ticket=ticket, actor=assignee, field="status", old_value="IN_PROGRESS",
                                      new_value="RESOLVED", note=notes, created_at=resolved))
            last = resolved
        ticket.updated_at = last
        db.add_all(events)

    # One manager override so the "overridden priority" feature is visible in the demo.
    ticket = db.scalar(select(Ticket).where(Ticket.subject.like("Flight refund%")))
    if ticket:
        from .models import Priority
        reason = "Customer is a long-standing premium member travelling abroad; amount is time-sensitive."
        db.add(TicketEvent(ticket=ticket, actor=manager, field="priority", old_value=ticket.priority.value,
                           new_value="CRITICAL", note=reason, created_at=now - timedelta(hours=40)))
        ticket.priority, ticket.priority_overridden, ticket.override_reason = Priority.CRITICAL, True, reason
    db.commit()
