from fastapi import FastAPI

from app.db import init_db
from app.logging_utils import get_logger, log_event
from app.routes import router as api_router


logger = get_logger("microblog.app")
app = FastAPI(title="Microblog API", version="0.1.0")


@app.on_event("startup")
def on_startup() -> None:
	"""Initialize database tables and log startup."""

	init_db()
	log_event("app_startup", logger=logger)


@app.on_event("shutdown")
def on_shutdown() -> None:
	"""Log application shutdown."""

	log_event("app_shutdown", logger=logger)


app.include_router(api_router)


@app.get("/")
def health_check() -> dict:
	log_event("health_check", logger=logger)
	return {"status": "ok"}

