import os
import time
import random
import logging
import json
import asyncio
from fastapi import FastAPI, Response
from fastapi.responses import HTMLResponse
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
import httpx
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

# Настройка OpenTelemetry
trace.set_tracer_provider(TracerProvider())
otel_exporter = OTLPSpanExporter(endpoint=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://jaeger:4317"))
trace.get_tracer_provider().add_span_processor(BatchSpanProcessor(otel_exporter))

app = FastAPI()
FastAPIInstrumentor.instrument_app(app)
tracer = trace.get_tracer(__name__)

# Метрики Prometheus (RED: Rate, Errors, Duration)
REQUEST_COUNT = Counter("http_requests_total", "Total HTTP requests", ["method", "endpoint", "status"])
ERROR_COUNT = Counter("http_errors_total", "Total HTTP errors", ["method", "endpoint"])
REQUEST_DURATION = Histogram("http_request_duration_seconds", "HTTP request duration in seconds", ["method", "endpoint"])

# Настройка JSON логов с trace_id
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("service_logger")

class JSONFormatter(logging.Formatter):
    def format(self, record):
        span = trace.get_current_span()
        trace_id = f"{span.get_span_context().trace_id:032x}" if span.get_span_context().is_valid else "0" * 32
        log_record = {
            "level": record.levelname,
            "message": record.getMessage(),
            "trace_id": trace_id
        }
        return json.dumps(log_record)

handler = logging.StreamHandler()
handler.setFormatter(JSONFormatter())
logger.handlers = [handler]

@app.get("/")
async def root():
    return HTMLResponse(content="""
        <html>
            <head><title>Monitoring Lab</title></head>
            <body style="font-family: sans-serif; padding: 20px;">
                <h1>Лабораторная работа: Мониторинг</h1>
                <button onclick="fetch('/api/error')" style="padding: 10px; margin: 5px; background: #ffcccc;">Cause an error</button>
                <button onclick="fetch('/api/delay')" style="padding: 10px; margin: 5px; background: #ffffcc;">Cause a delay</button>
                <button onclick="fetch('/api/load')" style="padding: 10px; margin: 5px; background: #ccffcc;">Load</button>
            </body>
        </html>
    """)

@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

@app.get("/api/error")
async def cause_error():
    REQUEST_COUNT.labels(method="GET", endpoint="/api/error", status="500").inc()
    ERROR_COUNT.labels(method="GET", endpoint="/api/error").inc()
    logger.error("An error was triggered manually")
    return Response(status_code=500, content="Internal Server Error")

@app.get("/api/delay")
async def cause_delay():
    start_time = time.time()
    REQUEST_COUNT.labels(method="GET", endpoint="/api/delay", status="200").inc()
    
    with tracer.start_as_current_span("slow-dependency") as span:
        delay = random.uniform(1.0, 3.0)
        time.sleep(delay)
        logger.info(f"Delay of {delay} seconds completed")
        
    REQUEST_DURATION.labels(method="GET", endpoint="/api/delay").observe(time.time() - start_time)
    return {"message": f"Delayed for {delay:.2f} seconds"}

@app.get("/api/load")
async def cause_load():
    REQUEST_COUNT.labels(method="GET", endpoint="/api/load", status="200").inc()
    logger.info("Starting load burst")
    async with httpx.AsyncClient() as client:
        tasks = [client.get("http://localhost:8000/api/delay", timeout=5.0) for _ in range(30)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
    errors = len([r for r in results if isinstance(r, Exception)])
    logger.info(f"Load burst completed with {errors} errors")
    return {"message": f"Load burst completed with {errors} errors"}