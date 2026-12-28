"""Busca las noticias de dinero del día en Google News (RSS, gratis, sin clave)."""
import urllib.parse

import feedparser

QUERIES = {
    "es": [
        "seguro social OR SSI OR medicare OR medicaid",
        "TPS OR asilo OR DACA OR refugiados OR permiso de trabajo OR inmigrantes beneficios",
        "IRS OR impuestos OR reembolso OR multa OR crédito tributario",
        "cupones de alimentos OR SNAP OR cheque de estímulo OR beneficios",
        "renta OR alquiler OR desalojo OR vivienda OR facturas luz",
        "remesas OR tarjetas de crédito OR deudas OR cobros OR estafa",
        "salario mínimo OR empleo OR despidos OR gasolina OR precios",
        "Reserva Federal OR tasas de interés OR inflación",
    ],
    "en": [
        "social security OR SSI OR medicare OR medicaid",
        "IRS OR tax refund OR tax penalty OR tax credit",
        "SNAP OR food stamps OR stimulus check OR benefits",
        "rent OR eviction OR housing OR utility bills",
        "credit cards OR debt OR fees OR scam",
        "minimum wage OR layoffs OR gas prices OR prices",
        "Federal Reserve OR interest rates OR inflation",
    ],
}

LOCALE = {
    "es": "hl=es-419&gl=US&ceid=US:es-419",
    "en": "hl=en-US&gl=US&ceid=US:en",
}


def fetch_headlines(lang: str, per_query: int = 6, extra_queries: list[str] | None = None) -> list[dict]:
    """extra_queries (los temas de la serie del día) van primero, para que sus titulares encabecen la lista."""
    seen, items = set(), []
    for q in list(extra_queries or []) + QUERIES[lang]:
        url = (
            "https://news.google.com/rss/search?q="
            + urllib.parse.quote(f"({q}) when:1d")
            + "&"
            + LOCALE[lang]
        )
        feed = feedparser.parse(url)
        for e in feed.entries[:per_query]:
            title = e.get("title", "").strip()
            key = title.lower()[:80]
            if not title or key in seen:
                continue
            seen.add(key)
            source = e.get("source", {}).get("title", "") if isinstance(e.get("source"), dict) else ""
            items.append(
                {
                    "title": title,
                    "source": source,
                    "link": e.get("link", ""),
                    "published": e.get("published", ""),
                }
            )
    return items
