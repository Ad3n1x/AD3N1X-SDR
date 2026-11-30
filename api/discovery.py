"""Multi-source discovery providers for AD3N1X SDR.

Geoapify is the preferred local-business source when configured.
OpenStreetMap/Overpass remains the no-key fallback.
Exa provides online company discovery when EXA_API_KEY is configured.
"""
import asyncio
import os
import re
from urllib.parse import urlsplit

import httpx

USER_AGENT = "AD3N1X-SDR/1.0 (public business discovery)"
GEOAPIFY_KEY = os.getenv("GEOAPIFY_API_KEY", "").strip()
EXA_KEY = os.getenv("EXA_API_KEY", "").strip()


def _clean(value, limit=500):
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()[:limit]


def _domain(url):
    try:
        host = (urlsplit(url).hostname or "").lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""


def _dedupe(items):
    output, seen = [], set()
    for item in items:
        website = _domain(item.get("website") or "")
        name = _clean(item.get("name"), 200).casefold()
        location = _clean(item.get("location"), 200).casefold()
        key = ("domain:" + website) if item.get("source_type") == "online" and website else "local:" + name + "|" + location
        if not name or key in seen:
            continue
        seen.add(key)
        item["discovery_sources"] = item.get("discovery_sources") or [item.get("source_type", "local")]
        output.append(item)
    return output


async def _geocode(place, client):
    if GEOAPIFY_KEY:
        try:
            response = await client.get(
                "https://api.geoapify.com/v1/geocode/search",
                params={"text": place, "limit": 1, "format": "json", "apiKey": GEOAPIFY_KEY},
            )
            response.raise_for_status()
            results = response.json().get("results", [])
            if results:
                hit = results[0]
                return float(hit["lat"]), float(hit["lon"]), _clean(hit.get("formatted") or place, 300), "geoapify"
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            pass
    response = await client.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": place, "format": "jsonv2", "limit": 1},
        headers={"User-Agent": USER_AGENT},
    )
    response.raise_for_status()
    results = response.json()
    if not results:
        raise ValueError("Location not found. Try a city, neighbourhood or region.")
    hit = results[0]
    return float(hit["lat"]), float(hit["lon"]), _clean(hit.get("display_name") or place, 300), "nominatim"


def _geoapify_record(feature):
    p = feature.get("properties") or {}
    datasource = p.get("datasource") or {}
    raw = datasource.get("raw") or {}
    name = _clean(p.get("name"), 200)
    if not name:
        return None
    categories = p.get("categories") or []
    category = ", ".join(str(x) for x in categories[:3]) or "business"
    website = p.get("website") or raw.get("website") or raw.get("contact:website") or ""
    email = raw.get("email") or raw.get("contact:email") or p.get("email") or ""
    phone = raw.get("phone") or raw.get("contact:phone") or p.get("phone") or ""
    osm_id = raw.get("osm_id")
    osm_type = raw.get("osm_type") or "node"
    source_url = f"https://www.openstreetmap.org/{osm_type}/{osm_id}" if osm_id else ""
    return {
        "name": name, "category": category, "website": _clean(website, 500) or None,
        "public_contact": _clean(email or phone, 254) or None,
        "location": _clean(p.get("formatted") or p.get("address_line1") or p.get("address_line2"), 300),
        "description": _clean(category, 500), "source_url": source_url,
        "source_type": "local", "discovery_sources": ["geoapify"],
    }


async def _search_geoapify(lat, lon, radius_m, limit, client, category="all"):
    if not GEOAPIFY_KEY:
        return []
    category_map = {
        "retail": "commercial", "wholesale": "commercial",
        "food": "catering", "fashion": "commercial",
        "all": "commercial,office,service,production,catering,healthcare,education,accommodation,leisure",
    }
    categories = category_map.get(category, category_map["all"])
    response = await client.get(
        "https://api.geoapify.com/v2/places",
        params={
            "categories": categories,
            "filter": f"circle:{lon},{lat},{radius_m}",
            "bias": f"proximity:{lon},{lat}",
            "limit": max(1, min(limit, 100)),
            "lang": "en",
            "apiKey": GEOAPIFY_KEY,
        },
    )
    response.raise_for_status()
    features = response.json().get("features", [])
    return _dedupe([record for record in (_geoapify_record(x) for x in features) if record])


async def _search_overpass(lat, lon, radius_m, limit, client, category="all"):
    selectors = {
        "retail": ["shop"], "wholesale": ["shop", "office"],
        "food": ["shop", "amenity"], "fashion": ["shop"],
        "all": ["shop", "office", "craft", "amenity", "healthcare", "tourism", "leisure", "industrial"],
    }.get(category, ["shop", "office", "craft", "amenity", "healthcare", "tourism", "leisure", "industrial"])
    clauses = []
    for key in selectors:
        clauses.append(f'nwr(around:{radius_m},{lat},{lon})["{key}"]["name"];')
    query = "[out:json][timeout:25];(" + "".join(clauses) + ");out center tags;"
    response = await client.post(
        "https://overpass-api.de/api/interpreter",
        content=query,
        headers={"Content-Type": "text/plain", "User-Agent": USER_AGENT},
    )
    response.raise_for_status()
    elements = response.json().get("elements", [])
    records = []
    for element in elements:
        tags = element.get("tags") or {}
        name = _clean(tags.get("name"), 200)
        if not name:
            continue
        category_value = next((tags.get(k) for k in selectors if tags.get(k)), "business")
        email = tags.get("contact:email") or tags.get("email") or ""
        phone = tags.get("contact:phone") or tags.get("phone") or ""
        website = tags.get("contact:website") or tags.get("website") or ""
        address = ", ".join(x for x in (
            tags.get("addr:housenumber"), tags.get("addr:street"),
            tags.get("addr:suburb"), tags.get("addr:city")
        ) if x)
        if not address:
            point = element.get("center") or element
            if point.get("lat") is not None and point.get("lon") is not None:
                address = f"{point.get('lat')},{point.get('lon')}"
        records.append({
            "name": name, "category": _clean(category_value, 120),
            "website": _clean(website, 500) or None,
            "public_contact": _clean(email or phone, 254) or None,
            "location": _clean(address, 300),
            "description": _clean(tags.get("description") or tags.get("brand") or category_value, 500),
            "source_url": f"https://www.openstreetmap.org/{element.get('type')}/{element.get('id')}",
            "source_type": "local", "discovery_sources": ["overpass"],
        })
    return _dedupe(records)[:limit]


async def discover_local_businesses(place, limit=20, radius_km=10, category="all"):
    """Find local businesses; Geoapify first, Overpass fallback."""
    timeout = httpx.Timeout(25, connect=8)
    async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": USER_AGENT}) as client:
        try:
            lat, lon, resolved_place, geocoder = await _geocode(place, client)
        except ValueError as exc:
            return {"results": [], "provider": "none", "geocoder": "none", "place": place, "error": str(exc)}
        except httpx.HTTPError as exc:
            return {"results": [], "provider": "none", "geocoder": "none", "place": place,
                    "error": f"Location lookup failed: {exc.__class__.__name__}"}
        radius_m = max(1000, min(int(radius_km * 1000), 50000))
        if GEOAPIFY_KEY:
            try:
                records = await _search_geoapify(lat, lon, radius_m, limit, client, category)
                if records:
                    return {"results": records[:limit], "provider": "geoapify",
                            "geocoder": geocoder, "place": resolved_place, "count": len(records)}
            except (httpx.HTTPError, ValueError):
                pass
        try:
            records = await _search_overpass(lat, lon, radius_m, limit, client, category)
            return {"results": records[:limit], "provider": "overpass",
                    "geocoder": geocoder, "place": resolved_place, "count": len(records)}
        except httpx.HTTPError as exc:
            return {"results": [], "provider": "overpass", "geocoder": geocoder,
                    "place": resolved_place, "error": f"Local business lookup failed: {exc.__class__.__name__}"}


async def discover_online_companies(offering_profile, place, limit=20, exclude_url=""):
    """Discover likely company websites through Exa's company-focused web search."""
    if not EXA_KEY:
        return {"results": [], "provider": "exa", "configured": False,
                "error": "EXA_API_KEY is not configured."}
    categories = offering_profile.get("ideal_customer_categories") or []
    signals = offering_profile.get("qualifying_signals") or []
    summary = offering_profile.get("offering_summary") or offering_profile.get("product_summary") or ""
    query = (
        "Find the strongest real-world prospective customer companies across the broadest "
        "available market, without restricting discovery to a city, state, radius, or nearby area. "
        "Prioritise companies by evidenced fit with this offering, relevant operational needs, "
        "business activity, and credible public web presence. Ideal customer categories: "
        f"{', '.join(map(str, categories[:8]))}. "
        f"Relevant needs or qualifying signals: {', '.join(map(str, signals[:8]))}. "
        f"Offering: {summary}. Return official company websites, not articles, directory pages or social profiles."
    )
    try:
        from exa_py import Exa
        exa = Exa(api_key=EXA_KEY)
        result = await asyncio.to_thread(
            exa.search, query, num_results=max(1, min(limit, 30)),
            type="auto", category="company", contents={"highlights": True}
        )
        hits = getattr(result, "results", []) or []
        excluded_domain = _domain(exclude_url)
        records = []
        excluded_hosts = {"facebook.com", "instagram.com", "linkedin.com", "x.com", "youtube.com", "wikipedia.org", "yelp.com"}
        for hit in hits:
            url = _clean(getattr(hit, "url", ""), 1000)
            title = _clean(getattr(hit, "title", ""), 200)
            domain = _domain(url)
            if not url or not title or not domain or domain == excluded_domain:
                continue
            if any(domain == x or domain.endswith("." + x) for x in excluded_hosts):
                continue
            highlights = getattr(hit, "highlights", None) or []
            snippet = " ".join(str(x) for x in highlights) if highlights else getattr(hit, "text", "")
            parsed = urlsplit(url)
            website = f"{parsed.scheme or 'https'}://{parsed.netloc}"
            records.append({
                "name": title, "category": "company (web discovery)",
                "website": website, "public_contact": None,
                "location": None, "description": _clean(snippet, 900),
                "source_url": url, "source_type": "online", "discovery_sources": ["exa"],
            })
        return {"results": _dedupe(records)[:limit], "provider": "exa", "configured": True, "count": len(records)}
    except Exception as exc:
        return {"results": [], "provider": "exa", "configured": True,
                "error": f"Online company search failed: {exc.__class__.__name__}"}
