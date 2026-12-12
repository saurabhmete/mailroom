"""Invented letters for demos and screenshots: one place that holds what each letter SAYS, used both to draw the page
image (make_letters.py) and to build the extraction a real model would have produced (seed_demo.py).
Everything here is made up: no real person, authority, company or IBAN."""
from dataclasses import dataclass, field
from datetime import date, timedelta

NAME = "Mara Beispiel"
ADDRESS = ["Mara Beispiel", "Lindenallee 12", "12345 Musterstadt"]


def de(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def eur(x: float) -> str:
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " EUR"


@dataclass
class Letter:
    key: str
    status: str                         # needs_review | confirmed | processing | failed
    sender: str
    sender_line: str
    letter_date: date
    ref: str
    subject: str
    body: list[str]
    doc_type: str = "generic"
    accent: tuple = (20, 40, 90)
    summary: str = ""
    deadlines: list = field(default_factory=list)      # (kind, date, description, quote)
    facts: dict = field(default_factory=dict)          # utility / health / tax block, already in schema shape
    blurry: bool = False
    error: str | None = None


def build(today: date) -> list[Letter]:
    L = []
    pay = today + timedelta(days=26)
    L.append(Letter(
        "fahrerlaubnis", "needs_review", "Landratsamt Musterkreis", "Straßenverkehrsamt · Fahrerlaubnisbehörde · Amtsplatz 1 · 12345 Musterstadt",
        today - timedelta(days=3), "Aktenzeichen: FE-2026-004711", "Gebührenbescheid – Praktische Fahrerlaubnisprüfung Klasse B",
        ["Sehr geehrte Frau Beispiel,", "", "Sie haben die theoretische Prüfung für die Fahrerlaubnis der Klasse B bestanden.",
         "Für die Zulassung zur praktischen Prüfung ist eine Gebühr zu entrichten.", "",
         f"Gebühr praktische Prüfung (Klasse B):          {eur(128.01)}", f"Verwaltungsgebühr Prüfungsantrag:                 {eur(43.50)}",
         f"Gesamtbetrag:                                           {eur(171.51)}", "",
         f"Bitte überweisen Sie den Gesamtbetrag bis spätestens {de(pay)} auf folgendes Konto:", "",
         "Empfänger:   Kreiskasse Musterkreis", "IBAN:            DE89 3704 0044 0532 0130 00",
         "Verwendungszweck:   FE-2026-004711 Mara Beispiel", "",
         "Erst nach Zahlungseingang wird Ihr Prüfungstermin bei der Prüfstelle gebucht.", "", "Mit freundlichen Grüßen", "Fahrerlaubnisbehörde Musterkreis"],
        summary="The driving-licence office confirms you passed the theory test and asks you to pay 171,51 EUR (128,01 exam fee plus 43,50 admin fee). "
                "Your practical exam is only booked once the money has arrived, so the payment date decides how soon you can drive.",
        deadlines=[("payment_due", pay, "Pay the 171,51 EUR exam fee to the Kreiskasse.", f"bis spätestens {de(pay)}")]))

    def utility(key, year, status, costs, prepay, usage, sent, direction, accent=(20, 90, 80)):
        total = sum(c for _, c in costs)
        bal = round(abs(total - prepay), 2)
        due = sent + timedelta(days=35)
        lines = [f"{n:<44}{eur(c):>16}" for n, c in costs]
        body = ["Sehr geehrte Frau Beispiel,", "", f"für den Abrechnungszeitraum 01.01.{year} bis 31.12.{year} ergibt sich folgende Abrechnung:", "", *lines,
                f"Gesamtkosten {year}:                               {eur(total)}", f"Ihre Abschläge:                                    {eur(prepay)}",
                (f"Nachzahlung:                                        {eur(bal)}" if direction == "owed" else f"Guthaben:                                           {eur(bal)}"), ""]
        deadlines = []
        if direction == "owed":
            body += [f"Bitte überweisen Sie die Nachzahlung bis zum {de(due)}.", "IBAN: DE02 1203 0000 0000 2020 51 · Verwendungszweck: 700123456", ""]
            deadlines = [("payment_due", due, f"Pay the back payment of {eur(bal)}.", f"bis zum {de(due)}")]
        else:
            body += ["Das Guthaben wird in den nächsten Tagen auf Ihr Konto überwiesen.", ""]
        body += ["Ihr Verbrauch:", "   ".join(f"{n}: {q:,.1f} {u}".replace(",", "X").replace(".", ",").replace("X", ".") for n, q, u in usage), "", "Mit freundlichen Grüßen", "Ihre Stadtwerke Musterstadt"]
        L.append(Letter(
            key, status, "Stadtwerke Musterstadt GmbH", "Kundenservice · Energieweg 3 · 12345 Musterstadt", sent, "Kundennummer: 700123456",
            f"Jahresabrechnung {year} – Strom, Heizung und Wasser", body, "utility_statement", accent,
            summary=(f"Your {year} utility statement comes to {eur(total)} against {eur(prepay)} of prepayments, " +
                     (f"so you owe {eur(bal)}." if direction == "owed" else f"so you get {eur(bal)} back.")),
            deadlines=deadlines,
            facts=dict(year=year, total=total, prepay=prepay, balance=bal, direction=direction, costs=costs, usage=usage)))

    utility("nk2026", 2026, "confirmed", [("Strom (Arbeits- und Grundpreis)", 612.40), ("Heizung / Erdgas", 498.20), ("Wasser und Abwasser", 135.78)],
            1080.0, [("Strom", 2450, "kWh"), ("Erdgas", 9870, "kWh"), ("Wasser", 62.5, "m³")], today - timedelta(days=8), "owed")
    utility("nk2025", 2025, "confirmed", [("Strom (Arbeits- und Grundpreis)", 571.10), ("Heizung / Erdgas", 455.60), ("Wasser und Abwasser", 128.90)],
            1100.0, [("Strom", 2380, "kWh"), ("Erdgas", 10120, "kWh"), ("Wasser", 58.0, "m³")], today - timedelta(days=372), "owed")
    utility("nk2024", 2024, "confirmed", [("Strom (Arbeits- und Grundpreis)", 540.00), ("Heizung / Erdgas", 402.30), ("Wasser und Abwasser", 121.40)],
            1200.0, [("Strom", 2310, "kWh"), ("Erdgas", 9640, "kWh"), ("Wasser", 55.5, "m³")], today - timedelta(days=740), "credit")

    eff = today + timedelta(days=50)
    L.append(Letter(
        "krankenkasse", "confirmed", "Gesundheitskasse Muster", "Mitgliederservice · Kassenstraße 8 · 12345 Musterstadt", today - timedelta(days=14), "Versichertennummer: K123456789",
        "Anpassung Ihres Beitrags", ["Sehr geehrte Frau Beispiel,", "", "wegen gestiegener Ausgaben passen wir Ihren monatlichen Beitrag an.", "",
                                      "Bisheriger Beitrag:                   398,40 EUR", "Neuer Beitrag:                          412,80 EUR", f"Gültig ab:                                {de(eff)}", "",
                                      "Sie haben ein Sonderkündigungsrecht. Eine Kündigung ist nur möglich bis zum Ablauf des Monats, in dem die Anpassung gilt.", "", "Mit freundlichen Grüßen", "Ihre Gesundheitskasse Muster"],
        "health_insurance_premium_change", (110, 60, 40),
        summary="Your health insurer raises the monthly premium from 398,40 EUR to 412,80 EUR from the date shown. You may cancel without notice period before it takes effect.",
        deadlines=[], facts=dict(old="398,40 €", new="412,80 €", effective=eff)))

    obj = today + timedelta(days=19)
    L.append(Letter(
        "finanzamt", "confirmed", "Finanzamt Musterstadt", "Steuerabteilung · Finanzweg 2 · 12345 Musterstadt", today - timedelta(days=11), "Steuernummer: 12/345/67890",
        "Einkommensteuerbescheid 2025", ["Sehr geehrte Frau Beispiel,", "", "die Einkommensteuer für das Jahr 2025 wurde wie folgt festgesetzt:", "",
                                          "Festgesetzte Steuer:                         2.115,80 EUR", "Bereits gezahlt (Vorauszahlungen):           2.800,00 EUR", "Erstattung:                                         684,20 EUR", "",
                                          "Der Erstattungsbetrag wird in den nächsten Tagen überwiesen.", "",
                                          f"Gegen diesen Bescheid können Sie bis zum {de(obj)} Einspruch einlegen.", "", "Mit freundlichen Grüßen", "Im Auftrag"],
        "tax_notice", (60, 60, 60),
        summary="Your 2025 income tax assessment shows a refund of 684,20 EUR. If you disagree with it, you can object in writing until the date shown.",
        deadlines=[("objection", obj, "Last day to file an objection against the assessment.", f"bis zum {de(obj)} Einspruch")],
        facts=dict(year=2025, outcome="refund", amount=684.20)))

    L.append(Letter(
        "hausverwaltung", "processing", "Hausverwaltung Lindenhof", "Verwaltung · Lindenallee 14 · 12345 Musterstadt", today, "Objekt: Lindenallee 12",
        "Einladung zur Eigentümerversammlung", ["Sehr geehrte Damen und Herren,", "", "hiermit laden wir Sie zur ordentlichen Versammlung ein.", "", f"Termin: {de(today + timedelta(days=30))}, 19:00 Uhr", "Ort: Gemeindesaal", "", "Mit freundlichen Grüßen"],
        "generic", (90, 60, 20)))
    L.append(Letter(
        "unleserlich", "failed", "Unbekannt", "", today - timedelta(days=1), "", "Mahnung", ["Sehr geehrte Frau Beispiel,", "", "wir erinnern Sie an die offene Rechnung."],
        "generic", (80, 80, 80), blurry=True,
        error="The letter could not be read: the photo is too blurry. Retake it in better light and upload it again."))
    return L
