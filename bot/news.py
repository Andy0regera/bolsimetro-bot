"""Busca las noticias de dinero del día en Google News (RSS, gratis, sin clave)."""
import urllib.parse

import feedparser

QUERIES = {
    "es": [
        "inflación OR precios OR gasolina OR alquiler",
        "Reserva Federal OR tasas de interés OR hipotecas",
        "dólar OR remesas OR empleo OR salario mínimo",
        "tarjetas de crédito OR seguro social OR impuestos IRS",
    ],
    "en": [
        "inflation OR prices OR gas prices OR rent",
        "Federal Reserve OR interest rates OR mortgage rates",
        "jobs report OR minimum wage OR paychecks",
        "credit cards OR social security OR IRS taxes",
    ],
}

LOCALE = {
    "es": "hl=es-419&gl=US&ceid=US:es-419",
    "en": "hl=en-US&gl=US&ceid=US:en",
}


def fetch_headlines(lang: str, per_query: int = 8) -> list[dict]:
    seen, items = set(), []
    for q in QUERIES[lang]:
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
