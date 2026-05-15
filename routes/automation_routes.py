from fastapi import APIRouter, Request, Form, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from database import get_db
from models import (
    AppUser,
    Farm,
    House,
    Device,
    SensorLog,
    Alert,
    AutomationRule,
    DeviceCommand
)


automation_router = APIRouter(tags=["Automation"])
templates = Jinja2Templates(directory="templates")


def compare_value(value: float, operator: str, target: float) -> bool:
    if operator == ">":
        return value > target
    if operator == ">=":
        return value >= target
    if operator == "<":
        return value < target
    if operator == "<=":
        return value <= target
    if operator == "==":
        return value == target
    if operator == "!=":
        return value != target
    return False


def get_latest_sensor_value(db: Session, device_id: int):
    latest_log = (
        db.query(SensorLog)
        .filter(SensorLog.device_id == device_id)
        .order_by(SensorLog.id.desc())
        .first()
    )

    if latest_log:
        return latest_log.value, latest_log.unit

    device = db.query(Device).filter(Device.id == device_id).first()

    if device and device.latest_value not in [None, ""]:
        try:
            return float(device.latest_value), device.unit
        except ValueError:
            return None, device.unit

    return None, ""


def create_command_if_not_pending(db: Session, device_id: int, command: str):
    pending_command = (
        db.query(DeviceCommand)
        .filter(
            DeviceCommand.device_id == device_id,
            DeviceCommand.command == command,
            DeviceCommand.status == "รอดำเนินการ"
        )
        .first()
    )

    if pending_command:
        return False

    db.add(DeviceCommand(
        device_id=device_id,
        command=command,
        status="รอดำเนินการ"
    ))

    return True


def run_automation_engine(
    db: Session,
    farm_id: int | None = None,
    house_id: int | None = None
):
    rules_query = (
        db.query(AutomationRule)
        .filter(AutomationRule.status == "เปิดใช้งาน")
        .order_by(AutomationRule.id.asc())
    )

    if farm_id:
        rules_query = rules_query.filter(AutomationRule.farm_id == farm_id)

    rules = rules_query.all()

    executed_count = 0
    skipped_count = 0

    for rule in rules:
        sensor_device = rule.sensor_device
        target_device = rule.target_device

        if not sensor_device or not target_device:
            skipped_count += 1
            continue

        if not sensor_device.house or not target_device.house:
            skipped_count += 1
            continue

        if sensor_device.house_id != target_device.house_id:
            skipped_count += 1
            continue

        if sensor_device.house.farm_id != rule.farm_id:
            skipped_count += 1
            continue

        if target_device.house.farm_id != rule.farm_id:
            skipped_count += 1
            continue

        if house_id and sensor_device.house_id != house_id:
            skipped_count += 1
            continue

        latest_value, unit = get_latest_sensor_value(db, sensor_device.id)

        if latest_value is None:
            skipped_count += 1
            continue

        is_match = compare_value(
            latest_value,
            rule.condition_operator,
            rule.condition_value
        )

        if not is_match:
            continue

        created = create_command_if_not_pending(
            db=db,
            device_id=target_device.id,
            command=rule.target_action
        )

        if created:
            executed_count += 1

            db.add(Alert(
                device_id=sensor_device.id,
                alert_type="automation",
                message=(
                    f"Automation: {rule.rule_name} | "
                    f"{sensor_device.device_name} = {latest_value} {unit} "
                    f"{rule.condition_operator} {rule.condition_value} "
                    f"จึงสั่ง {target_device.device_name} = {rule.target_action}"
                ),
                value=latest_value,
                unit=unit,
                level="info",
                status="ยังไม่อ่าน"
            ))

    db.commit()

    return {
        "executed_count": executed_count,
        "skipped_count": skipped_count
    }


@automation_router.get("/owner/automation", response_class=HTMLResponse)
def owner_automation(request: Request, db: Session = Depends(get_db)):
    farms = db.query(Farm).order_by(Farm.farm_name.asc()).all()
    houses = db.query(House).order_by(House.house_name.asc()).all()
    devices = db.query(Device).order_by(Device.device_name.asc()).all()
    rules = db.query(AutomationRule).order_by(AutomationRule.id.desc()).all()

    house_blocks = []

    for house in houses:
        house_devices = (
            db.query(Device)
            .filter(Device.house_id == house.id)
            .order_by(Device.device_name.asc())
            .all()
        )

        device_ids = [device.id for device in house_devices]

        house_rules = (
            db.query(AutomationRule)
            .filter(AutomationRule.sensor_device_id.in_(device_ids))
            .order_by(AutomationRule.id.desc())
            .all()
            if device_ids else []
        )

        house_blocks.append({
            "house": house,
            "farm": house.farm,
            "devices": house_devices,
            "rules": house_rules
        })

    return templates.TemplateResponse(
        request=request,
        name="owner_automation.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "automation",
            "farms": farms,
            "houses": houses,
            "devices": devices,
            "rules": rules,
            "house_blocks": house_blocks
        }
    )


@automation_router.post("/owner/automation/add")
def owner_add_automation(
    rule_name: str = Form(...),
    farm_id: int = Form(...),
    sensor_device_id: int = Form(...),
    condition_operator: str = Form(...),
    condition_value: float = Form(...),
    target_device_id: int = Form(...),
    target_action: str = Form(...),
    status: str = Form("เปิดใช้งาน"),
    db: Session = Depends(get_db)
):
    sensor_device = db.query(Device).filter(Device.id == sensor_device_id).first()
    target_device = db.query(Device).filter(Device.id == target_device_id).first()

    if not sensor_device or not target_device:
        return RedirectResponse(url="/owner/automation", status_code=303)

    if not sensor_device.house or not target_device.house:
        return RedirectResponse(url="/owner/automation", status_code=303)

    if sensor_device.house_id != target_device.house_id:
        return RedirectResponse(url="/owner/automation", status_code=303)

    if sensor_device.house.farm_id != farm_id:
        return RedirectResponse(url="/owner/automation", status_code=303)

    if target_device.house.farm_id != farm_id:
        return RedirectResponse(url="/owner/automation", status_code=303)

    db.add(AutomationRule(
        rule_name=rule_name,
        farm_id=farm_id,
        sensor_device_id=sensor_device_id,
        condition_operator=condition_operator,
        condition_value=condition_value,
        target_device_id=target_device_id,
        target_action=target_action,
        status=status
    ))

    db.commit()

    return RedirectResponse(url="/owner/automation", status_code=303)


@automation_router.post("/owner/automation/delete/{rule_id}")
def owner_delete_automation(rule_id: int, db: Session = Depends(get_db)):
    rule = db.query(AutomationRule).filter(AutomationRule.id == rule_id).first()

    if rule:
        db.delete(rule)
        db.commit()

    return RedirectResponse(url="/owner/automation", status_code=303)


@automation_router.post("/owner/automation/run")
def owner_run_automation(db: Session = Depends(get_db)):
    run_automation_engine(db=db)
    return RedirectResponse(url="/owner/automation", status_code=303)


@automation_router.post("/owner/automation/run/house/{house_id}")
def owner_run_automation_by_house(house_id: int, db: Session = Depends(get_db)):
    house = db.query(House).filter(House.id == house_id).first()

    if house:
        run_automation_engine(
            db=db,
            farm_id=house.farm_id,
            house_id=house.id
        )

    return RedirectResponse(url="/owner/automation", status_code=303)


@automation_router.get("/user/automation/{user_id}", response_class=HTMLResponse)
def user_automation(user_id: int, request: Request, db: Session = Depends(get_db)):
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

    for house in houses:
        devices = (
            db.query(Device)
            .filter(Device.house_id == house.id)
            .order_by(Device.device_name.asc())
            .all()
        )

        device_ids = [device.id for device in devices]

        rules = (
            db.query(AutomationRule)
            .filter(
                AutomationRule.farm_id == user.farm_id,
                AutomationRule.sensor_device_id.in_(device_ids)
            )
            .order_by(AutomationRule.id.desc())
            .all()
            if device_ids else []
        )

        house_blocks.append({
            "house": house,
            "devices": devices,
            "rules": rules
        })

    return templates.TemplateResponse(
        request=request,
        name="user_automation.html",
        context={
            "user": user,
            "farm": user.farm,
            "houses": houses,
            "house_blocks": house_blocks,
            "active_page": "automation"
        }
    )


@automation_router.post("/user/automation/add/{user_id}")
def user_add_automation(
    user_id: int,
    rule_name: str = Form(...),
    sensor_device_id: int = Form(...),
    condition_operator: str = Form(...),
    condition_value: float = Form(...),
    target_device_id: int = Form(...),
    target_action: str = Form(...),
    status: str = Form("เปิดใช้งาน"),
    db: Session = Depends(get_db)
):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    sensor_device = db.query(Device).filter(Device.id == sensor_device_id).first()
    target_device = db.query(Device).filter(Device.id == target_device_id).first()

    if not sensor_device or not target_device:
        return RedirectResponse(url=f"/user/automation/{user.id}", status_code=303)

    if not sensor_device.house or not target_device.house:
        return RedirectResponse(url=f"/user/automation/{user.id}", status_code=303)

    if sensor_device.house.farm_id != user.farm_id:
        return RedirectResponse(url=f"/user/automation/{user.id}", status_code=303)

    if target_device.house.farm_id != user.farm_id:
        return RedirectResponse(url=f"/user/automation/{user.id}", status_code=303)

    if sensor_device.house_id != target_device.house_id:
        return RedirectResponse(url=f"/user/automation/{user.id}", status_code=303)

    db.add(AutomationRule(
        rule_name=rule_name,
        farm_id=user.farm_id,
        sensor_device_id=sensor_device_id,
        condition_operator=condition_operator,
        condition_value=condition_value,
        target_device_id=target_device_id,
        target_action=target_action,
        status=status
    ))

    db.commit()

    return RedirectResponse(url=f"/user/automation/{user.id}", status_code=303)


@automation_router.post("/user/automation/delete/{user_id}/{rule_id}")
def user_delete_automation(user_id: int, rule_id: int, db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    rule = (
        db.query(AutomationRule)
        .filter(
            AutomationRule.id == rule_id,
            AutomationRule.farm_id == user.farm_id
        )
        .first()
    )

    if rule:
        if rule.sensor_device and rule.sensor_device.house:
            if rule.sensor_device.house.farm_id == user.farm_id:
                db.delete(rule)
                db.commit()

    return RedirectResponse(url=f"/user/automation/{user.id}", status_code=303)


@automation_router.post("/user/automation/run/{user_id}")
def user_run_automation(user_id: int, db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    run_automation_engine(
        db=db,
        farm_id=user.farm_id
    )

    return RedirectResponse(url=f"/user/automation/{user.id}", status_code=303)


@automation_router.post("/user/automation/run/house/{user_id}/{house_id}")
def user_run_automation_by_house(user_id: int, house_id: int, db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not user:
        return RedirectResponse(url="/", status_code=303)

    house = (
        db.query(House)
        .filter(
            House.id == house_id,
            House.farm_id == user.farm_id
        )
        .first()
    )

    if house:
        run_automation_engine(
            db=db,
            farm_id=user.farm_id,
            house_id=house.id
        )

    return RedirectResponse(url=f"/user/automation/{user.id}", status_code=303)