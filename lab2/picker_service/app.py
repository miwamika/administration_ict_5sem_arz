import os
import time
import threading
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from kafka import KafkaConsumer

app = FastAPI()

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "orders")
KAFKA_GROUP_ID = os.getenv("KAFKA_GROUP_ID", "picker-group")
INSTANCE_NAME = os.getenv("INSTANCE_NAME", "picker-1")

last_processed = "Ожидание заказов..."

def consume_messages():
    global last_processed
    consumer = KafkaConsumer(
        KAFKA_TOPIC,
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
        group_id=KAFKA_GROUP_ID,
        auto_offset_reset='earliest',
        value_deserializer=lambda m: m.decode('utf-8')
    )
    
    for message in consumer:
        # Имитация сборки заказа
        time.sleep(2) 
        data = message.value
        last_processed = f"[{INSTANCE_NAME}] Обработан заказ: {data} | Partition: {message.partition}, Offset: {message.offset}"
        print(last_processed)

# Запускаем потребителя в фоновом потоке
threading.Thread(target=consume_messages, daemon=True).start()

@app.get("/")
async def root():
    global last_processed
    return HTMLResponse(content=f"""
        <html>
            <head><title>Picker Service</title></head>
            <body style="font-family: sans-serif; padding: 20px;">
                <h1>Picker Service: {INSTANCE_NAME}</h1>
                <div style="padding: 20px; background: #f0f0f0; border-radius: 5px; border: 1px solid #ccc;">
                    <h3>Последнее действие:</h3>
                    <p style="color: green; font-weight: bold; font-family: monospace;">{last_processed}</p>
                </div>
                <p style="margin-top: 20px; color: #666;">Обновите страницу (F5), чтобы увидеть новые обработанные заказы.</p>
            </body>
        </html>
    """)