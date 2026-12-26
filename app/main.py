from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .routers import characters, races, users

app = FastAPI(title="D&D Character Sheet")
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(users.router)
app.include_router(characters.router)
app.include_router(races.router)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    return FileResponse("static/index.html")
