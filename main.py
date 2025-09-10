import os
from datetime import datetime
from typing import List

from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from motor.motor_asyncio import AsyncIOMotorClient
from bson.objectid import ObjectId

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "debts_db")

app = FastAPI(title="Debt Manager")

# static files (css/js/images)
app.mount("/static", StaticFiles(directory="static"), name="static")

# templates
templates = Jinja2Templates(directory="templates")


@app.on_event("startup")
async def startup_db():
    app.mongodb_client = AsyncIOMotorClient(MONGO_URI)
    app.mongodb = app.mongodb_client[DB_NAME]


@app.on_event("shutdown")
async def shutdown_db():
    app.mongodb_client.close()


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    coll = app.mongodb["debts"]
    debts = await coll.find().to_list(length=None)
    # convert ObjectId to string for templates
    for d in debts:
        d["_id"] = str(d["_id"])
    return templates.TemplateResponse("index.html", {"request": request, "debts": debts})


@app.post("/add")
async def add_debt(
    request: Request,
    name: str = Form(...),
    amount: float = Form(...),
    description: str = Form(""),
):
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Le montant doit être > 0")
    doc = {
        "name": name,
        "total": round(float(amount), 2),
        "remaining": round(float(amount), 2),
        "description": description,
        "created_at": datetime.utcnow(),
    }
    await app.mongodb["debts"].insert_one(doc)
    return RedirectResponse("/", status_code=303)


@app.post("/pay/{debt_id}")
async def pay_debt(debt_id: str, amount: float = Form(...)):
    coll = app.mongodb["debts"]
    try:
        _id = ObjectId(debt_id)
    except Exception:
        raise HTTPException(400, "ID invalide")
    debt = await coll.find_one({"_id": _id})
    if not debt:
        raise HTTPException(404, "Dette introuvable")
    remaining = float(debt.get("remaining", debt.get("total", 0)))
    paid = float(amount)
    if paid <= 0:
        raise HTTPException(400, "Le montant doit être > 0")
    new_remaining = round(remaining - paid, 2)
    if new_remaining <= 0:
        # supprimer la dette si payée
        await coll.delete_one({"_id": _id})
    else:
        await coll.update_one({"_id": _id}, {"$set": {"remaining": new_remaining}})
    return RedirectResponse("/", status_code=303)


@app.post("/delete/{debt_id}")
async def delete_debt(debt_id: str):
    coll = app.mongodb["debts"]
    try:
        _id = ObjectId(debt_id)
    except Exception:
        raise HTTPException(400, "ID invalide")
    await coll.delete_one({"_id": _id})
    return RedirectResponse("/", status_code=303)
