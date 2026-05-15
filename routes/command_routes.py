from fastapi import APIRouter, Request, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from database import get_db
from models import AppUser, House, Device, DeviceCommand


command_router = APIRouter(tags=["Commands"])
templates = Jinja2Templates(directory="templates")


@command_router.get("/owner/commands", response_class=HTMLResponse)
def owner_commands(request: Request, db: Session = Depends(get_db)):
    houses = db.query(House).order_by(House.id.asc()).all()

    house_blocks = []

    total_commands = 0
    pending_commands = 0
    success_commands = 0

    for house in houses:
        devices = (
            db.query(Device)
            .filter(Device.house_id == house.id)
            .order_by(Device.device_name.asc())
            .all()
        )

        device_ids = [device.id for device in devices]

        commands = (
            db.query(DeviceCommand)
            .filter(DeviceCommand.device_id.in_(device_ids))
            .order_by(DeviceCommand.created_at.desc())
            .limit(100)
            .all()
            if device_ids else []
        )

        house_total = len(commands)
        house_pending = len([
            command for command in commands
            if command.status == "รอดำเนินการ"
        ])
        house_success = len([
            command for command in commands
            if command.status == "สำเร็จ"
        ])

        total_commands += house_total
        pending_commands += house_pending
        success_commands += house_success

        house_blocks.append({
            "house": house,
            "farm": house.farm,
            "devices": devices,
            "commands": commands,
            "total_commands": house_total,
            "pending_commands": house_pending,
            "success_commands": house_success
        })

    recent_commands = (
        db.query(DeviceCommand)
        .order_by(DeviceCommand.created_at.desc())
        .limit(300)
        .all()
    )

    return templates.TemplateResponse(
        request=request,
        name="owner_commands.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "commands",
            "house_blocks": house_blocks,
            "commands": recent_commands,
            "total_commands": total_commands,
            "pending_commands": pending_commands,
            "success_commands": success_commands
        }
    )


@command_router.get("/user/commands/{user_id}", response_class=HTMLResponse)
def user_commands(user_id: int, request: Request, db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    houses = (
        db.query(House)
        .filter(House.farm_id == user.farm_id)
        .order_by(House.id.asc())
        .all()
    )

    house_blocks = []

    total_commands = 0
    pending_commands = 0
    success_commands = 0

    for house in houses:
        devices = (
            db.query(Device)
            .filter(Device.house_id == house.id)
            .order_by(Device.device_name.asc())
            .all()
        )

        device_ids = [device.id for device in devices]

        commands = (
            db.query(DeviceCommand)
            .filter(DeviceCommand.device_id.in_(device_ids))
            .order_by(DeviceCommand.created_at.desc())
            .limit(100)
            .all()
            if device_ids else []
        )

        house_total = len(commands)
        house_pending = len([
            command for command in commands
            if command.status == "รอดำเนินการ"
        ])
        house_success = len([
            command for command in commands
            if command.status == "สำเร็จ"
        ])

        total_commands += house_total
        pending_commands += house_pending
        success_commands += house_success

        house_blocks.append({
            "house": house,
            "devices": devices,
            "commands": commands,
            "total_commands": house_total,
            "pending_commands": house_pending,
            "success_commands": house_success
        })

    return templates.TemplateResponse(
        request=request,
        name="user_commands.html",
        context={
            "user": user,
            "farm": user.farm,
            "houses": houses,
            "house_blocks": house_blocks,
            "active_page": "commands",
            "total_commands": total_commands,
            "pending_commands": pending_commands,
            "success_commands": success_commands
        }
    )