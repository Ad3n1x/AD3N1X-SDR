import os, json, uuid
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import quote
import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.errors import PyMongoError

load_dotenv()
ADMIN_KEY = os.getenv("ADMIN_API_KEY", "")
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
ORIGINS = [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "http://localhost:8000").split(",") if x.strip()]

app = FastAPI(title="AD3N1X SDR API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET","POST","PATCH","DELETE","OPTIONS"], allow_headers=["Content-Type","X-Admin-Key"])

class Discover(BaseModel):
    place: str = Field(min_length=2, max_length=120)
    category: str = "all"
    limit: int = Field(default=20, ge=1, le=30)

class Prospect(BaseModel):
    name: str
    category: Optional[str] = None
    website: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None
    public_contact: Optional[str] = None
    source_url: Optional[str] = None

class ProspectBody(BaseModel):
    prospect: Prospect

class DraftBody(BaseModel):
    prospect: Prospect
    channel: str = "email"
    tone: str = "professional and concise"
    sender_name: str = "QuickCart team"

class EmailSendBody(BaseModel):
    recipient: str = Field(min_length=5, max_length=254)
    subject: str = Field(min_length=3, max_length=180)
    message: str = Field(min_length=10, max_length=12000)
    approved: bool = False

def escape_html(value):
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;"))

def auth(key):
    if not ADMIN_KEY:
        raise HTTPException(503, "API setup incomplete: ADMIN_API_KEY is missing.")
    if key != ADMIN_KEY:
        raise HTTPException(401, "Invalid admin key.")

@app.get("/")
def home():
    return {"service":"AD3N1X SDR API","status":"ok","human_approval_required":True}

@app.get("/health")
def health():
    return {"status":"healthy","ai_configured":bool(GEMINI_KEY)}

async def ask_gemini(prompt):
    if not GEMINI_KEY:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{quote(MODEL)}:generateContent?key={quote(GEMINI_KEY)}"
    body = {"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"temperature":0.3,"responseMimeType":"application/json"}}
    try:
        async with httpx.AsyncClient(timeout=35) as client:
            response = await client.post(url,json=body)
            response.raise_for_status()
            raw = response.json()["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(raw)
    except Exception:
        return None


@app.post("/send-email")
async def send_email(data: EmailSendBody, x_admin_key: Optional[str] = Header(None)):
    auth(x_admin_key)
    if not data.approved:
        raise HTTPException(400, "Review and approve this individual draft before sending.")
    recipient = data.recipient.strip()
    if not __import__("re").fullmatch(r"[^\\s@]+@[^\\s@]+\\.[^\\s@]+", recipient):
        raise HTTPException(400, "The prospect does not have a valid public email address.")
    brevo_key = os.getenv("BREVO_API_KEY", "").strip()
    from_email = os.getenv("BREVO_FROM_EMAIL", "").strip()
    from_name = os.getenv("BREVO_FROM_NAME", "AD3N1X SDR").strip()
    if not brevo_key or not from_email:
        raise HTTPException(503, "Brevo is not configured. Add BREVO_API_KEY and BREVO_FROM_EMAIL to the Render environment.")
    html = "<!doctype html><html><body style='font-family:Arial,sans-serif;line-height:1.6;color:#17231d'>" + "<p>" + escape_html(data.message).replace("\\n", "</p><p>") + "</p></body></html>"
    payload = {"sender":{"name":from_name,"email":from_email},"to":[{"email":recipient}],
               "subject":data.subject.strip(),"textContent":data.message,"htmlContent":html}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post("https://api.brevo.com/v3/smtp/email",
                headers={"accept":"application/json","api-key":brevo_key,"content-type":"application/json"},
                json=payload)
        result = response.json() if response.content else {}
        if not response.is_success:
            raise HTTPException(response.status_code if response.status_code < 500 else 502,
                                result.get("message") or "Brevo rejected the email.")
        if not result.get("messageId"):
            raise HTTPException(502, "Brevo did not confirm acceptance of the email.")
        return {"status":"accepted_by_brevo","messageId":result["messageId"],"recipient":recipient}
    except HTTPException:
        raise
    except httpx.TimeoutException:
        raise HTTPException(504, "Brevo email request timed out.")
    except httpx.HTTPError:
        raise HTTPException(502, "Could not reach Brevo email service.")

@app.post("/discover")
async def discover(data: Discover, x_admin_key: Optional[str] = Header(None)):
    auth(x_admin_key)
    headers={"User-Agent":"AD3N1X-SDR/1.0 (public business discovery)"}
    async with httpx.AsyncClient(timeout=25,headers=headers) as client:
        geo=await client.get("https://nominatim.openstreetmap.org/search",params={"q":data.place,"format":"jsonv2","limit":1})
        geo.raise_for_status()
        locations=geo.json()
        if not locations:
            raise HTTPException(404,"Location not found. Try a city or region.")
        lat,lon=locations[0]["lat"],locations[0]["lon"]
        filters={
          "all":f'nwr(around:10000,{lat},{lon})["shop"];nwr(around:10000,{lat},{lon})["office"];nwr(around:10000,{lat},{lon})["craft"];',
          "retail":f'nwr(around:10000,{lat},{lon})["shop"];',
          "wholesale":f'nwr(around:10000,{lat},{lon})["wholesale"];',
          "food":f'nwr(around:10000,{lat},{lon})["shop"~"supermarket|convenience|bakery|butcher"];',
          "fashion":f'nwr(around:10000,{lat},{lon})["shop"~"clothes|shoes|jewelry"];'
        }
        query="[out:json][timeout:20];("+filters.get(data.category,filters["all"])+");out center tags;"
        result=await client.post("https://overpass-api.de/api/interpreter",content=query,headers={"Content-Type":"text/plain"})
        result.raise_for_status()
        elements=result.json().get("elements",[])
    leads=[]; seen=set()
    for el in elements:
        tags=el.get("tags",{}); name=tags.get("name")
        if not name or name.casefold() in seen: continue
        seen.add(name.casefold())
        leads.append({"name":name,"category":tags.get("shop") or tags.get("office") or tags.get("craft") or "business",
          "website":tags.get("website") or tags.get("contact:website"),
          "public_contact":tags.get("contact:email") or tags.get("contact:phone") or tags.get("phone"),
          "location":", ".join(x for x in [tags.get("addr:street"),tags.get("addr:city",data.place)] if x),
          "description":tags.get("description") or tags.get("brand"),
          "source_url":f"https://www.openstreetmap.org/{el.get('type')}/{el.get('id')}"})
        if len(leads)>=data.limit: break
    return {"count":len(leads),"place":data.place,"results":leads,"notice":"Public map listings only. Verify details before contact."}

@app.post("/qualify")
async def qualify(data: ProspectBody, x_admin_key: Optional[str] = Header(None)):
    auth(x_admin_key); p=data.prospect.model_dump()
    prompt=f"""Qualify this business for QuickCart, a WhatsApp-first commerce platform for businesses selling products. Use only evidence supplied; do not invent facts. Score 0-100. Product retailers, merchants, distributors and consumer brands are stronger fits. Company size alone is not a positive signal. Return JSON with score, fit (high/medium/low), reasons (array), unknowns (array), next_step. Prospect: {json.dumps(p)}"""
    result=await ask_gemini(prompt)
    if result: return {"mode":"gemini",**result}
    cat=(p.get("category") or "").lower(); desc=(p.get("description") or "").lower()
    terms=["retail","shop","clothes","supermarket","market","trade","wholesale","fashion","bakery","jewelry","shoes","convenience","food"]
    matches=[t for t in terms if t in cat or t in desc]
    score=min(90,35+12*len(set(matches))+(8 if p.get("website") else 0))
    return {"mode":"rules","score":score,"fit":"high" if score>=70 else "medium" if score>=50 else "low",
      "reasons":["Public business listing found."]+([f"Commerce signals: {', '.join(sorted(set(matches)))}"] if matches else ["No clear product-selling signal found."]),
      "unknowns":[x for x,v in [("Website missing",p.get("website")),("Product range unknown",p.get("description")),("Public contact missing",p.get("public_contact"))] if not v],
      "next_step":"Verify product sales and current ordering channels before outreach."}

@app.post("/research")
async def research(data: ProspectBody, x_admin_key: Optional[str] = Header(None)):
    auth(x_admin_key); p=data.prospect.model_dump()
    result=await ask_gemini(f"""Prepare a concise prospect research brief for QuickCart. Use only supplied facts; label assumptions and never invent people, products, revenue or pain points. Return JSON with summary, observed_signals, possible_quickcart_value, questions_to_verify. Prospect: {json.dumps(p)}""")
    if result: return {"mode":"gemini",**result}
    return {"mode":"basic","summary":f"{p['name']} is listed as {p.get('category') or 'a business'} in {p.get('location') or 'an unspecified location'}.",
      "observed_signals":[x for x in [p.get("website"),p.get("description"),p.get("public_contact")] if x],
      "possible_quickcart_value":["If it sells physical products, QuickCart may help organize WhatsApp-first product enquiries and orders."],
      "questions_to_verify":["Does it sell physical products?","Does it receive orders through WhatsApp?","Who is the appropriate business contact?"]}

@app.post("/draft")
async def draft(data: DraftBody, x_admin_key: Optional[str] = Header(None)):
    auth(x_admin_key); p=data.prospect.model_dump()
    prompt=f"""Write a short first-contact {data.channel} for QuickCart, a WhatsApp-first commerce tool. Personalize only from supplied facts. Do not invent a pain point, contact name, result, feature or relationship. Be respectful and low-pressure. Tone: {data.tone}. Sender: {data.sender_name}. Prospect: {json.dumps(p)}. Return JSON with subject, message, personalization_basis, claims_to_verify."""
    result=await ask_gemini(prompt)
    if result: return {"mode":"gemini","status":"draft_only",**result}
    return {"mode":"template","status":"draft_only","subject":f"Question for {p['name']}",
      "message":f"Hello {p['name']} team,\n\nI came across your business listing. If you sell products and manage customer enquiries or orders through WhatsApp, QuickCart may be relevant. It is designed to help businesses organize WhatsApp-first commerce.\n\nWould it be useful if I shared a short overview for you to assess?\n\nRegards,\n{data.sender_name}\n\nIf this is not relevant, please disregard this message.",
      "personalization_basis":["Business name and supplied listing only."],"claims_to_verify":["Confirm that the business sells products and WhatsApp is a relevant channel."]}


# ========================= CLOUD CRM =========================
MONGODB_URI = os.getenv("MONGODB_URI", "").strip()
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "ad3n1x_sdr").strip()
_mongo_client = None
_crm_indexes_ready = False

class CRMProspectCreate(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), min_length=8, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    category: Optional[str] = None
    website: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None
    public_contact: Optional[str] = None
    source_url: Optional[str] = None
    fit: Optional[str] = None
    score: Optional[int] = Field(default=None, ge=0, le=100)
    status: str = "new"
    reasons: list = Field(default_factory=list)
    unknowns: list = Field(default_factory=list)
    research: Optional[dict] = None
    drafts: list = Field(default_factory=list)
    notes: str = ""
    activities: list = Field(default_factory=list)

class CRMProspectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    category: Optional[str] = None
    website: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None
    public_contact: Optional[str] = None
    source_url: Optional[str] = None
    fit: Optional[str] = None
    score: Optional[int] = Field(default=None, ge=0, le=100)
    status: Optional[str] = None
    reasons: Optional[list] = None
    unknowns: Optional[list] = None
    research: Optional[dict] = None
    drafts: Optional[list] = None
    notes: Optional[str] = None

class CRMActivity(BaseModel):
    kind: str = Field(default="note", min_length=1, max_length=40)
    note: str = Field(min_length=1, max_length=3000)

def crm_collection():
    global _mongo_client, _crm_indexes_ready
    if not MONGODB_URI:
        raise HTTPException(503, "Cloud CRM database is not configured. Add MONGODB_URI to the Render environment.")
    try:
        if _mongo_client is None:
            _mongo_client = MongoClient(
                MONGODB_URI,
                serverSelectionTimeoutMS=6000,
                connectTimeoutMS=6000,
                appname="AD3N1X-SDR"
            )
        collection = _mongo_client[MONGODB_DATABASE]["prospects"]
        if not _crm_indexes_ready:
            collection.create_index([("id", ASCENDING)], unique=True)
            collection.create_index([("status", ASCENDING), ("updated_at", DESCENDING)])
            collection.create_index([("name", ASCENDING)])
            _crm_indexes_ready = True
        return collection
    except PyMongoError:
        raise HTTPException(503, "Could not connect to the CRM database. Check the Atlas connection and network access.")

def crm_doc(doc):
    doc.pop("_id", None)
    return doc

@app.get("/crm/status")
def crm_status(x_admin_key: Optional[str] = Header(None)):
    auth(x_admin_key)
    try:
        crm_collection().database.client.admin.command("ping")
        return {"configured": True, "connected": True, "database": MONGODB_DATABASE}
    except HTTPException:
        raise
    except PyMongoError:
        raise HTTPException(503, "CRM database connection failed.")

@app.get("/crm/summary")
def crm_summary(x_admin_key: Optional[str] = Header(None)):
    auth(x_admin_key)
    col = crm_collection()
    total = col.count_documents({})
    by_status = {row["_id"]: row["count"] for row in col.aggregate([
        {"$group": {"_id": "$status", "count": {"$sum": 1}}}
    ])}
    high_fit = col.count_documents({"fit": "high"})
    return {"total": total, "high_fit": high_fit, "by_status": by_status}

@app.get("/crm/prospects")
def crm_list_prospects(q: str = "", status: str = "", limit: int = 250,
                       x_admin_key: Optional[str] = Header(None)):
    auth(x_admin_key)
    limit = max(1, min(limit, 500))
    query = {}
    if status:
        query["status"] = status
    if q.strip():
        import re
        pattern = re.compile(re.escape(q.strip()), re.IGNORECASE)
        query["$or"] = [{"name": pattern}, {"category": pattern}, {"location": pattern},
                        {"public_contact": pattern}, {"website": pattern}]
    docs = list(crm_collection().find(query, {"_id": 0}).sort("updated_at", DESCENDING).limit(limit))
    return {"count": len(docs), "results": docs}

@app.post("/crm/prospects")
def crm_create_prospect(data: CRMProspectCreate, x_admin_key: Optional[str] = Header(None)):
    auth(x_admin_key)
    allowed = {"new", "reviewed", "contacted", "replied", "qualified", "closed", "do_not_contact"}
    if data.status not in allowed:
        raise HTTPException(422, "Invalid pipeline status.")
    now = datetime.now(timezone.utc).isoformat()
    doc = data.model_dump()
    doc["created_at"] = now
    doc["updated_at"] = now
    try:
        crm_collection().insert_one(doc)
    except PyMongoError as exc:
        if exc.__class__.__name__ == "DuplicateKeyError":
            raise HTTPException(409, "A prospect with this ID already exists.")
        raise HTTPException(503, "Could not save this prospect.")
    return {"status": "created", "prospect": doc}

@app.patch("/crm/prospects/{prospect_id}")
def crm_update_prospect(prospect_id: str, data: CRMProspectUpdate,
                        x_admin_key: Optional[str] = Header(None)):
    auth(x_admin_key)
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "No changes supplied.")
    if "status" in changes and changes["status"] not in {
        "new", "reviewed", "contacted", "replied", "qualified", "closed", "do_not_contact"
    }:
        raise HTTPException(422, "Invalid pipeline status.")
    changes["updated_at"] = datetime.now(timezone.utc).isoformat()
    result = crm_collection().find_one_and_update(
        {"id": prospect_id}, {"$set": changes}, return_document=True,
        projection={"_id": 0}
    )
    if not result:
        raise HTTPException(404, "Prospect not found.")
    return {"status": "updated", "prospect": result}

@app.delete("/crm/prospects/{prospect_id}")
def crm_delete_prospect(prospect_id: str, x_admin_key: Optional[str] = Header(None)):
    auth(x_admin_key)
    result = crm_collection().delete_one({"id": prospect_id})
    if not result.deleted_count:
        raise HTTPException(404, "Prospect not found.")
    return {"status": "deleted", "id": prospect_id}

@app.post("/crm/prospects/{prospect_id}/activities")
def crm_add_activity(prospect_id: str, data: CRMActivity,
                     x_admin_key: Optional[str] = Header(None)):
    auth(x_admin_key)
    activity = {
        "id": str(uuid.uuid4()), "kind": data.kind, "note": data.note,
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    result = crm_collection().find_one_and_update(
        {"id": prospect_id},
        {"$push": {"activities": {"$each": [activity], "$slice": -100}},
         "$set": {"updated_at": activity["created_at"]}},
        return_document=True, projection={"_id": 0}
    )
    if not result:
        raise HTTPException(404, "Prospect not found.")
    return {"status": "added", "activity": activity, "prospect": result}
