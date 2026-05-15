from fastapi import APIRouter, Request, Form, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from datetime import timedelta

from database import get_db
from models import AppUser, Farm, House, Device, DeviceCommand, DeviceSchedule
from utils_time import thai_now


schedule_router = APIRouter(tags=["Schedules"])
templates = Jinja2Templates(directory="templates")


def create_command_if_not_pending(db: Session, device_id: int, command_text: str):
    existing_command = db.query(DeviceCommand).filter(
        DeviceCommand.device_id == device_id,
        DeviceCommand.command == command_text,
        DeviceCommand.status == "รอดำเนินการ"
    ).first()

    if existing_command:
        return False

    db.add(DeviceCommand(
        device_id=device_id,
        command=command_text,
        status="รอดำเนินการ"
    ))

    return True


def should_run_schedule(schedule: DeviceSchedule, now):
    if schedule.status != "เปิดใช้งาน":
        return False

    if not schedule.device:
        return False

    if schedule.schedule_type == "daily":
        if not schedule.run_time:
            return False

        if now.strftime("%H:%M") != schedule.run_time:
            return False

        if schedule.last_run_at and schedule.last_run_at.date() == now.date():
            return False

        return True

    if schedule.schedule_type == "interval":
        if schedule.interval_minutes <= 0:
            return False

        if not schedule.last_run_at:
            return True

        return now >= schedule.last_run_at + timedelta(minutes=schedule.interval_minutes)

    return False


def run_device_schedules(db: Session):
    now = thai_now()

    schedules = db.query(DeviceSchedule).filter(
        DeviceSchedule.status == "เปิดใช้งาน"
    ).order_by(DeviceSchedule.id.asc()).all()

    created_count = 0
    skipped_count = 0

    for schedule in schedules:
        if not should_run_schedule(schedule, now):
            skipped_count += 1
            continue

        created = create_command_if_not_pending(
            db=db,
            device_id=schedule.device_id,
            command_text=schedule.command
        )

        if created:
            schedule.last_run_at = now
            created_count += 1
        else:
            skipped_count += 1

    db.commit()

    return {
        "created_count": created_count,
        "skipped_count": skipped_count
    }


@schedule_router.get("/owner/schedules", response_class=HTMLResponse)
def owner_schedules(request: Request, db: Session = Depends(get_db)):
    farms = db.query(Farm).order_by(Farm.farm_name.asc()).all()
    devices = db.query(Device).order_by(Device.device_name.asc()).all()
    schedules = db.query(DeviceSchedule).order_by(DeviceSchedule.id.desc()).all()

    return templates.TemplateResponse(
        request=request,
        name="owner_schedules.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "schedules",
            "farms": farms,
            "devices": devices,
            "schedules": schedules
        }
    )


@schedule_router.post("/owner/schedules/add")
def owner_add_schedule(
    schedule_name: str = Form(...),
    farm_id: int = Form(...),
    device_id: int = Form(...),
    command: str = Form(...),
    schedule_type: str = Form(...),
    run_time: str = Form(""),
    interval_minutes: int = Form(0),
    status: str = Form("เปิดใช้งาน"),
    db: Session = Depends(get_db)
):
    device = db.query(Device).filter(Device.id == device_id).first()

    if not device or not device.house:
        return RedirectResponse(url="/owner/schedules", status_code=303)

    if device.house.farm_id != farm_id:
        return RedirectResponse(url="/owner/schedules", status_code=303)

    db.add(DeviceSchedule(
        schedule_name=schedule_name,
        farm_id=farm_id,
        house_id=device.house_id,
        device_id=device.id,
        command=command,
        schedule_type=schedule_type,
        run_time=run_time,
        interval_minutes=interval_minutes,
        status=status
    ))

    db.commit()

    return RedirectResponse(url="/owner/schedules", status_code=303)


@schedule_router.post("/owner/schedules/delete/{schedule_id}")
def owner_delete_schedule(schedule_id: int, db: Session = Depends(get_db)):
    schedule = db.query(DeviceSchedule).filter(DeviceSchedule.id == schedule_id).first()

    if schedule:
        db.delete(schedule)
        db.commit()

    return RedirectResponse(url="/owner/schedules", status_code=303)


@schedule_router.post("/owner/schedules/run")
def owner_run_schedules(db: Session = Depends(get_db)):
    run_device_schedules(db)
    return RedirectResponse(url="/owner/schedules", status_code=303)


@schedule_router.get("/user/schedules/{user_id}", response_class=HTMLResponse)
def user_schedules(user_id: int, request: Request, db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    devices = db.query(Device).join(House).filter(
        House.farm_id == user.farm_id
    ).order_by(Device.device_name.asc()).all()

    schedules = db.query(DeviceSchedule).filter(
        DeviceSchedule.farm_id == user.farm_id
    ).order_by(DeviceSchedule.id.desc()).all()

    return templates.TemplateResponse(
        request=request,
        name="user_schedules.html",
        context={
            "user": user,
            "farm": user.farm,
            "devices": devices,
            "schedules": schedules,
            "active_page": "schedules"
        }
    )


@schedule_router.post("/user/schedules/add/{user_id}")
def user_add_schedule(
    user_id: int,
    schedule_name: str = Form(...),
    device_id: int = Form(...),
    command: str = Form(...),
    schedule_type: str = Form(...),
    run_time: str = Form(""),
    interval_minutes: int = Form(0),
    status: str = Form("เปิดใช้งาน"),
    db: Session = Depends(get_db)
):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    device = db.query(Device).filter(Device.id == device_id).first()

    if not device or not device.house or device.house.farm_id != user.farm_id:
        return RedirectResponse(url=f"/user/schedules/{user.id}", status_code=303)

    db.add(DeviceSchedule(
        schedule_name=schedule_name,
        farm_id=user.farm_id,
        house_id=device.house_id,
        device_id=device.id,
        command=command,
        schedule_type=schedule_type,
        run_time=run_time,
        interval_minutes=interval_minutes,
        status=status
    ))

    db.commit()

    return RedirectResponse(url=f"/user/schedules/{user.id}", status_code=303)


@schedule_router.post("/user/schedules/delete/{user_id}/{schedule_id}")
def user_delete_schedule(user_id: int, schedule_id: int, db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    schedule = db.query(DeviceSchedule).filter(
        DeviceSchedule.id == schedule_id,
        DeviceSchedule.farm_id == user.farm_id
    ).first()

    if schedule:
        db.delete(schedule)
        db.commit()

    return RedirectResponse(url=f"/user/schedules/{user.id}", status_code=303)


@schedule_router.post("/user/schedules/run/{user_id}")
def user_run_schedules(user_id: int, db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    run_device_schedules(db)

    return RedirectResponse(url=f"/user/schedules/{user.id}", status_code=303)