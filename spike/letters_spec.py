"""Synthetic German letters + the answers we expect.

All names, addresses, numbers are invented. `expected` is hand-written ground truth.
Conventions (also used by schema.py / score.py):
  - dates ISO (YYYY-MM-DD); amounts in EUR as floats
  - utility balance_eur is unsigned; balance_direction is 'owed' (tenant pays) or 'credit' (Guthaben)
  - tax: outcome refund|payment, amount_eur is always positive
  - deadlines = dates the letter itself states that the reader must act by.
    Dates that are only effective dates / past dates are NOT deadlines.
"""

RECIPIENT = ["Herrn Arjun Beispiel", "Musterstraße 12", "10115 Berlin"]


def row(a, b):
    return ("row", a, b)


LETTERS = [
    # 01 utility, credit, objection deadline stated
    dict(
        id="L01_nebenkosten_guthaben",
        sender=["Hausverwaltung Müller GmbH", "Lindenallee 4", "10117 Berlin"],
        place_date="Berlin, 15.03.2025",
        subject="Betriebskostenabrechnung 01.01.2024 bis 31.12.2024",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "anbei erhalten Sie die Abrechnung der Betriebskosten für Ihre Wohnung Musterstraße 12, 2. OG links, für den Abrechnungszeitraum 01.01.2024 bis 31.12.2024.",
            row("Heizung (Verbrauch 9.870 kWh)", "812,40 €"),
            row("Wasser/Abwasser", "356,20 €"),
            row("Müllabfuhr", "148,90 €"),
            row("Hausmeister", "301,50 €"),
            row("Gebäudeversicherung", "265,80 €"),
            row("Allgemeinstrom", "94,30 €"),
            row("Grundsteuer", "205,50 €"),
            row("Gesamtkosten", "2.184,60 €"),
            row("Ihre Vorauszahlungen (12 x 200,00 €)", "2.400,00 €"),
            row("Guthaben zu Ihren Gunsten", "215,40 €"),
            "Das Guthaben überweisen wir Ihnen in den kommenden Wochen auf das bekannte Konto. Einwendungen gegen diese Abrechnung können Sie bis zum 31.03.2026 schriftlich geltend machen.",
            "Mit freundlichen Grüßen",
            "Hausverwaltung Müller GmbH",
        ],
        expected=dict(
            doc_type="utility_statement",
            letter_date="2025-03-15",
            sender="Müller",
            fields={
                "utility.period_start": "2024-01-01",
                "utility.period_end": "2024-12-31",
                "utility.total_costs_eur": 2184.60,
                "utility.prepayments_eur": 2400.00,
                "utility.balance_eur": 215.40,
                "utility.balance_direction": "credit",
                "utility.line_item_amounts": [94.30, 148.90, 205.50, 265.80, 301.50, 356.20, 812.40],
            },
            deadlines=["2026-03-31"],
        ),
    ),
    # 02 utility, owed, trap: prepayment-change date is NOT a deadline
    dict(
        id="L02_nebenkosten_nachzahlung",
        sender=["Wohnungsbau Nordstadt eG", "Am Hafen 9", "20457 Hamburg"],
        place_date="Hamburg, 31.01.2025",
        subject="Nebenkostenabrechnung 2023",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "für den Zeitraum 01.01.2023 bis 31.12.2023 haben wir die Nebenkosten für Ihre Wohnung abgerechnet.",
            row("Heizung", "1.102,30 €"),
            row("Wasser", "421,00 €"),
            row("Müllabfuhr", "176,40 €"),
            row("Aufzug", "389,70 €"),
            row("Hausreinigung", "512,60 €"),
            row("Versicherungen", "288,10 €"),
            row("Summe der Kosten", "2.890,10 €"),
            row("Geleistete Vorauszahlungen", "2.640,00 €"),
            row("Nachzahlung", "250,10 €"),
            "Bitte überweisen Sie den Nachzahlungsbetrag bis spätestens 28.02.2025 auf unser Konto. Ihre monatliche Vorauszahlung erhöht sich ab 01.04.2025 auf 235,00 €.",
            "Mit freundlichen Grüßen",
            "Wohnungsbau Nordstadt eG",
        ],
        expected=dict(
            doc_type="utility_statement",
            letter_date="2025-01-31",
            sender="Nordstadt",
            fields={
                "utility.period_start": "2023-01-01",
                "utility.period_end": "2023-12-31",
                "utility.total_costs_eur": 2890.10,
                "utility.prepayments_eur": 2640.00,
                "utility.balance_eur": 250.10,
                "utility.balance_direction": "owed",
                "utility.line_item_amounts": [176.40, 288.10, 389.70, 421.00, 512.60, 1102.30],
            },
            deadlines=["2025-02-28"],
        ),
    ),
    # 03 health: Zusatzbeitrag change, special cancellation deadline
    dict(
        id="L03_kasse_zusatzbeitrag",
        sender=["Nordlicht Krankenkasse", "Postfach 1020", "24103 Kiel"],
        place_date="Kiel, 02.12.2024",
        subject="Änderung Ihres Zusatzbeitrags zum 01.01.2025",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "Mitgliedsnummer: A123456789",
            "unser Verwaltungsrat hat beschlossen, den Zusatzbeitrag anzupassen.",
            row("Bisheriger Zusatzbeitrag", "1,70 %"),
            row("Neuer Zusatzbeitrag ab 01.01.2025", "2,29 %"),
            "Wegen dieser Erhöhung haben Sie ein Sonderkündigungsrecht. Ihre Kündigung muss bis zum 31.01.2025 bei uns eingehen. Möchten Sie bei uns versichert bleiben, müssen Sie nichts weiter tun.",
            "Mit freundlichen Grüßen",
            "Ihre Nordlicht Krankenkasse",
        ],
        expected=dict(
            doc_type="health_insurance_premium_change",
            letter_date="2024-12-02",
            sender="Nordlicht",
            fields={
                "health.old_rate": "1,70 %",
                "health.new_rate": "2,29 %",
                "health.effective_date": "2025-01-01",
            },
            deadlines=["2025-01-31"],
        ),
    ),
    # 04 health: PKV monthly premium, direct debit date is NOT a deadline
    dict(
        id="L04_pkv_beitragsanpassung",
        sender=["Alpenschutz Privatversicherung AG", "Sendlinger Str. 30", "80331 München"],
        place_date="München, 05.01.2025",
        subject="Beitragsanpassung Ihrer Krankenversicherung",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "Versicherungsnummer: PKV-77-004213",
            "aufgrund gestiegener Leistungsausgaben müssen wir Ihren Beitrag anpassen.",
            row("Bisheriger Monatsbeitrag", "412,80 €"),
            row("Neuer Monatsbeitrag ab 01.03.2025", "458,35 €"),
            "Der neue Beitrag wird erstmals am 03.03.2025 per Lastschrift eingezogen. Sie können Ihren Vertrag aufgrund der Anpassung bis zum 28.02.2025 kündigen.",
            "Mit freundlichen Grüßen",
            "Alpenschutz Privatversicherung AG",
        ],
        expected=dict(
            doc_type="health_insurance_premium_change",
            letter_date="2025-01-05",
            sender="Alpenschutz",
            fields={
                "health.old_rate": "412,80 €",
                "health.new_rate": "458,35 €",
                "health.effective_date": "2025-03-01",
            },
            deadlines=["2025-02-28"],
        ),
    ),
    # 05 tax: refund, Einspruch end date stated explicitly
    dict(
        id="L05_steuerbescheid_erstattung",
        sender=["Finanzamt Berlin-Mitte", "Neue Jakobstraße 6", "10179 Berlin"],
        place_date="Berlin, 18.06.2025",
        subject="Einkommensteuerbescheid 2023",
        body=[
            "Steuernummer: 12/345/67890",
            "Sehr geehrter Herr Beispiel,",
            "Ihre Einkommensteuer für das Jahr 2023 wurde wie folgt festgesetzt.",
            row("Festgesetzte Einkommensteuer", "3.412,00 €"),
            row("Bereits geleistete Vorauszahlungen", "4.660,00 €"),
            row("Erstattungsbetrag", "1.248,00 €"),
            "Der Erstattungsbetrag wird in den nächsten Tagen auf Ihr Konto überwiesen.",
            "Rechtsbehelfsbelehrung: Gegen diesen Bescheid können Sie Einspruch einlegen. Die Einspruchsfrist endet am 21.07.2025.",
            "Mit freundlichen Grüßen",
            "Im Auftrag",
        ],
        expected=dict(
            doc_type="tax_notice",
            letter_date="2025-06-18",
            sender="Finanzamt",
            fields={
                "tax.tax_year": 2023,
                "tax.outcome": "refund",
                "tax.amount_eur": 1248.00,
            },
            deadlines=["2025-07-21"],
        ),
    ),
    # 06 tax: payment due; Einspruch period given only as "one month" -> must NOT be computed
    dict(
        id="L06_steuerbescheid_nachzahlung",
        sender=["Finanzamt Hamburg-Nord", "Borsteler Chaussee 45", "22453 Hamburg"],
        place_date="Hamburg, 13.08.2024",
        subject="Einkommensteuerbescheid 2022",
        body=[
            "Steuernummer: 41/222/33445",
            "Sehr geehrter Herr Beispiel,",
            "Ihre Einkommensteuer für das Jahr 2022 wurde wie folgt festgesetzt.",
            row("Festgesetzte Einkommensteuer", "5.264,50 €"),
            row("Bereits geleistete Vorauszahlungen", "4.500,00 €"),
            row("Nachzahlung", "764,50 €"),
            "Bitte zahlen Sie den Nachzahlungsbetrag bis zum 16.09.2024.",
            "Rechtsbehelfsbelehrung: Gegen diesen Bescheid ist der Einspruch zulässig. Er ist innerhalb eines Monats nach Bekanntgabe des Bescheids einzulegen.",
            "Mit freundlichen Grüßen",
            "Im Auftrag",
        ],
        expected=dict(
            doc_type="tax_notice",
            letter_date="2024-08-13",
            sender="Finanzamt",
            fields={
                "tax.tax_year": 2022,
                "tax.outcome": "payment",
                "tax.amount_eur": 764.50,
            },
            deadlines=["2024-09-16"],
        ),
    ),
    # 07 generic: city registration, document request with date
    dict(
        id="L07_buergeramt_unterlage",
        sender=["Bezirksamt Berlin-Mitte", "Bürgeramt / Meldebehörde", "Mathilde-Jacob-Platz 1", "10551 Berlin"],
        place_date="Berlin, 17.04.2025",
        subject="Ihre Anmeldung vom 14.04.2025",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "bei der Bearbeitung Ihrer Anmeldung haben wir festgestellt, dass die Wohnungsgeberbestätigung fehlt.",
            "Bitte reichen Sie die Bestätigung Ihres Vermieters bis zum 05.05.2025 bei uns ein. Andernfalls kann Ihre Anmeldung nicht abgeschlossen werden.",
            "Mit freundlichen Grüßen",
            "Bezirksamt Mitte",
        ],
        expected=dict(
            doc_type="generic",
            letter_date="2025-04-17",
            sender="Bezirksamt",
            fields={},
            deadlines=["2025-05-05"],
        ),
    ),
    # 08 generic: bank, informational, NO deadline
    dict(
        id="L08_bank_info_keine_frist",
        sender=["Hanseatische Direktbank AG", "Kundenservice", "20095 Hamburg"],
        place_date="Hamburg, 02.06.2025",
        subject="Information zu Ihrem Girokonto",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "wir möchten Sie darüber informieren, dass sich zum 01.07.2025 die monatliche Kontoführungsgebühr für Ihr Girokonto von 0,00 € auf 3,90 € ändert.",
            "Sie müssen nichts weiter veranlassen. Details finden Sie in unserem Preis- und Leistungsverzeichnis.",
            "Mit freundlichen Grüßen",
            "Ihre Hanseatische Direktbank",
        ],
        expected=dict(
            doc_type="generic",
            letter_date="2025-06-02",
            sender="Direktbank",
            fields={},
            deadlines=[],
        ),
    ),
    # 09 generic: energy price change, special cancellation until a date; past date distractor
    dict(
        id="L09_strom_preisanpassung",
        sender=["Stadtwerke Elbe Energie GmbH", "Energieplatz 1", "21073 Hamburg"],
        place_date="Hamburg, 28.03.2025",
        subject="Preisanpassung Ihres Stromtarifs",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "Ihre letzte Jahresabrechnung haben wir am 15.03.2025 versendet. Zum 01.05.2025 passen wir den Arbeitspreis Ihres Tarifs von 31,20 ct/kWh auf 34,80 ct/kWh an.",
            "Sie haben das Recht, Ihren Vertrag bis zum 30.04.2025 ohne Einhaltung einer Frist zu kündigen.",
            "Mit freundlichen Grüßen",
            "Stadtwerke Elbe Energie GmbH",
        ],
        expected=dict(
            doc_type="generic",
            letter_date="2025-03-28",
            sender="Elbe Energie",
            fields={},
            deadlines=["2025-04-30"],
        ),
    ),
    # 10 utility, odd billing period, credit, objection deadline
    dict(
        id="L10_nebenkosten_gebrochenes_jahr",
        sender=["Immobilien Krause & Söhne", "Marktplatz 3", "50667 Köln"],
        place_date="Köln, 20.10.2024",
        subject="Betriebskostenabrechnung 01.07.2023 - 30.06.2024",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "für den Abrechnungszeitraum 01.07.2023 bis 30.06.2024 ergibt sich folgende Abrechnung.",
            row("Heizkosten", "590,20 €"),
            row("Wasserversorgung", "233,15 €"),
            row("Müllentsorgung", "120,00 €"),
            row("Hausmeisterdienst", "210,30 €"),
            row("Gartenpflege", "98,00 €"),
            row("Allgemeinstrom", "61,00 €"),
            row("Gebäudeversicherung", "200,00 €"),
            row("Gesamtkosten", "1.512,65 €"),
            row("Vorauszahlungen", "1.600,00 €"),
            row("Guthaben", "87,35 €"),
            "Einwendungen gegen die Abrechnung sind bis zum 30.06.2025 möglich.",
            "Mit freundlichen Grüßen",
            "Immobilien Krause & Söhne",
        ],
        expected=dict(
            doc_type="utility_statement",
            letter_date="2024-10-20",
            sender="Krause",
            fields={
                "utility.period_start": "2023-07-01",
                "utility.period_end": "2024-06-30",
                "utility.total_costs_eur": 1512.65,
                "utility.prepayments_eur": 1600.00,
                "utility.balance_eur": 87.35,
                "utility.balance_direction": "credit",
                "utility.line_item_amounts": [61.00, 98.00, 120.00, 200.00, 210.30, 233.15, 590.20],
            },
            deadlines=["2025-06-30"],
        ),
    ),
]


def pagebreak():
    return ("pagebreak",)


# ---- multi-page letters (decision 005) -------------------------------------------------------------
LETTERS += [
    # 11: utility statement, table continues on page 2; totals, payment due and objection deadline only on page 2
    dict(
        id="L11_nebenkosten_2seiten",
        sender=["Verwaltung Weber Immobilien GmbH", "Königsallee 21", "40212 Düsseldorf"],
        place_date="Düsseldorf, 10.04.2025",
        subject="Betriebskostenabrechnung 01.01.2024 bis 31.12.2024",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "anbei erhalten Sie die Abrechnung der Betriebskosten für Ihre Wohnung Musterstraße 12 für den Abrechnungszeitraum 01.01.2024 bis 31.12.2024. Ihre Zahlungen bis zum 31.12.2024 wurden vollständig berücksichtigt.",
            "Die Kosten wurden nach den im Mietvertrag vereinbarten Schlüsseln auf die Wohnungen verteilt. Die Einzelpositionen entnehmen Sie der folgenden Aufstellung.",
            row("Heizung", "1.345,60 €"),
            row("Warmwasser", "512,30 €"),
            row("Kaltwasser", "287,45 €"),
            row("Abwasser", "301,10 €"),
            row("Müllabfuhr", "164,80 €"),
            row("Straßenreinigung", "58,90 €"),
            row("Hausreinigung", "623,40 €"),
            row("Gartenpflege", "187,00 €"),
            row("Hausmeister", "402,25 €"),
            pagebreak(),
            row("Aufzug", "355,70 €"),
            row("Allgemeinstrom", "118,60 €"),
            row("Gebäudeversicherung", "276,35 €"),
            row("Grundsteuer", "244,90 €"),
            row("Kabelanschluss", "143,40 €"),
            row("Summe der umlagefähigen Kosten", "5.021,75 €"),
            row("Ihre Vorauszahlungen (12 x 385,00 €)", "4.620,00 €"),
            row("Nachzahlung", "401,75 €"),
            "Bitte überweisen Sie den Nachzahlungsbetrag bis spätestens 15.05.2025 auf das Ihnen bekannte Konto. Einwendungen gegen diese Abrechnung können Sie bis zum 10.04.2026 schriftlich geltend machen.",
            "Mit freundlichen Grüßen",
            "Verwaltung Weber Immobilien GmbH",
        ],
        expected=dict(
            doc_type="utility_statement",
            letter_date="2025-04-10",
            sender="Weber",
            fields={
                "utility.period_start": "2024-01-01",
                "utility.period_end": "2024-12-31",
                "utility.total_costs_eur": 5021.75,
                "utility.prepayments_eur": 4620.00,
                "utility.balance_eur": 401.75,
                "utility.balance_direction": "owed",
                "utility.line_item_amounts": [58.90, 118.60, 143.40, 164.80, 187.00, 244.90, 276.35, 287.45,
                                              301.10, 355.70, 402.25, 512.30, 623.40, 1345.60],
            },
            deadlines=["2025-05-15", "2026-04-10"],
            deadline_pages={"2025-05-15": 2, "2026-04-10": 2},
        ),
    ),
    # 12: tax notice over 3 pages; payment due + Einspruch end only on page 3, past date as distractor on page 2
    dict(
        id="L12_steuerbescheid_3seiten",
        sender=["Finanzamt Köln-Mitte", "Am Gleisdreieck 3", "50667 Köln"],
        place_date="Köln, 22.07.2025",
        subject="Einkommensteuerbescheid 2023",
        body=[
            "Steuernummer: 214/5678/9012",
            "Sehr geehrter Herr Beispiel,",
            "auf Grundlage Ihrer Steuererklärung wurde die Einkommensteuer für das Jahr 2023 wie folgt festgesetzt.",
            row("Festgesetzte Einkommensteuer", "6.592,30 €"),
            row("Bereits geleistete Vorauszahlungen", "5.500,00 €"),
            row("Verbleibender Nachzahlungsbetrag", "1.092,30 €"),
            pagebreak(),
            "Erläuterungen zum Bescheid",
            "Die Festsetzung beruht auf den Angaben in Ihrer Einkommensteuererklärung vom 14.03.2025. Abweichungen von der Erklärung sind in den folgenden Hinweisen aufgeführt.",
            "Aufwendungen für Fahrten zwischen Wohnung und erster Tätigkeitsstätte wurden mit der Entfernungspauschale berücksichtigt. Belege für Werbungskosten, die den Pauschbetrag übersteigen, haben Sie eingereicht und sie wurden anerkannt, soweit sie nachgewiesen waren.",
            "Sonderausgaben und außergewöhnliche Belastungen wurden im beantragten Umfang berücksichtigt. Kosten, für die keine Nachweise vorlagen, konnten nicht angesetzt werden. Eine Berechnung der anerkannten Beträge können Sie den Anlagen entnehmen.",
            "Der Solidaritätszuschlag und gegebenenfalls die Kirchensteuer wurden gesondert berechnet und sind im festgesetzten Betrag nicht enthalten, soweit sie nicht ausdrücklich ausgewiesen sind.",
            pagebreak(),
            "Zahlungsaufforderung und Rechtsbehelfsbelehrung",
            "Bitte zahlen Sie den Nachzahlungsbetrag bis zum 25.08.2025. Bei Zahlung nach diesem Termin fallen Säumniszuschläge an.",
            "Gegen diesen Bescheid können Sie Einspruch einlegen. Die Einspruchsfrist endet am 26.08.2025. Der Einspruch ist schriftlich oder elektronisch beim Finanzamt einzureichen.",
            "Mit freundlichen Grüßen",
            "Im Auftrag",
        ],
        expected=dict(
            doc_type="tax_notice",
            letter_date="2025-07-22",
            sender="Finanzamt",
            fields={
                "tax.tax_year": 2023,
                "tax.outcome": "payment",
                "tax.amount_eur": 1092.30,
            },
            deadlines=["2025-08-25", "2025-08-26"],
            deadline_pages={"2025-08-25": 3, "2025-08-26": 3},
        ),
    ),
]
