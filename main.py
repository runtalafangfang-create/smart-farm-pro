import asyncio

from fastapi import FastAPI, Request, Form, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from database import Base, engine, get_db, SessionLocal
from models import AppUser

from routes.owner_routes import owner_router, refresh_device_online_status
from routes.user_routes import user_router
from routes.api_routes import api_router
from routes.alert_routes import alert_router
from routes.automation_routes import automation_router, run_automation_engine
from routes.command_routes import command_router
from routes.schedule_routes import schedule_router, run_device_schedules


Base.metadata.create_all(bind=engine)

app = FastAPI(title="Smart Farm Platform")

app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")


OWNER_USERNAME = "0649195196"
OWNER_PASSWORD = "Fang121299"

BACKGROUND_LOOP_SECONDS = 30


app.include_router(owner_router)
app.include_router(user_router)
app.include_router(api_router)
app.include_router(alert_router)
app.include_router(automation_router)
app.include_router(command_router)
app.include_router(schedule_router)


async def smart_farm_background_loop():
    while True:
        db = SessionLocal()

        try:
            refresh_device_online_status(db)
            run_automation_engine(db=db)
            run_device_schedules(db=db)

        except Exception as e:
            print("Smart Farm Background Error:", e)

        finally:
            db.close()

        await asyncio.sleep(BACKGROUND_LOOP_SECONDS)


@app.on_event("startup")
async def startup_event():
    asyncio.create_task(smart_farm_background_loop())


@app.get("/", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={}
    )


@app.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    if username == OWNER_USERNAME and password == OWNER_PASSWORD:
        return RedirectResponse(
            url="/owner/dashboard",
            status_code=303
        )

    user = db.query(AppUser).filter(
        AppUser.username == username
    ).first()

    if not user or user.password != password:
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "error": "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง"
            }
        )

    if user.status != "ใช้งาน":
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "error": "บัญชีนี้ถูกปิดใช้งาน"
            }
        )

    return RedirectResponse(
        url=f"/user/dashboard/{user.id}",
        status_code=303
    )