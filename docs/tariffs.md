# Russian residential tariff catalog

Verified on 2026-12-28. Records are deliberately partial. They are dated,
category-specific and flat marginal rate scenarios, not a billing calculator.
Every record includes city, region, provider/scope, residential category,
household tier, meter zone, inclusive start/end dates, price (RUB/kWh incl.
VAT per source), document, source URL and verification date.

## Official documents

| City / region | Official source | Included examples |
| --- | --- | --- |
| Saratov / Saratov Oblast | [Committee order 383, 26 Dec 2025](https://g-64.ru/upload/iblock/ba8/s093tzqevtvrtemm995ra1iinihw0oz3.pdf), appendix table 1 rows 1.1–1.2 and 3.1–3.2 | 2026 ordinary urban and installed electric stove without electric heating, three tiers, single and two-zone |
| Moscow | [Order DPR-TR-407/25, 24 Dec 2025](https://www.mos.ru/upload/documents/files/5273/Prikazot24122025_DPR-TR-407_25.pdf) and [DPR-TR-261/26, 30 Nov 2026](https://www.mos.ru/upload/documents/docs/9965/Prikazot30112026_DPR-TR-261_26-uqhz9.pdf) | Ordinary urban 2026/2027, stove/no heating 2027; single and meter zone examples |
| Saint Petersburg | [Committee order 334-r, 24 Dec 2025](https://tarifspb.ru/documents/acts/3729/) | 2026 first household tier, standard/stove without heating, single and two-zone |
| Kazan / Tatarstan | [State committee order 666-17/e-2025, 19 Dec 2025](https://kt.tatarstan.ru/file/pub/pub_4869306.pdf), appendix 1 | 2026 ordinary urban single-rate tiers and first-tier two-zone |
| Novosibirsk / Novosibirsk Oblast | [Department order 671-EE/NPA, 29 Dec 2025](https://www.nskes.ru/upload/uvedomlniya-ob-otklucheniy/prikaz_no_671-ee_npa_ot_29.12.2025.pdf) published by supplier | 2026 ordinary urban single-rate tiers |

Ordinary urban monthly household boundaries in Saratov, Tatarstan and
Novosibirsk: ≤3900, >3900 to 6000, >6000 kWh. Saint Petersburg first tier
for the included non-heating categories: ≤1200 kWh. Special households
(including electric heating, rural eligibility, seasonal or family
exceptions) may have different rates and boundaries. Read the order and
your bill before selecting. No assumption about your provider or meter.

Moscow 2027 is included as a future record until 1 January. No verified 2027
record for the other included cities has been added; expiration makes
that explicit rather than silently extrapolating. The app does not make
network requests to verify or refresh imported data.

## Updating / importing

Use the Tariffs tab → Import JSON. Use this schema, changing all fields to the
actual source. This example is a **format placeholder**, not a real tariff.

```json
{
  "schema_version": 1,
  "records": [
    {
      "id": "your-city-2027-standard-first-single",
      "city": "Your city",
      "region": "Your region",
      "scope": "Your regulated supplier or scope",
      "category": "Your residential category",
      "tier": "Your household range",
      "zone": "Single-rate",
      "start": "2027-01-01",
      "end": "2027-06-30",
      "price": 0.0,
      "document": "Actual document number, date and row",
      "url": "https://example.org/replace-with-official-source",
      "verified": "2026-12-28"
    }
  ]
}
```

Imported IDs must be unique and cannot change existing records. New rates
therefore use new IDs. Review the source before applying. Import is local
and validates structure, dates, price and HTTPS URL; it does not authenticate
the contents or guarantee that an imported rate is official. Imported
records are saved locally. Delete the imported tariff JSON after closing
the app to remove custom records. Expired or future records cannot become
the active sourced scenario, but the user can enter a manual what-if price.

Each selected zone applies to the entire electricity scenario; WattWatch
does not calculate household consumption tiers, monthly brackets, local
time-of-use switching, subsidies, previous invoice rates or other fees.
