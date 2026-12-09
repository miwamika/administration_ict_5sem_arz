import os
import json
import random
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from kafka import KafkaProducer
from kafka.errors import KafkaError

app = FastAPI()

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "orders")

producer = KafkaProducer(
    bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
    value_serializer=lambda v: json.dumps(v).encode('utf-8')
)

@app.get("/")
async def root():
    return HTMLResponse(content="""
        <html>
            <head><title>User Service</title></head>
            <body style="font-family: sans-serif; padding: 20px;">
                <h1>User Service (Создание заказов)</h1>
                <button onclick="createOrder()" style="padding: 15px; font-size: 16px; background: #4CAF50; color: white; border: none; cursor: pointer;">Create Order</button>
                <pre id="result" style="margin-top: 20px; color: blue; background: #f4f4f4; padding: 10px;"></pre>
                <script>
                    async function createOrder() {
                        const response = await fetch('/create_order');
                        const data = await response.json();
                        document.getElementById('result').innerText = JSON.stringify(data, null, 2);
                    }
                </script>
            </body>
        </html>
    """)

@app.get("/create_order")
async def create_order():
    order_id = f"ORD-{random.randint(1000, 9999)}"
    items = ["Laptop", "Mouse", "Keyboard"]
    message = {"order_id": order_id, "items": items}

    try:
        future = producer.send(KAFKA_TOPIC, value=message)
        record_metadata = future.get(timeout=10)

        return {
            "status": "success",
            "message": message,
            "topic": record_metadata.topic,
            "partition": record_metadata.partition,
            "offset": record_metadata.offset
        }
    except KafkaError as e:
        return {"status": "error", "details": str(e)}