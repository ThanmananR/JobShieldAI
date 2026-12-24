from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.routes import auth, career, dashboard, investigations, modules, scanner, system, verifications
from app.core.config import settings

app = FastAPI(title="JobShield AI API", version="1.0.0", description="Recruitment submission management and verification foundation. Submission does not mean an opportunity has been verified.")
app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_credentials=True, allow_methods=["*"], allow_headers=["Authorization", "Content-Type"])

for router in (system.router, auth.router, scanner.router, verifications.router, investigations.router, dashboard.router, modules.router, career.router):
    app.include_router(router)
