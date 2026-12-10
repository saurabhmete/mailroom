"""HOLD-OUT synthetic letters (M0, second round). Written AFTER schema/prompt p3 was frozen.

Rule: nothing in schema.py / prompt.py may be changed in response to results on this set; if it exposes a
weakness we log it (decisions.md) and fix it under a new version, then test on yet another set.
Differences from letters_spec.py: other senders and wording, left-aligned sender block, smaller type,
printed minus signs, decoy numbers and dates, "Zustimmungsfiktion" (silence = consent) wording,
and stronger phone-photo degradation (`harsh=True`).
Same conventions as letters_spec.py. Each dict may carry `style`: {"sender_left": bool, "font": int, "harsh": bool}.
"""
from letters_spec import row, RECIPIENT  # noqa: F401  (RECIPIENT re-exported for the renderer)


def pagebreak():
    return ("pagebreak",)


HARSH = {"harsh": True}

HOLDOUT = [
    # H01 utility, credit printed with a MINUS sign and the word "Erstattung"; decoy: last year's figures in prose
    dict(
        id="H01_abrechnung_minus",
        style={"sender_left": True, "font": 21, "harsh": True},
        sender=["Immobilienverwaltung Kranz & Söhne", "Bahnhofstraße 118", "80335 München"],
        place_date="München, den 08.04.2025",
        subject="Heiz- und Nebenkostenabrechnung für den Zeitraum 01.01.2024 – 31.12.2024",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "nachfolgend erhalten Sie die Abrechnung für Ihre Wohneinheit. Zum Vergleich: Im Vorjahr betrugen die Gesamtkosten 3.012,00 € bei Vorauszahlungen von 2.700,00 €.",
            row("Heizkosten", "1.204,15 €"),
            row("Wasserversorgung", "398,60 €"),
            row("Entwässerung", "287,25 €"),
            row("Abfallentsorgung", "172,80 €"),
            row("Winterdienst", "96,40 €"),
            row("Haftpflichtversicherung", "134,75 €"),
            row("Gesamtkosten 2024", "2.293,95 €"),
            row("abzgl. Ihre Vorauszahlungen", "2.400,00 €"),
            row("Erstattung (Differenz)", "-106,05 €"),
            "Den Erstattungsbetrag schreiben wir Ihnen gut. Sollten Sie Einwände gegen die Abrechnung haben, teilen Sie uns diese bitte bis zum 07.04.2026 mit.",
            "Freundliche Grüße",
            "Kranz & Söhne",
        ],
        expected=dict(
            doc_type="utility_statement",
            letter_date="2025-04-08",
            sender="Kranz",
            fields={
                "utility.period_start": "2024-01-01",
                "utility.period_end": "2024-12-31",
                "utility.total_costs_eur": 2293.95,
                "utility.prepayments_eur": 2400.00,
                "utility.balance_eur": 106.05,
                "utility.balance_direction": "credit",
                "utility.line_item_amounts": [96.40, 134.75, 172.80, 287.25, 398.60, 1204.15],
            },
            deadlines=["2026-04-07"],
        ),
    ),
    # H02 utility, owed; decoys: direct-debit date, new prepayment date
    dict(
        id="H02_abrechnung_lastschrift",
        style={"sender_left": False, "font": 22},
        sender=["Stadtwerke Elbtal Wohnen", "Kundenservice", "01067 Dresden"],
        place_date="Dresden, 19.05.2025",
        subject="Ihre Jahresabrechnung Betriebskosten 2024",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "für das Abrechnungsjahr 01.01.2024 bis 31.12.2024 ergibt sich folgende Abrechnung für Ihre Wohnung.",
            row("Wärme und Warmwasser", "1.488,90 €"),
            row("Kaltwasser", "301,20 €"),
            row("Schmutzwasser", "266,40 €"),
            row("Müll", "142,00 €"),
            row("Treppenhausreinigung", "318,50 €"),
            row("Kosten gesamt", "2.517,00 €"),
            row("Ihre Abschläge", "2.280,00 €"),
            row("Ihr Nachzahlungsbetrag", "237,00 €"),
            "Der Nachzahlungsbetrag wird am 05.06.2025 von Ihrem Konto abgebucht, Sie brauchen nichts zu veranlassen. Ab dem 01.07.2025 beträgt Ihr monatlicher Abschlag 215,00 €. Falls Sie der Abrechnung widersprechen möchten, muss uns Ihr Widerspruch bis zum 18.05.2026 vorliegen.",
            "Mit freundlichen Grüßen",
            "Ihr Kundenservice",
        ],
        expected=dict(
            doc_type="utility_statement",
            letter_date="2025-05-19",
            sender="Elbtal",
            fields={
                "utility.period_start": "2024-01-01",
                "utility.period_end": "2024-12-31",
                "utility.total_costs_eur": 2517.00,
                "utility.prepayments_eur": 2280.00,
                "utility.balance_eur": 237.00,
                "utility.balance_direction": "owed",
                "utility.line_item_amounts": [142.00, 266.40, 301.20, 318.50, 1488.90],
            },
            deadlines=["2026-05-18"],
        ),
    ),
    # H03 utility, credit, broken year 01.07.2023-30.06.2024, no objection deadline stated at all
    dict(
        id="H03_abrechnung_ohne_frist",
        style={"sender_left": True, "font": 22},
        sender=["Hausverwaltung Albrecht", "Gartenweg 2", "70173 Stuttgart"],
        place_date="Stuttgart, 14.11.2024",
        subject="Betriebskostenabrechnung 01.07.2023 bis 30.06.2024",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "wir haben die Betriebskosten für den abweichenden Abrechnungszeitraum vom 01.07.2023 bis 30.06.2024 ermittelt.",
            row("Heizung und Warmwasser", "980,00 €"),
            row("Wasser", "244,30 €"),
            row("Abwasser", "198,70 €"),
            row("Müllgebühren", "121,60 €"),
            row("Hauswart", "260,00 €"),
            row("Summe", "1.804,60 €"),
            row("Vorauszahlungen (12 x 160,00 €)", "1.920,00 €"),
            row("Guthaben", "115,40 €"),
            "Das Guthaben wird mit der nächsten Mietzahlung verrechnet. Bei Rückfragen erreichen Sie uns telefonisch Montag bis Freitag von 9 bis 12 Uhr.",
            "Mit freundlichen Grüßen",
            "Hausverwaltung Albrecht",
        ],
        expected=dict(
            doc_type="utility_statement",
            letter_date="2024-11-14",
            sender="Albrecht",
            fields={
                "utility.period_start": "2023-07-01",
                "utility.period_end": "2024-06-30",
                "utility.total_costs_eur": 1804.60,
                "utility.prepayments_eur": 1920.00,
                "utility.balance_eur": 115.40,
                "utility.balance_direction": "credit",
                "utility.line_item_amounts": [121.60, 198.70, 244.30, 260.00, 980.00],
            },
            deadlines=[],
        ),
    ),
    # H04 health: rates with decoy (Pflege 3,6 %), cancellation deadline, effective date differs from deadline
    dict(
        id="H04_kasse_beitragssatz",
        style={"sender_left": True, "font": 22},
        sender=["Techniker Gesundheit Rhein-Main", "Servicezentrum", "60311 Frankfurt"],
        place_date="Frankfurt, 20.11.2025",
        subject="Anpassung Ihres Zusatzbeitragssatzes",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "zum Jahreswechsel verändert sich Ihr Beitrag. Der Beitrag zur Pflegeversicherung (3,6 %) bleibt unverändert.",
            row("Zusatzbeitragssatz bis 31.12.2025", "1,9 %"),
            row("Zusatzbeitragssatz ab 01.01.2026", "2,5 %"),
            "Aufgrund der Erhöhung steht Ihnen ein Sonderkündigungsrecht zu. Wenn Sie davon Gebrauch machen wollen, muss Ihre Kündigung spätestens am 31.01.2026 bei uns eingegangen sein. Bleiben Sie bei uns, ist nichts zu tun.",
            "Mit freundlichen Grüßen",
            "Ihr Servicezentrum",
        ],
        expected=dict(
            doc_type="health_insurance_premium_change",
            letter_date="2025-11-20",
            sender="Techniker",
            fields={
                "health.old_rate": "1,9 %",
                "health.new_rate": "2,5 %",
                "health.effective_date": "2026-01-01",
            },
            deadlines=["2026-01-31"],
        ),
    ),
    # H05 tax, payment; 2 pages; decoys: quarterly prepayment dates; Einspruch given only as a period
    dict(
        id="H05_steuer_vorauszahlung",
        style={"sender_left": True, "font": 22},
        sender=["Finanzamt München-Süd", "Deroystraße 6", "80335 München"],
        place_date="München, 03.09.2025",
        subject="Bescheid über Einkommensteuer 2024 und Vorauszahlungen 2025",
        body=[
            "Steuernummer: 143/231/50014",
            "Sehr geehrter Herr Beispiel,",
            "die Einkommensteuer für 2024 wurde festgesetzt. Unter Anrechnung der geleisteten Zahlungen ergibt sich eine Nachzahlung von 842,15 €. Diese ist bis zum 06.10.2025 zu entrichten.",
            pagebreak(),
            "Vorauszahlungen für 2025 und 2026",
            "Für das laufende Jahr setzen wir vierteljährliche Vorauszahlungen von je 1.150,00 € fest, fällig jeweils am 10.03., 10.06., 10.09. und 10.12.",
            "Rechtsbehelfsbelehrung: Gegen diesen Bescheid ist der Einspruch zulässig. Der Einspruch ist innerhalb eines Monats nach Bekanntgabe des Bescheids einzulegen.",
            "Mit freundlichen Grüßen",
            "Im Auftrag",
        ],
        expected=dict(
            doc_type="tax_notice",
            letter_date="2025-09-03",
            sender="Finanzamt",
            fields={
                "tax.tax_year": 2024,
                "tax.outcome": "payment",
                "tax.amount_eur": 842.15,
            },
            deadlines=["2025-10-06"],
            deadline_pages={"2025-10-06": 1},
        ),
    ),
    # H06 tax, refund with "Erstattung" + minus sign in the table
    dict(
        id="H06_steuer_erstattung_minus",
        style={"sender_left": False, "font": 22, "harsh": True},
        sender=["Finanzamt Leipzig II", "Erich-Zeigner-Allee 1", "04229 Leipzig"],
        place_date="Leipzig, 12.02.2026",
        subject="Einkommensteuerbescheid für 2024",
        body=[
            "Steuernummer: 232/118/04412",
            "Sehr geehrter Herr Beispiel,",
            "Ihre Einkommensteuer für das Jahr 2024 wurde wie folgt festgesetzt.",
            row("Festgesetzte Steuer", "3.940,00 €"),
            row("Bereits entrichtete Vorauszahlungen", "5.015,50 €"),
            row("Abschlusszahlung (-) / Erstattung", "-1.075,50 €"),
            "Der Erstattungsbetrag wird auf das von Ihnen angegebene Konto überwiesen. Einspruch können Sie bis zum 16.03.2026 einlegen.",
            "Mit freundlichen Grüßen",
            "Im Auftrag",
        ],
        expected=dict(
            doc_type="tax_notice",
            letter_date="2026-02-12",
            sender="Finanzamt",
            fields={
                "tax.tax_year": 2024,
                "tax.outcome": "refund",
                "tax.amount_eur": 1075.50,
            },
            deadlines=["2026-03-16"],
        ),
    ),
    # H07 generic: Mahnung; past due date is a decoy, new payment date is the deadline
    dict(
        id="H07_mahnung",
        style={"sender_left": True, "font": 22, "harsh": True},
        sender=["Versandhaus Nordwind GmbH", "Debitorenbuchhaltung", "28195 Bremen"],
        place_date="Bremen, 28.11.2025",
        subject="Zahlungserinnerung zur Rechnung Nr. 4471-2025",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "zu unserer Rechnung vom 14.10.2025 konnten wir bisher keinen Zahlungseingang feststellen. Der Rechnungsbetrag war am 28.10.2025 fällig.",
            row("Offener Rechnungsbetrag", "189,90 €"),
            row("Mahngebühr", "5,00 €"),
            row("Zu zahlen", "194,90 €"),
            "Bitte überweisen Sie den Betrag bis zum 08.12.2025. Danach übergeben wir die Forderung ohne weitere Ankündigung an ein Inkassounternehmen.",
            "Mit freundlichen Grüßen",
            "Nordwind Debitorenbuchhaltung",
        ],
        expected=dict(
            doc_type="generic",
            letter_date="2025-11-28",
            sender="Nordwind",
            fields={},
            deadlines=["2025-12-08"],
        ),
    ),
    # H08 generic: car insurance renewal; cancellation deadline vs. renewal date decoy
    dict(
        id="H08_kfz_verlaengerung",
        style={"sender_left": False, "font": 22},
        sender=["Rheinland Direkt Versicherung", "Kundenservice Kfz", "50668 Köln"],
        place_date="Köln, 02.10.2025",
        subject="Ihre Kfz-Versicherung: Beitrag für das Jahr 2026",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "Ihre Kfz-Haftpflicht- und Teilkaskoversicherung verlängert sich zum 01.01.2026 um ein weiteres Jahr. Ihr neuer Jahresbeitrag beträgt 412,60 € (bisher 389,20 €).",
            "Wegen der Beitragserhöhung können Sie den Vertrag außerordentlich kündigen. Ihre Kündigung muss uns bis zum 30.11.2025 zugehen.",
            "Mit freundlichen Grüßen",
            "Rheinland Direkt Versicherung",
        ],
        expected=dict(
            doc_type="generic",
            letter_date="2025-10-02",
            sender="Rheinland",
            fields={},
            deadlines=["2025-11-30"],
        ),
    ),
    # H09 generic: authority asks for documents, date of the application is a decoy, one real deadline
    dict(
        id="H09_amt_nachreichen",
        style={"sender_left": True, "font": 22},
        sender=["Landratsamt Bodenseekreis", "Wohngeldstelle", "88045 Friedrichshafen"],
        place_date="Friedrichshafen, 20.01.2026",
        subject="Ihr Antrag auf Wohngeld vom 12.01.2026 – fehlende Unterlagen",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "zur Bearbeitung Ihres Antrags benötigen wir noch einen aktuellen Einkommensnachweis der letzten drei Monate sowie eine Kopie Ihres Mietvertrags.",
            "Bitte reichen Sie die Unterlagen bis zum 03.02.2026 bei uns ein. Bei verspäteter Einreichung kann der Antrag abgelehnt werden.",
            "Mit freundlichen Grüßen",
            "Wohngeldstelle",
        ],
        expected=dict(
            doc_type="generic",
            letter_date="2026-01-20",
            sender="Bodenseekreis",
            fields={},
            deadlines=["2026-02-03"],
        ),
    ),
    # H10 generic: Zustimmungsfiktion. Silence = consent unless you object by a date -> that date IS a deadline
    dict(
        id="H10_bank_zustimmungsfiktion",
        style={"sender_left": False, "font": 22, "harsh": True},
        sender=["Volksbank Mittelland eG", "Filiale Hannover-Mitte", "30159 Hannover"],
        place_date="Hannover, 05.01.2026",
        subject="Änderung unserer Preise und Bedingungen für Ihr Girokonto",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "ab dem 01.04.2026 beträgt das monatliche Kontoführungsentgelt 6,90 € (bisher 4,90 €).",
            "Wir gehen davon aus, dass Sie mit der Änderung einverstanden sind, wenn Sie uns Ihre Ablehnung nicht bis zum 31.03.2026 mitteilen. Im Falle einer Ablehnung können beide Seiten die Geschäftsbeziehung kündigen.",
            "Mit freundlichen Grüßen",
            "Ihre Volksbank Mittelland eG",
        ],
        expected=dict(
            doc_type="generic",
            letter_date="2026-01-05",
            sender="Volksbank",
            fields={},
            deadlines=["2026-03-31"],
        ),
    ),
    # H11 generic, 2 pages: date decoy on page 1, the real deadline only on page 2
    dict(
        id="H11_vermieter_2seiten",
        style={"sender_left": True, "font": 22},
        sender=["Rechtsanwälte Brandt & Partner", "Kaiserstraße 40", "76133 Karlsruhe"],
        place_date="Karlsruhe, 16.12.2025",
        subject="Mietangelegenheit Musterstraße 12 – Aufforderung zur Mängelanzeige",
        body=[
            "Sehr geehrter Herr Beispiel,",
            "wir vertreten die Interessen Ihres Vermieters. Unsere Mandantschaft hat bei der Begehung am 03.12.2025 mehrere Mängel an der Wohnung festgestellt.",
            "Dazu zählen Feuchtigkeitsschäden im Badezimmer, ein defekter Rollladen im Wohnzimmer und eine beschädigte Balkontür. Fotos hierzu fügen wir bei.",
            "Die Instandsetzung der Balkontür wurde bereits im Sommer 2025 durch den Vermieter beauftragt, die Arbeiten sind für das erste Quartal vorgesehen.",
            pagebreak(),
            "Wir fordern Sie auf, uns bis zum 09.01.2026 schriftlich mitzuteilen, ob Sie die Schäden selbst verursacht haben und bis wann Sie diese beseitigen werden.",
            "Sollten wir bis zu diesem Zeitpunkt keine Rückmeldung erhalten, behalten wir uns weitere Schritte vor.",
            "Mit freundlichen Grüßen",
            "Brandt & Partner Rechtsanwälte",
        ],
        expected=dict(
            doc_type="generic",
            letter_date="2025-12-16",
            sender="Brandt",
            fields={},
            deadlines=["2026-01-09"],
            deadline_pages={"2026-01-09": 2},
        ),
    ),
]
