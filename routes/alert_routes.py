from fastapi import APIRouter, Request, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from database import get_db
from models import AppUser, Alert, Device, House


alert_router = APIRouter(
    tags=["Alerts"]
)

templates = Jinja2Templates(directory="templates")


@alert_router.get("/owner/alerts", response_class=HTMLResponse)
def owner_alerts(
    request: Request,
    db: Session = Depends(get_db)
):
    alerts = db.query(Alert).order_by(Alert.created_at.desc()).limit(300).all()

    return templates.TemplateResponse(
        request=request,
        name="owner_alerts.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "alerts",
            "alerts": alerts
        }
    )


@alert_router.get("/user/alerts/{user_id}", response_class=HTMLResponse)
def user_alerts(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    houses = db.query(House).filter(House.farm_id == user.farm_id).all()
    house_ids = [house.id for house in houses]

    devices = db.query(Device).filter(Device.house_id.in_(house_ids)).all() if house_ids else []
    device_ids = [device.id for device in devices]

    alerts = db.query(Alert)\
        .filter(Alert.device_id.in_(device_ids))\
        .order_by(Alert.created_at.desc())\
        .limit(300)\
        .all() if device_ids else []

    return templates.TemplateResponse(
        request=request,
        name="user_alerts.html",
        context={
            "user": user,
            "farm": user.farm,
            "active_page": "alerts",
            "alerts": alerts
        }
    )


@alert_router.get("/alerts/read/{alert_id}")
def mark_alert_read(
    alert_id: int,
    db: Session = Depends(get_db)
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()

    if alert:
        alert.status = "อ่านแล้ว"
        db.commit()

    return RedirectResponse(url="/owner/alerts", status_code=303)