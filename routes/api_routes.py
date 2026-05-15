from fastapi import APIRouter, Depends, Form
from sqlalchemy.orm import Session

from database import get_db
from models import (
    Device,
    SensorLog,
    Alert,
    AutomationRule,
    DeviceCommand
)
from utils_time import thai_now


api_router = APIRouter(
    prefix="/api",
    tags=["API"]
)


TEMP_ALERT_VALUE = 35.0


def check_condition(value, operator, condition_value):
    if operator == ">=":
        return value >= condition_value

    if operator == ">":
        return value > condition_value

    if operator == "<=":
        return value <= condition_value

    if operator == "<":
        return value < condition_value

    if operator == "==":
        return value == condition_value

    if operator == "!=":
        return value != condition_value

    return False


def validate_device_api_key(device, api_key):
    if not device.api_key:
        return True

    return device.api_key == api_key


def touch_device_online(device):
    device.status = "ออนไลน์"
    device.last_seen = thai_now()


@api_router.post("/device/data")
def receive_device_data(
    device_code: str = Form(...),
    value: float = Form(...),
    unit: str = Form(""),
    api_key: str = Form(""),
    db: Session = Depends(get_db)
):
    device = db.query(Device).filter(
        Device.device_code == device_code
    ).first()

    if not device:
        return {
            "success": False,
            "message": "ไม่พบอุปกรณ์ในระบบ"
        }

    if not validate_device_api_key(device, api_key):
        return {
            "success": False,
            "message": "API KEY ไม่ถูกต้อง"
        }

    device.latest_value = str(value)
    device.unit = unit
    touch_device_online(device)

    db.add(SensorLog(
        device_id=device.id,
        value=value,
        unit=unit
    ))

    alert_created = False
    automation_commands_created = 0

    if (
        device.device_type == "Temperature Sensor"
        and value >= TEMP_ALERT_VALUE
    ):
        db.add(Alert(
            device_id=device.id,
            alert_type="อุณหภูมิสูง",
            message=f"อุณหภูมิสูงเกินกำหนด {value} {unit}",
            value=value,
            unit=unit,
            level="danger",
            status="ยังไม่อ่าน"
        ))

        alert_created = True

    rules = db.query(AutomationRule).filter(
        AutomationRule.sensor_device_id == device.id,
        AutomationRule.status == "เปิดใช้งาน"
    ).all()

    for rule in rules:
        target_device = rule.target_device

        if not target_device:
            continue

        if not device.house or not target_device.house:
            continue

        if device.house_id != target_device.house_id:
            continue

        if device.house.farm_id != rule.farm_id:
            continue

        if target_device.house.farm_id != rule.farm_id:
            continue

        matched = check_condition(
            value=value,
            operator=rule.condition_operator,
            condition_value=rule.condition_value
        )

        if matched:
            existing_command = db.query(DeviceCommand).filter(
                DeviceCommand.device_id == rule.target_device_id,
                DeviceCommand.command == rule.target_action,
                DeviceCommand.status == "รอดำเนินการ"
            ).first()

            if not existing_command:
                db.add(DeviceCommand(
                    device_id=rule.target_device_id,
                    command=rule.target_action,
                    status="รอดำเนินการ"
                ))

                automation_commands_created += 1

    db.commit()

    return {
        "success": True,
        "message": "บันทึกข้อมูลสำเร็จ",
        "device_code": device.device_code,
        "device_name": device.device_name,
        "value": value,
        "unit": unit,
        "device_status": device.status,
        "last_seen": device.last_seen.strftime("%d/%m/%Y %H:%M:%S"),
        "alert_created": alert_created,
        "automation_commands_created": automation_commands_created
    }


@api_router.get("/device/check/{device_code}")
def check_device(
    device_code: str,
    api_key: str = "",
    db: Session = Depends(get_db)
):
    device = db.query(Device).filter(
        Device.device_code == device_code
    ).first()

    if not device:
        return {
            "success": False,
            "message": "ไม่พบอุปกรณ์"
        }

    if not validate_device_api_key(device, api_key):
        return {
            "success": False,
            "message": "API KEY ไม่ถูกต้อง"
        }

    touch_device_online(device)
    db.commit()

    return {
        "success": True,
        "device_code": device.device_code,
        "device_name": device.device_name,
        "device_type": device.device_type,
        "status": device.status,
        "latest_value": device.latest_value,
        "unit": device.unit,
        "last_seen": device.last_seen.strftime("%d/%m/%Y %H:%M:%S") if device.last_seen else None
    }


@api_router.get("/device/command/{device_code}")
def get_device_command(
    device_code: str,
    api_key: str = "",
    db: Session = Depends(get_db)
):
    device = db.query(Device).filter(
        Device.device_code == device_code
    ).first()

    if not device:
        return {
            "success": False,
            "message": "ไม่พบอุปกรณ์",
            "command": None
        }

    if not validate_device_api_key(device, api_key):
        return {
            "success": False,
            "message": "API KEY ไม่ถูกต้อง",
            "command": None
        }

    touch_device_online(device)

    command = db.query(DeviceCommand).filter(
        DeviceCommand.device_id == device.id,
        DeviceCommand.status == "รอดำเนินการ"
    ).order_by(
        DeviceCommand.created_at.asc()
    ).first()

    db.commit()

    if not command:
        return {
            "success": True,
            "message": "ไม่มีคำสั่งใหม่",
            "device_code": device.device_code,
            "command_id": None,
            "command": None
        }

    return {
        "success": True,
        "message": "พบคำสั่งใหม่",
        "device_code": device.device_code,
        "command_id": command.id,
        "command": command.command
    }


@api_router.get("/device/{device_code}/commands")
def get_device_commands(
    device_code: str,
    api_key: str = "",
    db: Session = Depends(get_db)
):
    device = db.query(Device).filter(
        Device.device_code == device_code
    ).first()

    if not device:
        return {
            "success": False,
            "message": "ไม่พบอุปกรณ์",
            "commands": []
        }

    if not validate_device_api_key(device, api_key):
        return {
            "success": False,
            "message": "API KEY ไม่ถูกต้อง",
            "commands": []
        }

    touch_device_online(device)

    commands = db.query(DeviceCommand).filter(
        DeviceCommand.device_id == device.id,
        DeviceCommand.status == "รอดำเนินการ"
    ).order_by(
        DeviceCommand.created_at.asc()
    ).all()

    db.commit()

    return {
        "success": True,
        "message": "ดึงคำสั่งสำเร็จ",
        "device_code": device.device_code,
        "device_name": device.device_name,
        "commands": [
            {
                "command_id": command.id,
                "command": command.command,
                "status": command.status
            }
            for command in commands
        ]
    }


@api_router.post("/device/command/done")
def mark_command_done(
    command_id: int = Form(...),
    api_key: str = Form(""),
    db: Session = Depends(get_db)
):
    command = db.query(DeviceCommand).filter(
        DeviceCommand.id == command_id
    ).first()

    if not command:
        return {
            "success": False,
            "message": "ไม่พบคำสั่ง"
        }

    if not command.device:
        return {
            "success": False,
            "message": "ไม่พบอุปกรณ์"
        }

    if not validate_device_api_key(command.device, api_key):
        return {
            "success": False,
            "message": "API KEY ไม่ถูกต้อง"
        }

    command.status = "สำเร็จ"
    command.executed_at = thai_now()

    touch_device_online(command.device)

    db.commit()

    return {
        "success": True,
        "message": "อัปเดตสถานะคำสั่งสำเร็จ",
        "command_id": command.id,
        "status": command.status,
        "executed_at": command.executed_at.strftime("%d/%m/%Y %H:%M:%S")
    }


@api_router.post("/device/{device_code}/command-done/{command_id}")
def mark_device_command_done(
    device_code: str,
    command_id: int,
    api_key: str = Form(""),
    db: Session = Depends(get_db)
):
    device = db.query(Device).filter(
        Device.device_code == device_code
    ).first()

    if not device:
        return {
            "success": False,
            "message": "ไม่พบอุปกรณ์"
        }

    if not validate_device_api_key(device, api_key):
        return {
            "success": False,
            "message": "API KEY ไม่ถูกต้อง"
        }

    touch_device_online(device)

    command = db.query(DeviceCommand).filter(
        DeviceCommand.id == command_id,
        DeviceCommand.device_id == device.id
    ).first()

    if not command:
        db.commit()
        return {
            "success": False,
            "message": "ไม่พบคำสั่งของอุปกรณ์นี้"
        }

    command.status = "สำเร็จ"
    command.executed_at = thai_now()

    db.commit()

    return {
        "success": True,
        "message": "อุปกรณ์ทำคำสั่งสำเร็จแล้ว",
        "device_code": device.device_code,
        "command_id": command.id,
        "command": command.command,
        "status": command.status,
        "last_seen": device.last_seen.strftime("%d/%m/%Y %H:%M:%S"),
        "executed_at": command.executed_at.strftime("%d/%m/%Y %H:%M:%S")
    }


@api_router.get("/device/ping/{device_code}")
def device_ping(
    device_code: str,
    api_key: str = "",
    db: Session = Depends(get_db)
):
    device = db.query(Device).filter(
        Device.device_code == device_code
    ).first()

    if not device:
        return {
            "success": False,
            "message": "ไม่พบอุปกรณ์"
        }

    if not validate_device_api_key(device, api_key):
        return {
            "success": False,
            "message": "API KEY ไม่ถูกต้อง"
        }

    touch_device_online(device)

    db.commit()

    return {
        "success": True,
        "message": "PING สำเร็จ",
        "device_code": device.device_code,
        "status": device.status,
        "last_seen": device.last_seen.strftime("%d/%m/%Y %H:%M:%S")
    }