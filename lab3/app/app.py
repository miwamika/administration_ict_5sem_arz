import os
import time
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pymongo import MongoClient
from pymongo.read_preferences import Secondary

app = FastAPI()

PRIMARY_URI = os.getenv("PRIMARY_URI", "mongodb://mongo1:27017")
SECONDARY_URI = os.getenv("SECONDARY_URI", "mongodb://mongo2:27017")

primary_client = MongoClient(PRIMARY_URI)
secondary_client = MongoClient(SECONDARY_URI, read_preference=Secondary())

db_name = "lab3_db"
collection_name = "records"

@app.get("/")
async def root():
    return HTMLResponse(content="""
        <html>
            <head><title>Mongo Lab</title></head>
            <body style="font-family: sans-serif; padding: 20px;">
                <h1>MongoDB Replication Lab</h1>
                <button onclick="fetch('/create')" style="padding: 10px; margin: 5px;">Create Record</button>
                <button onclick="fetch('/load')" style="padding: 10px; margin: 5px;">Pour in Load</button>
                <br><br>
                <a href="/records" style="font-size: 18px;">View Records (Reads from Replica)</a>
            </body>
        </html>
    """)

@app.get("/create")
async def create_record():
    db = primary_client[db_name]
    collection = db[collection_name]
    record = {"data": f"Record at {time.time()}", "timestamp": time.time()}
    collection.insert_one(record)
    return {"status": "created"}

@app.get("/load")
async def load_data():
    db = primary_client[db_name]
    collection = db[collection_name]
    records = [{"data": f"Load {i}", "timestamp": time.time()} for i in range(1000)]
    collection.insert_many(records)
    return {"status": "loaded 1000 records"}

@app.get("/records")
async def get_records():
    db = secondary_client[db_name]
    collection = db[collection_name]
    # Берем последние 5 записей
    records = list(collection.find().sort("timestamp", -1).limit(5))
    for r in records:
        r['_id'] = str(r['_id'])
    return records