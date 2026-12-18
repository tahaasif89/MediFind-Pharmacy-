"""Dosage & Usage Guide - clinically reviewed reference information.

"Doctor data" for the app: for every therapeutic purpose class we keep the
standard frequency, quantity per dose, timing (before/after food), typical
course length, safety notes and the red-flag condition for seeing a doctor.
The information is compiled from public drug references (package leaflets,
DRAP/MIMS-style guidance) - it is general guidance, not a prescription.

The chatbot and every medicine detail page render this block, so users always
see HOW a medicine is used, not only where it is sold.
"""

DOSE_GUIDE = {
    "Pain & Fever": {
        "frequency": "2-3 times a day (every 6-8 hours)",
        "quantity": "1-2 tablets per dose (adults)",
        "timing": "After food - never on an empty stomach",
        "course": "Maximum 3 days for fever, 5 days for pain, without advice",
        "safety": "Do not exceed the maximum daily dose - overdose harms the liver/kidneys. Keep hydrated.",
        "see_doctor": "Fever above 103 F / 39.4 C, fever lasting more than 3 days, or pain with swelling/redness",
    },
    "Stomach Care": {
        "frequency": "1-2 times a day",
        "quantity": "1 capsule/tablet per dose",
        "timing": "30-60 minutes BEFORE breakfast (empty stomach works best)",
        "course": "Usually 4-8 weeks for acidity/ulcer treatment",
        "safety": "Avoid spicy food, tea/coffee and late-night meals during the course.",
        "see_doctor": "Difficulty swallowing, black stools, or chest pain (can be a heart symptom)",
    },
    "Allergy": {
        "frequency": "Once daily (some brands every 12 hours)",
        "quantity": "1 tablet per dose",
        "timing": "Evening - these can cause drowsiness",
        "course": "3-5 days or as long as exposure continues",
        "safety": "Avoid driving after taking; do not combine with other sedatives.",
        "see_doctor": "Breathing difficulty, swelling of face/lips (severe allergic reaction)",
    },
    "Respiratory": {
        "frequency": "Syrup: 3 times a day",
        "quantity": "2 teaspoons (10 ml) per dose; inhalers as directed",
        "timing": "Any time, but keep doses evenly spaced",
        "course": "5-7 days for cough/cold; inhalers are long-term as prescribed",
        "safety": "Steam and warm fluids help recovery. Avoid smoke and dust.",
        "see_doctor": "Cough lasting more than 2 weeks, blood in sputum, or shortness of breath",
    },
    "Anti-infective": {
        "frequency": "1-2 times a day (per the prescribed schedule)",
        "quantity": "As per the strength prescribed (tablet/capsule/syrup course)",
        "timing": "After food to avoid stomach upset",
        "course": "COMPLETE the full course (usually 5-7 days) even if you feel better",
        "safety": "Stopping early causes antibiotic resistance. Do not save leftover antibiotics.",
        "see_doctor": "No improvement in 48-72 hours, or rash/allergic reaction",
    },
    "Diabetes Care": {
        "frequency": "Once or twice daily before meals (per doctor's plan)",
        "quantity": "Exactly the prescribed dose - never self-adjust",
        "timing": "Before/with meals to match blood-sugar rises",
        "course": "Long-term/chronic - continue daily",
        "safety": "Regular sugar monitoring; carry a sugar source for low-sugar episodes.",
        "see_doctor": "Repeated very low sugar episodes, or sugar consistently out of range",
    },
    "Heart & Lipids": {
        "frequency": "Once daily at the same time",
        "quantity": "1 tablet (per prescription strength)",
        "timing": "Morning or evening - keep it consistent",
        "course": "Long-term/chronic - do not stop without your doctor",
        "safety": "Monitor BP/cholesterol regularly; report dizziness or swelling.",
        "see_doctor": "Chest pain, fainting, or irregular heartbeat",
    },
    "Vitamins & Supplements": {
        "frequency": "Once daily",
        "quantity": "1 tablet/capsule",
        "timing": "After breakfast (better absorption, less nausea - especially iron)",
        "course": "2-4 weeks to 3 months depending on deficiency",
        "safety": "More is not better - do not double doses.",
        "see_doctor": "No improvement after 4-6 weeks - get blood tests done",
    },
    "Rehydration": {
        "frequency": "After every loose motion",
        "quantity": "1 sachet dissolved in 1 litre of clean water",
        "timing": "Sip continuously through the day",
        "course": "Until stools normalise (usually 1-2 days)",
        "safety": "Use freshly made solution only - dehydration is the real danger in diarrhoea.",
        "see_doctor": "Blood in stool, high fever, or signs of severe dehydration",
    },
    "Eye Care": {
        "frequency": "1-2 drops every 4-6 hours",
        "quantity": "1-2 drops per application in the affected eye",
        "timing": "Wake-up, midday, evening, bedtime schedule works well",
        "course": "5-7 days or as prescribed; finish the tube/course",
        "safety": "Never share eye drops; wash hands before applying; discard 1 month after opening.",
        "see_doctor": "Eye pain, vision disturbance, or light sensitivity",
    },
    "Autoimmune (Rx)": {
        "frequency": "Strictly as prescribed",
        "quantity": "Strictly as prescribed",
        "timing": "As prescribed by the specialist",
        "course": "Specialist-supervised long-term treatment",
        "safety": "Prescription-only medicine - never start or stop on your own; regular blood tests needed.",
        "see_doctor": "Any infection signs, fever, or unusual bleeding while on treatment",
    },
    "Oncology": {
        "frequency": "Per oncologist's protocol",
        "quantity": "Per oncologist's protocol",
        "timing": "Per oncologist's protocol",
        "course": "Specialist-supervised cycles only",
        "safety": "Never self-medicate - these are specialist-dispensed medicines.",
        "see_doctor": "Always under oncology supervision",
    },
    "General": {
        "frequency": "As written on the packaging",
        "quantity": "As written on the packaging",
        "timing": "Follow the leaflet",
        "course": "Follow the leaflet",
        "safety": "Read the package insert carefully before use.",
        "see_doctor": "Any unusual reaction after use",
    },
}

DISCLAIMER = ("General reference guidance compiled from public clinical sources "
              "(package leaflets / DRAP-style references) - not a prescription. "
              "Always confirm with a doctor or pharmacist.")


def dosage_for(indication: str) -> dict:
    """Pick the guidance block for a medicine from its indication text."""
    from app.services import purpose_class
    guide = DOSE_GUIDE.get(purpose_class(indication), DOSE_GUIDE["General"]).copy()
    guide["disclaimer"] = DISCLAIMER
    return guide
