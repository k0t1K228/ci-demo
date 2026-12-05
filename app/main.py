import os

from fastapi import FastAPI
from prometheus_client import Gauge
from prometheus_fastapi_instrumentator import Instrumentator

app = FastAPI()

Instrumentator().instrument(app).expose(app, include_in_schema=False)

Gauge("app_info", "Application version", ["version"]).labels(
    version=os.getenv("APP_VERSION", "dev")
).set(1)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/version")
def version():
    return {"version": os.getenv("APP_VERSION", "dev")}


@app.get("/hello")
def hello():
    return {"message": os.getenv("GREETING", "hello from ci-demo")}
