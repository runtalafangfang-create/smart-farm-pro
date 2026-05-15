from fastapi import APIRouter, Request, Form, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from datetime import timedelta
import secrets
import random
import string

from database import get_db
from models import AppUser, House, Device, SensorLog, Alert, DeviceCommand
from utils_time import thai_now


user_router = APIRouter(prefix="/user", tags=["User"])
templates = Jinja2Templates(directory="templates")


DEVICE_OFFLINE_SECONDS = 60


def refresh_user_device_status(db: Session, farm_id: int):
    now = thai_now()
    offline_before = now - timedelta(seconds=DEVICE_OFFLINE_SECONDS)

    devices = db.query(Device).join(House).filter(
        House.farm_id == farm_id
    ).all()

    for device in devices:
        if device.status == "ซ่อมบำรุง":
            continue

        if device.last_seen is None:
            device.status = "ออฟไลน์"
        elif device.last_seen < offline_before:
            device.status = "ออฟไลน์"
        else:
            device.status = "ออนไลน์"

    db.commit()


def generate_device_prefix(device_type: str):
    if device_type == "Temperature Sensor":
        return "TEMP"

    if device_type == "Humidity Sensor":
        return "HUM"

    if device_type == "Fan Controller":
        return "FAN"

    if device_type == "Light Controller":
        return "LIGHT"

    if device_type == "Water Pump":
        return "PUMP"

    if device_type == "Feeder":
        return "FEED"

    if device_type == "Power Meter":
        return "POWER"

    if device_type == "ESP32 Controller":
        return "ESP"

    return "DEV"


def generate_unique_device_code(db: Session, device_type: str):
    prefix = generate_device_prefix(device_type)

    while True:
        random_number = "".join(
            random.choices(string.digits, k=6)
        )

        device_code = f"{prefix}-{random_number}"

        exists = db.query(Device).filter(
            Device.device_code == device_code
        ).first()

        if not exists:
            return device_code


@user_router.get("/dashboard/{user_id}", response_class=HTMLResponse)
def user_dashboard(user_id: int, request: Request, db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    farm = user.farm

    refresh_user_device_status(db, farm.id)

    houses = db.query(House).filter(
        House.farm_id == farm.id
    ).order_by(House.id.asc()).all()

    house_blocks = []

    total_devices = 0
    total_online = 0
    total_offline = 0
    total_alerts = 0
    total_unread_alerts = 0

    for house in houses:
        devices = db.query(Device).filter(
            Device.house_id == house.id
        ).order_by(Device.id.desc()).all()

        device_ids = [device.id for device in devices]

        latest_logs = db.query(SensorLog)\
            .join(Device)\
            .filter(Device.house_id == house.id)\
            .order_by(SensorLog.created_at.desc())\
            .limit(5)\
            .all()

        latest_commands = db.query(DeviceCommand)\
            .filter(DeviceCommand.device_id.in_(device_ids))\
            .order_by(DeviceCommand.created_at.desc())\
            .limit(5)\
            .all() if device_ids else []

        latest_temperature = None
        latest_humidity = None
        temperature_device_id = None
        humidity_device_id = None

        for device in devices:
            if device.device_type == "Temperature Sensor" and device.latest_value:
                latest_temperature = f"{device.latest_value} {device.unit}"
                temperature_device_id = device.id

            if device.device_type == "Humidity Sensor" and device.latest_value:
                latest_humidity = f"{device.latest_value} {device.unit}"
                humidity_device_id = device.id

        online_count = len([
            device for device in devices
            if device.status == "ออนไลน์"
        ])

        offline_count = len([
            device for device in devices
            if device.status == "ออฟไลน์"
        ])

        alerts_count = db.query(Alert).filter(
            Alert.device_id.in_(device_ids)
        ).count() if device_ids else 0

        unread_alerts_count = db.query(Alert).filter(
            Alert.device_id.in_(device_ids),
            Alert.status == "ยังไม่อ่าน"
        ).count() if device_ids else 0

        total_devices += len(devices)
        total_online += online_count
        total_offline += offline_count
        total_alerts += alerts_count
        total_unread_alerts += unread_alerts_count

        house_blocks.append({
            "house": house,
            "devices": devices,
            "latest_logs": latest_logs,
            "latest_commands": latest_commands,
            "latest_temperature": latest_temperature,
            "latest_humidity": latest_humidity,
            "temperature_device_id": temperature_device_id,
            "humidity_device_id": humidity_device_id,
            "online_count": online_count,
            "offline_count": offline_count,
            "alerts_count": alerts_count,
            "unread_alerts_count": unread_alerts_count
        })

    return templates.TemplateResponse(
        request=request,
        name="user_dashboard.html",
        context={
            "user": user,
            "farm": farm,
            "houses": houses,
            "house_blocks": house_blocks,
            "total_devices": total_devices,
            "total_online": total_online,
            "total_offline": total_offline,
            "total_alerts": total_alerts,
            "total_unread_alerts": total_unread_alerts,
            "offline_seconds": DEVICE_OFFLINE_SECONDS,
            "active_page": "dashboard"
        }
    )


@user_router.get("/devices/{user_id}", response_class=HTMLResponse)
def user_devices(user_id: int, request: Request, db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    farm = user.farm

    refresh_user_device_status(db, farm.id)

    houses = db.query(House).filter(
        House.farm_id == farm.id
    ).order_by(House.id.asc()).all()

    house_blocks = []

    for house in houses:
        devices = db.query(Device).filter(
            Device.house_id == house.id
        ).order_by(Device.id.desc()).all()

        house_blocks.append({
            "house": house,
            "devices": devices
        })

    return templates.TemplateResponse(
        request=request,
        name="user_devices.html",
        context={
            "user": user,
            "farm": farm,
            "houses": houses,
            "house_blocks": house_blocks,
            "offline_seconds": DEVICE_OFFLINE_SECONDS,
            "active_page": "devices"
        }
    )


@user_router.post("/devices/add/{user_id}")
def user_add_device(
    user_id: int,
    device_name: str = Form(...),
    device_type: str = Form(...),
    house_id: int = Form(...),
    unit: str = Form(""),
    db: Session = Depends(get_db)
):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    house = db.query(House).filter(House.id == house_id).first()

    if not house or house.farm_id != user.farm_id:
        return RedirectResponse(url=f"/user/devices/{user.id}", status_code=303)

    device_code = generate_unique_device_code(
        db=db,
        device_type=device_type
    )

    api_key = secrets.token_hex(16)

    db.add(Device(
        device_code=device_code,
        device_name=device_name,
        device_type=device_type,
        house_id=house_id,
        status="ออฟไลน์",
        latest_value="",
        unit=unit,
        last_seen=None,
        api_key=api_key
    ))

    db.commit()

    return RedirectResponse(url=f"/user/devices/{user.id}", status_code=303)


@user_router.get("/devices/view/{user_id}/{device_id}", response_class=HTMLResponse)
def user_view_device(
    user_id: int,
    device_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    device = db.query(Device).filter(Device.id == device_id).first()

    if not device or not device.house or device.house.farm_id != user.farm_id:
        return RedirectResponse(url=f"/user/devices/{user.id}", status_code=303)

    refresh_user_device_status(db, user.farm_id)

    return templates.TemplateResponse(
        request=request,
        name="user_device_detail.html",
        context={
            "user": user,
            "farm": user.farm,
            "device": device,
            "offline_seconds": DEVICE_OFFLINE_SECONDS,
            "active_page": "devices"
        }
    )


@user_router.get("/devices/edit/{user_id}/{device_id}", response_class=HTMLResponse)
def user_edit_device(
    user_id: int,
    device_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    device = db.query(Device).filter(Device.id == device_id).first()

    if not device or not device.house or device.house.farm_id != user.farm_id:
        return RedirectResponse(url=f"/user/devices/{user.id}", status_code=303)

    houses = db.query(House).filter(
        House.farm_id == user.farm_id
    ).order_by(House.id.asc()).all()

    return templates.TemplateResponse(
        request=request,
        name="user_device_edit.html",
        context={
            "user": user,
            "farm": user.farm,
            "device": device,
            "houses": houses,
            "active_page": "devices"
        }
    )


@user_router.post("/devices/update/{user_id}/{device_id}")
def user_update_device(
    user_id: int,
    device_id: int,
    device_code: str = Form(...),
    device_name: str = Form(...),
    device_type: str = Form(...),
    house_id: int = Form(...),
    status: str = Form("ออฟไลน์"),
    latest_value: str = Form(""),
    unit: str = Form(""),
    api_key: str = Form(""),
    db: Session = Depends(get_db)
):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    device = db.query(Device).filter(Device.id == device_id).first()
    house = db.query(House).filter(House.id == house_id).first()

    if not device or not device.house or device.house.farm_id != user.farm_id:
        return RedirectResponse(url=f"/user/devices/{user.id}", status_code=303)

    if not house or house.farm_id != user.farm_id:
        return RedirectResponse(url=f"/user/devices/{user.id}", status_code=303)

    duplicate_device = db.query(Device).filter(
        Device.device_code == device_code,
        Device.id != device.id
    ).first()

    if duplicate_device:
        return RedirectResponse(
            url=f"/user/devices/edit/{user.id}/{device.id}",
            status_code=303
        )

    device.device_code = device_code
    device.device_name = device_name
    device.device_type = device_type
    device.house_id = house_id
    device.status = status
    device.latest_value = latest_value
    device.unit = unit
    device.api_key = api_key

    if status == "ออฟไลน์":
        device.last_seen = None

    db.commit()

    return RedirectResponse(url=f"/user/devices/{user.id}", status_code=303)


@user_router.post("/devices/delete/{user_id}/{device_id}")
def user_delete_device(
    user_id: int,
    device_id: int,
    db: Session = Depends(get_db)
):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    device = db.query(Device).filter(Device.id == device_id).first()

    if device and device.house and device.house.farm_id == user.farm_id:
        db.delete(device)
        db.commit()

    return RedirectResponse(url=f"/user/devices/{user.id}", status_code=303)


@user_router.get("/sensor-logs/{user_id}", response_class=HTMLResponse)
def user_sensor_logs(user_id: int, request: Request, db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    farm = user.farm

    houses = db.query(House).filter(
        House.farm_id == farm.id
    ).order_by(House.id.asc()).all()

    house_blocks = []

    for house in houses:
        logs = db.query(SensorLog)\
            .join(Device)\
            .filter(Device.house_id == house.id)\
            .order_by(SensorLog.created_at.desc())\
            .limit(100)\
            .all()

        house_blocks.append({
            "house": house,
            "logs": logs
        })

    return templates.TemplateResponse(
        request=request,
        name="user_sensor_logs.html",
        context={
            "user": user,
            "farm": farm,
            "houses": houses,
            "house_blocks": house_blocks,
            "active_page": "sensor_logs"
        }
    )


@user_router.get("/chart/device/{user_id}/{device_id}")
def user_device_chart_data(
    user_id: int,
    device_id: int,
    db: Session = Depends(get_db)
):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return JSONResponse({
            "success": False,
            "message": "ไม่พบผู้ใช้งาน",
            "labels": [],
            "values": []
        })

    device = db.query(Device).filter(Device.id == device_id).first()

    if not device or not device.house or device.house.farm_id != user.farm_id:
        return JSONResponse({
            "success": False,
            "message": "ไม่พบอุปกรณ์ในฟาร์มนี้",
            "labels": [],
            "values": []
        })

    logs = db.query(SensorLog).filter(
        SensorLog.device_id == device.id
    ).order_by(
        SensorLog.created_at.desc()
    ).limit(50).all()

    logs = list(reversed(logs))

    return JSONResponse({
        "success": True,
        "device_id": device.id,
        "device_code": device.device_code,
        "device_name": device.device_name,
        "device_type": device.device_type,
        "unit": device.unit,
        "labels": [
            log.created_at.strftime("%H:%M:%S") if log.created_at else "-"
            for log in logs
        ],
        "values": [
            log.value
            for log in logs
        ]
    })


@user_router.get("/dashboard-live/{user_id}")
def user_dashboard_live(user_id: int, db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return JSONResponse({
            "success": False,
            "message": "ไม่พบผู้ใช้งาน"
        })

    refresh_user_device_status(db, user.farm_id)

    houses = db.query(House).filter(
        House.farm_id == user.farm_id
    ).order_by(House.id.asc()).all()

    house_data = []

    for house in houses:
        devices = db.query(Device).filter(
            Device.house_id == house.id
        ).order_by(Device.id.asc()).all()

        house_data.append({
            "house_id": house.id,
            "house_name": house.house_name,
            "devices": [
                {
                    "device_id": device.id,
                    "device_code": device.device_code,
                    "device_name": device.device_name,
                    "device_type": device.device_type,
                    "status": device.status,
                    "latest_value": device.latest_value,
                    "unit": device.unit,
                    "last_seen": device.last_seen.strftime("%d/%m/%Y %H:%M:%S") if device.last_seen else None,
                    "api_key": device.api_key
                }
                for device in devices
            ]
        })

    return JSONResponse({
        "success": True,
        "farm_id": user.farm_id,
        "farm_name": user.farm.farm_name if user.farm else "",
        "houses": house_data
    })