from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.denials import router as denials_router
from app.api.health import router as health_router
from app.api.rate_limit import limiter
from app.core.config import settings

app = FastAPI(title="RCM Copilot API", version="0.1.0")

# slowapi reads the limiter off `app.state` and emits 429s through its
# bundled exception handler (sets Retry-After + the standard headers).
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(denials_router)
