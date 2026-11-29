"""Discovery providers for AD3N1X SDR."""
import os
import httpx

async def discover_local_businesses(place, limit=20, radius_km=10, category="all"):
    return {"results": [], "provider": "overpass", "place": place, "count": 0}

async def discover_online_companies(offering_profile, place, limit=20, exclude_url=""):
    return {"results": [], "provider": "exa", "configured": bool(os.getenv("EXA_API_KEY"))}
