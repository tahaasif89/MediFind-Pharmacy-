#!/usr/bin/env python3
"""Build the clean medicines dataset from two open sources:

1. Pakistan Medicines Dataset (github.com/M-Abdullah79/Pakistan-Medicines-Dataset-and-ML)
   - 97 common Pakistani medicines with indication, form, manufacturer, price (PKR)
2. DawaCheck sample prices (github.com/zubair0153715/dawacheck)
   - 55 market listings + 11 DRAP MRP rows with sources

Output: data/medicines.csv -> read by app/seed.py at first run.
Run: python tools/build_dataset.py  (only needed to rebuild the dataset)
"""
import csv
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW1 = os.path.join(BASE, "data", "medicines_raw.csv")
RAW2 = os.path.join(BASE, "data", "market_raw.csv")
OUT = os.path.join(BASE, "data", "medicines.csv")

# Brand -> generic molecule mapping (so the app can suggest generic alternatives)
GENERICS = {
    "Panadol": "Paracetamol", "Panadol Extend": "Paracetamol (SR)",
    "Panadol Extra": "Paracetamol + Caffeine", "Paracetamol": "Paracetamol",
    "Calpol": "Paracetamol (Syrup)", "Disprol": "Paracetamol (Children)",
    "Cetamol Cold": "Paracetamol + Chlorpheniramine", "Nuberol Forte": "Paracetamol + Orphenadrine",
    "Disprin": "Aspirin", "Brufen": "Ibuprofen", "Ibuprofen (Children)": "Ibuprofen (Syrup)",
    "Ponstan": "Mefenamic Acid", "Naproxen": "Naproxen", "Celebrex": "Celecoxib",
    "Amoxil": "Amoxicillin", "Augmentin": "Amoxicillin + Clavulanic Acid",
    "Erythrocin": "Erythromycin", "Azomax": "Azithromycin", "Ciproxin": "Ciprofloxacin",
    "Levoflox": "Levofloxacin", "Cefspan": "Cefixime",
    "Risek": "Omeprazole", "Losec": "Omeprazole", "OMC-D": "Omeprazole + Domperidone",
    "Zantac": "Ranitidine", "Flagyl": "Metronidazole",
    "Entamizole": "Metronidazole + Diloxanide", "Metrogyl Gel": "Metronidazole (Topical)",
    "Zentel": "Albendazole", "Imodium": "Loperamide", "Lomotil": "Diphenoxylate + Atropine",
    "Gravinate": "Dimenhydrinate", "Dologel": "Choline Salicylate (Oral Gel)",
    "Zytee Gel": "Lidocaine + Antiseptic (Oral Gel)",
    "Rigix": "Cetirizine", "Cetirizine": "Cetirizine", "Zyrtec": "Cetirizine",
    "Histazine": "Cetirizine", "Telfast": "Fexofenadine", "Histac": "Fexofenadine",
    "Claritek": "Loratadine", "Clarinase Repetabs": "Loratadine + Pseudoephedrine",
    "Actifed": "Triprolidine + Pseudoephedrine", "Piriton": "Chlorpheniramine",
    "Arinac": "Paracetamol + Pseudoephedrine", "Arinac Forte": "Paracetamol + Pseudoephedrine",
    "Montiget": "Montelukast", "Myteka": "Montelukast",
    "Hydryllin": "Expectorant (Compound)", "Benylin": "Diphenhydramine (Cough Syrup)",
    "Coughnil": "Expectorant (Compound)", "Mucosolvan": "Ambroxol", "Broxol": "Ambroxol",
    "Ventolin": "Salbutamol (Inhaler)",
    "Canesten": "Clotrimazole (Topical)", "Daktarin": "Miconazole (Topical)",
    "Daktarin Gel": "Miconazole (Topical)", "Lamisil Gel": "Terbinafine (Topical)",
    "Terbinafine Gel": "Terbinafine (Topical)", "Candid-B Cream": "Clotrimazole + Beclomethasone (Topical)",
    "Betnovate": "Betamethasone (Topical)", "Betnovate-N Gel": "Betamethasone + Neomycin (Topical)",
    "Dermovate": "Clobetasol (Topical)", "Aczone Gel": "Dapsone (Topical)",
    "Retin-A Gel": "Tretinoin (Topical)", "Silverex Gel": "Silver Sulfadiazine (Topical)",
    "Burnol Gel": "Cetrimide (Topical)", "Zindaclin Gel": "Clindamycin (Topical)",
    "Finac Gel": "Adapalene + Clindamycin (Topical)", "Soframycin": "Framycetin (Topical)",
    "Bactroban": "Mupirocin (Topical)", "Neosporin Ointment": "Neomycin + Bacitracin (Topical)",
    "Polyfax Eye Ointment": "Bacitracin + Polymyxin (Eye)", "Polyfax Skin Ointment": "Bacitracin + Polymyxin (Topical)",
    "Aloe Vera Gel": "Aloe Vera (Topical)", "Emla Gel": "Lidocaine + Prilocaine (Topical)",
    "Dicloran Gel": "Diclofenac (Topical)", "Volini Gel": "Diclofenac (Topical)",
    "Voveran Emulgel": "Diclofenac (Topical)", "Iodex Ultra Gel": "Topical Analgesic (Compound)",
    "Moov Gel": "Topical Analgesic (Herbal)", "Fastum Gel": "Ketoprofen (Topical)",
    "Neurobion": "Vitamin B Complex", "Caviplex": "Vitamin B Complex",
    "ORS Sachets": "Oral Rehydration Salts", "Refresh Eye Gel": "Carmellose Sodium (Eye Gel)",
    "Spasfon": "Phloroglucinol (Antispasmodic)", "Tamsol D": "Tamsulosin + Dutasteride",
    "Diclofenac Sodium": "Diclofenac Sodium", "Cetirizine ": "Cetirizine",
}

# Approximate reference prices (PKR, per strip/bottle) for rows missing price in the dataset
APPROX_PRICES = {
    "Arinac Forte": 75, "Calpol": 130, "ORS Sachets": 25, "Ventolin": 550,
    "Celebrex": 300, "Cefspan": 1000, "Levoflox": 680, "Montiget": 350,
    "Zyrtec": 280, "Telfast": 720, "Betnovate": 250, "Daktarin": 220,
    "Ciproxin": 450, "Neurobion": 250, "Entamizole": 190, "Lomotil": 150,
    "Zantac": 170, "Imodium": 200, "Spasfon": 250, "Daktarin Gel": 260,
}

# Controlled medicine - excluded from the demo dataset
EXCLUDED = {"Rivotril"}

# Additional real, well-known Pakistani brands (reference prices approximate PKR)
EXTRA_MEDICINES = [
    ("Glucophage SR", "Metformin (SR)", "Abbott", "500mg", "Tablet", "Type 2 diabetes (sustained release)", "Yes", 320),
    ("Amaryl", "Glimepiride", "Sanofi", "2mg", "Tablet", "Type 2 diabetes", "Yes", 410),
    ("Januvia", "Sitagliptin", "MSD", "50mg", "Tablet", "Type 2 diabetes (DPP-4 inhibitor)", "Yes", 1350),
    ("Lantus SoloStar", "Insulin Glargine", "Sanofi", "100IU/ml", "Insulin Pen", "Diabetes (long-acting insulin)", "Yes", 4600),
    ("Mixtard 30", "Human Insulin 70/30", "Novo Nordisk", "100IU/ml", "Insulin Vial", "Diabetes (pre-mixed insulin)", "Yes", 1250),
    ("Concor", "Bisoprolol", "Merck", "5mg", "Tablet", "High BP, heart failure", "Yes", 380),
    ("Tenormin", "Atenolol", "AstraZeneca", "50mg", "Tablet", "High BP, angina", "Yes", 240),
    ("Exforge", "Amlodipine + Valsartan", "Novartis", "5mg + 160mg", "Tablet", "High BP (combination)", "Yes", 780),
    ("Lipitor", "Atorvastatin", "Pfizer", "10mg", "Tablet", "High cholesterol", "Yes", 550),
    ("Lasix", "Furosemide", "Sanofi", "40mg", "Tablet", "Fluid retention, high BP", "Yes", 90),
    ("Aldactone", "Spironolactone", "Pfizer", "25mg", "Tablet", "Heart failure, edema", "Yes", 210),
    ("Nexium", "Esomeprazole", "AstraZeneca", "40mg", "Tablet", "Severe acidity, GERD", "Yes", 890),
    ("Tecta", "Pantoprazole", "Pharma Health Pakistan", "40mg", "Tablet", "Acidity, stomach ulcers", "Yes", 210),
    ("Motilium", "Domperidone", "Janssen", "10mg", "Tablet", "Nausea, vomiting, gastric emptying", "Yes", 190),
    ("Singulair", "Montelukast", "MSD", "10mg", "Tablet", "Asthma prevention, allergy", "Yes", 640),
    ("Ventolin Evohaler", "Salbutamol (Inhaler)", "GSK", "100mcg/dose", "Inhaler", "Asthma attack relief", "Yes", 950),
    ("Seretide Diskus", "Salmeterol + Fluticasone", "GSK", "250mcg", "Inhaler", "Asthma maintenance therapy", "Yes", 3200),
    ("Zithromax", "Azithromycin", "Pfizer", "500mg", "Tablet", "Bacterial infections", "Yes", 680),
    ("Tavanic", "Levofloxacin", "Sanofi", "500mg", "Tablet", "Chest and urine infections", "Yes", 720),
    ("Suprax", "Cefixime", "Various", "400mg", "Capsule", "Bacterial infections", "Yes", 950),
    ("Allegra", "Fexofenadine", "Sanofi", "120mg", "Tablet", "Allergy, hay fever", "No", 620),
    ("Avil", "Pheniramine", "Sanofi", "25mg", "Tablet", "Allergy, itching", "No", 60),
    ("Surbex-Z", "Multivitamin + Zinc", "Abbott", "-", "Tablet", "Vitamin deficiency, immunity", "No", 250),
    ("Fefol", "Iron + Folic Acid", "GSK", "150mg + 0.5mg", "Capsule", "Iron deficiency anemia", "No", 340),
    ("Osteocare", "Calcium + Magnesium + Zinc + D3", "Vitabiotics", "-", "Tablet", "Bone health, calcium deficiency", "No", 520),
    ("Eltroxin", "Thyroxine Sodium", "GSK", "50mcg", "Tablet", "Hypothyroidism (thyroid hormone)", "Yes", 180),
    ("Tobrasol", "Tobramycin (Eye Drops)", "Various", "0.3%", "Eye Drops", "Eye infection (bacterial conjunctivitis)", "Yes", 240),
    ("Deltacortril", "Prednisolone", "Pfizer", "5mg", "Tablet", "Inflammation, autoimmune conditions", "Yes", 160),
]

# Better indications for the DRAP-only specialty medicines
DRAP_INDICATIONS = {
    "Glucophage": "Type 2 diabetes (Metformin)",
    "Tofacitinib": "Rheumatoid arthritis (JAK inhibitor)",
    "Lorviqua": "Lung cancer (ALK inhibitor)",
    "Ibrance": "Breast cancer (CDK4/6 inhibitor)",
    "Bilastine": "Allergic rhinitis (Bilastine)",
    "Brufen DS": "Fever and pain (Ibuprofen DS)",
    "Augmentin Syrup": "Bacterial infection (Amoxicillin + Clavulanate)",
    "Combination": "Cold and flu (Paracetamol + Diphenhydramine)",
}


def infer_form(name, raw_form):
    raw_form = raw_form.strip()
    if raw_form and raw_form != "N/A":
        return raw_form
    low = name.lower()
    if "gel" in low:
        return "Topical Gel"
    if "ointment" in low or "cream" in low:
        return "Cream / Ointment"
    return "General"


def main():
    rows_out, seen = [], set()
    with open(RAW1, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            brand = r["Drug Name"].strip()
            if brand in EXCLUDED or brand in seen:
                continue
            price_raw = r["Price"].strip()
            if price_raw.isdigit():
                price, source = int(price_raw), "dataset"
            else:
                price = APPROX_PRICES.get(brand)
                if price is None:
                    continue
                source = "approx"
            rows_out.append({
                "brand_name": brand,
                "generic_name": GENERICS.get(brand, brand),
                "manufacturer": r["Manufacturer"].strip(),
                "strength": r["Strength"].strip(),
                "dosage_form": infer_form(brand, r["Form"]),
                "indication": r["Indication"].strip(),
                "prescription_required": r["Prescription Required"].strip(),
                "reference_price": price,
                "price_source": source,
            })
            seen.add(brand)

    # Cross-check with DRAP MRP rows (kept as extra reference data, printed only)
    drap = []
    with open(RAW2, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["price_type"] == "DRAP_MRP":
                drap.append((r["brand_name"], r["strength"], r["pack_size"], r["price_pkr"]))
    # Add medicines that exist in the official DRAP MRP index but not in dataset 1
    # (real official reference prices - includes chronic + specialty/cancer medicines)
    existing_brands = {r["brand_name"].lower() for r in rows_out}
    rx_special = {"Tofacitinib", "Lorviqua", "Ibrance", "Bilastine"}
    with open(RAW2, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["price_type"] != "DRAP_MRP":
                continue
            brand = "Augmentin Syrup" if r["brand_name"] == "Augmentin" and "syrup" in r["notes"].lower() else r["brand_name"]
            if brand.lower() in existing_brands:
                continue
            if brand == "Augmentin":  # tablet form already present - keep DRAP syrup only
                brand = "Augmentin Syrup"
            if brand.lower() in existing_brands:
                continue
            strength = r["strength"].strip()
            pack = r["pack_size"].strip()
            rows_out.append({
                "brand_name": brand,
                "generic_name": r["generic_name"].strip() or brand,
                "manufacturer": r["manufacturer"].strip() or "Various",
                "strength": strength if strength else pack,
                "dosage_form": "Syrup / Suspension" if "ml" in pack else "Tablet",
                "indication": DRAP_INDICATIONS.get(brand, "Per DRAP MRP index (official reference price)"),
                "prescription_required": "Yes" if brand in rx_special or brand in ("Glucophage", "Augmentin Syrup") else "No",
                "reference_price": float(r["price_pkr"]),
                "price_source": "drap_mrp",
            })
            existing_brands.add(brand.lower())

    # Well-known extra brands (curated reference prices)
    for brand, generic, mfg, strength, form, ind, rx, price in EXTRA_MEDICINES:
        if brand.lower() in existing_brands:
            continue
        rows_out.append({
            "brand_name": brand, "generic_name": generic, "manufacturer": mfg,
            "strength": strength, "dosage_form": form, "indication": ind,
            "prescription_required": rx, "reference_price": float(price),
            "price_source": "curated",
        })
        existing_brands.add(brand.lower())

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
        w.writeheader()
        w.writerows(rows_out)

    print("medicines.csv written:", len(rows_out), "medicines")
    print("DRAP MRP reference rows available:", len(drap))
    for b, s, p, pr in drap[:5]:
        print("  DRAP:", b, s, p, "=", pr, "PKR")


if __name__ == "__main__":
    main()
