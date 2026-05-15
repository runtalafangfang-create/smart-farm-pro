from fastapi import APIRouter, Request, Form, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from datetime import timedelta

from database import get_db
from models import Customer, Farm, AppUser, House, Device, SensorLog, Alert
from utils_time import thai_now


owner_router = APIRouter(prefix="/owner", tags=["Owner"])
templates = Jinja2Templates(directory="templates")


DEVICE_OFFLINE_SECONDS = 60


def refresh_device_online_status(db: Session):
    now = thai_now()
    offline_before = now - timedelta(seconds=DEVICE_OFFLINE_SECONDS)

    devices = db.query(Device).all()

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


@owner_router.get("/dashboard", response_class=HTMLResponse)
def owner_dashboard(request: Request, db: Session = Depends(get_db)):
    refresh_device_online_status(db)

    return templates.TemplateResponse(
        request=request,
        name="owner_dashboard.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "dashboard",
            "customers_count": db.query(Customer).count(),
            "farms_count": db.query(Farm).count(),
            "houses_count": db.query(House).count(),
            "devices_count": db.query(Device).count(),
            "online_devices_count": db.query(Device).filter(Device.status == "ออนไลน์").count(),
            "offline_devices_count": db.query(Device).filter(Device.status == "ออฟไลน์").count(),
            "maintenance_devices_count": db.query(Device).filter(Device.status == "ซ่อมบำรุง").count(),
            "users_count": db.query(AppUser).count(),
            "sensor_logs_count": db.query(SensorLog).count(),
            "alerts_count": db.query(Alert).count(),
            "unread_alerts_count": db.query(Alert).filter(Alert.status == "ยังไม่อ่าน").count()
        }
    )


@owner_router.get("/customers", response_class=HTMLResponse)
def owner_customers(request: Request, db: Session = Depends(get_db)):
    customers = db.query(Customer).order_by(Customer.id.desc()).all()
    return templates.TemplateResponse(
        request=request,
        name="owner_customers.html",
        context={"name": "เจ้าของระบบ", "active_page": "customers", "customers": customers}
    )


@owner_router.post("/customers/add")
def add_customer(
    customer_code: str = Form(...),
    customer_name: str = Form(...),
    farm_name: str = Form(...),
    phone: str = Form(""),
    province: str = Form(""),
    status: str = Form("ใช้งาน"),
    db: Session = Depends(get_db)
):
    if not db.query(Customer).filter(Customer.customer_code == customer_code).first():
        db.add(Customer(
            customer_code=customer_code,
            customer_name=customer_name,
            farm_name=farm_name,
            phone=phone,
            province=province,
            status=status
        ))
        db.commit()

    return RedirectResponse(url="/owner/customers", status_code=303)


@owner_router.get("/customers/view/{customer_id}", response_class=HTMLResponse)
def view_customer(customer_id: int, request: Request, db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()

    if not customer:
        return RedirectResponse(url="/owner/customers", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="owner_customer_detail.html",
        context={"name": "เจ้าของระบบ", "active_page": "customers", "customer": customer}
    )


@owner_router.get("/customers/edit/{customer_id}", response_class=HTMLResponse)
def edit_customer(customer_id: int, request: Request, db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()

    if not customer:
        return RedirectResponse(url="/owner/customers", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="owner_customer_edit.html",
        context={"name": "เจ้าของระบบ", "active_page": "customers", "customer": customer}
    )


@owner_router.post("/customers/update/{customer_id}")
def update_customer(
    customer_id: int,
    customer_code: str = Form(...),
    customer_name: str = Form(...),
    farm_name: str = Form(...),
    phone: str = Form(""),
    province: str = Form(""),
    status: str = Form("ใช้งาน"),
    db: Session = Depends(get_db)
):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()

    if customer:
        customer.customer_code = customer_code
        customer.customer_name = customer_name
        customer.farm_name = farm_name
        customer.phone = phone
        customer.province = province
        customer.status = status
        db.commit()

    return RedirectResponse(url="/owner/customers", status_code=303)


@owner_router.post("/customers/delete/{customer_id}")
def delete_customer(customer_id: int, db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()

    if customer:
        db.delete(customer)
        db.commit()

    return RedirectResponse(url="/owner/customers", status_code=303)


@owner_router.get("/farms", response_class=HTMLResponse)
def owner_farms(request: Request, db: Session = Depends(get_db)):
    customers = db.query(Customer).order_by(Customer.customer_name.asc()).all()
    farms = db.query(Farm).order_by(Farm.id.desc()).all()

    return templates.TemplateResponse(
        request=request,
        name="owner_farms.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "farms",
            "customers": customers,
            "farms": farms
        }
    )


@owner_router.post("/farms/add")
def add_farm(
    farm_code: str = Form(...),
    farm_name: str = Form(...),
    customer_id: int = Form(...),
    province: str = Form(""),
    district: str = Form(""),
    house_count: int = Form(0),
    chicken_capacity: int = Form(0),
    status: str = Form("ใช้งาน"),
    db: Session = Depends(get_db)
):
    if not db.query(Farm).filter(Farm.farm_code == farm_code).first():
        db.add(Farm(
            farm_code=farm_code,
            farm_name=farm_name,
            customer_id=customer_id,
            province=province,
            district=district,
            house_count=house_count,
            chicken_capacity=chicken_capacity,
            status=status
        ))
        db.commit()

    return RedirectResponse(url="/owner/farms", status_code=303)


@owner_router.get("/farms/view/{farm_id}", response_class=HTMLResponse)
def view_farm(farm_id: int, request: Request, db: Session = Depends(get_db)):
    farm = db.query(Farm).filter(Farm.id == farm_id).first()

    if not farm:
        return RedirectResponse(url="/owner/farms", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="owner_farm_detail.html",
        context={"name": "เจ้าของระบบ", "active_page": "farms", "farm": farm}
    )


@owner_router.get("/farms/edit/{farm_id}", response_class=HTMLResponse)
def edit_farm(farm_id: int, request: Request, db: Session = Depends(get_db)):
    farm = db.query(Farm).filter(Farm.id == farm_id).first()
    customers = db.query(Customer).order_by(Customer.customer_name.asc()).all()

    if not farm:
        return RedirectResponse(url="/owner/farms", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="owner_farm_edit.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "farms",
            "farm": farm,
            "customers": customers
        }
    )


@owner_router.post("/farms/update/{farm_id}")
def update_farm(
    farm_id: int,
    farm_code: str = Form(...),
    farm_name: str = Form(...),
    customer_id: int = Form(...),
    province: str = Form(""),
    district: str = Form(""),
    house_count: int = Form(0),
    chicken_capacity: int = Form(0),
    status: str = Form("ใช้งาน"),
    db: Session = Depends(get_db)
):
    farm = db.query(Farm).filter(Farm.id == farm_id).first()

    if farm:
        farm.farm_code = farm_code
        farm.farm_name = farm_name
        farm.customer_id = customer_id
        farm.province = province
        farm.district = district
        farm.house_count = house_count
        farm.chicken_capacity = chicken_capacity
        farm.status = status
        db.commit()

    return RedirectResponse(url="/owner/farms", status_code=303)


@owner_router.post("/farms/delete/{farm_id}")
def delete_farm(farm_id: int, db: Session = Depends(get_db)):
    farm = db.query(Farm).filter(Farm.id == farm_id).first()

    if farm:
        db.delete(farm)
        db.commit()

    return RedirectResponse(url="/owner/farms", status_code=303)


@owner_router.get("/houses", response_class=HTMLResponse)
def owner_houses(request: Request, db: Session = Depends(get_db)):
    farms = db.query(Farm).order_by(Farm.farm_name.asc()).all()
    houses = db.query(House).order_by(House.id.desc()).all()

    return templates.TemplateResponse(
        request=request,
        name="owner_houses.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "houses",
            "farms": farms,
            "houses": houses
        }
    )


@owner_router.post("/houses/add")
def add_house(
    house_code: str = Form(...),
    house_name: str = Form(...),
    farm_id: int = Form(...),
    width: int = Form(0),
    length: int = Form(0),
    chicken_capacity: int = Form(0),
    house_type: str = Form(""),
    status: str = Form("ใช้งาน"),
    db: Session = Depends(get_db)
):
    if not db.query(House).filter(House.house_code == house_code).first():
        db.add(House(
            house_code=house_code,
            house_name=house_name,
            farm_id=farm_id,
            width=width,
            length=length,
            chicken_capacity=chicken_capacity,
            house_type=house_type,
            status=status
        ))
        db.commit()

    return RedirectResponse(url="/owner/houses", status_code=303)


@owner_router.get("/houses/view/{house_id}", response_class=HTMLResponse)
def view_house(house_id: int, request: Request, db: Session = Depends(get_db)):
    house = db.query(House).filter(House.id == house_id).first()

    if not house:
        return RedirectResponse(url="/owner/houses", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="owner_house_detail.html",
        context={"name": "เจ้าของระบบ", "active_page": "houses", "house": house}
    )


@owner_router.get("/houses/edit/{house_id}", response_class=HTMLResponse)
def edit_house(house_id: int, request: Request, db: Session = Depends(get_db)):
    house = db.query(House).filter(House.id == house_id).first()
    farms = db.query(Farm).order_by(Farm.farm_name.asc()).all()

    if not house:
        return RedirectResponse(url="/owner/houses", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="owner_house_edit.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "houses",
            "house": house,
            "farms": farms
        }
    )


@owner_router.post("/houses/update/{house_id}")
def update_house(
    house_id: int,
    house_code: str = Form(...),
    house_name: str = Form(...),
    farm_id: int = Form(...),
    width: int = Form(0),
    length: int = Form(0),
    chicken_capacity: int = Form(0),
    house_type: str = Form(""),
    status: str = Form("ใช้งาน"),
    db: Session = Depends(get_db)
):
    house = db.query(House).filter(House.id == house_id).first()

    if house:
        house.house_code = house_code
        house.house_name = house_name
        house.farm_id = farm_id
        house.width = width
        house.length = length
        house.chicken_capacity = chicken_capacity
        house.house_type = house_type
        house.status = status
        db.commit()

    return RedirectResponse(url="/owner/houses", status_code=303)


@owner_router.post("/houses/delete/{house_id}")
def delete_house(house_id: int, db: Session = Depends(get_db)):
    house = db.query(House).filter(House.id == house_id).first()

    if house:
        db.delete(house)
        db.commit()

    return RedirectResponse(url="/owner/houses", status_code=303)


@owner_router.get("/devices", response_class=HTMLResponse)
def owner_devices(request: Request, db: Session = Depends(get_db)):
    refresh_device_online_status(db)

    houses = db.query(House).order_by(House.house_name.asc()).all()
    devices = db.query(Device).order_by(Device.id.desc()).all()

    return templates.TemplateResponse(
        request=request,
        name="owner_devices.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "devices",
            "houses": houses,
            "devices": devices,
            "offline_seconds": DEVICE_OFFLINE_SECONDS
        }
    )


@owner_router.post("/devices/add")
def add_device(
    device_code: str = Form(...),
    device_name: str = Form(...),
    device_type: str = Form(...),
    house_id: int = Form(...),
    status: str = Form("ออฟไลน์"),
    latest_value: str = Form(""),
    unit: str = Form(""),
    db: Session = Depends(get_db)
):
    if not db.query(Device).filter(Device.device_code == device_code).first():
        db.add(Device(
            device_code=device_code,
            device_name=device_name,
            device_type=device_type,
            house_id=house_id,
            status=status,
            latest_value=latest_value,
            unit=unit,
            last_seen=None
        ))
        db.commit()

    return RedirectResponse(url="/owner/devices", status_code=303)


@owner_router.get("/devices/view/{device_id}", response_class=HTMLResponse)
def view_device(device_id: int, request: Request, db: Session = Depends(get_db)):
    refresh_device_online_status(db)

    device = db.query(Device).filter(Device.id == device_id).first()

    if not device:
        return RedirectResponse(url="/owner/devices", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="owner_device_detail.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "devices",
            "device": device,
            "offline_seconds": DEVICE_OFFLINE_SECONDS
        }
    )


@owner_router.get("/devices/edit/{device_id}", response_class=HTMLResponse)
def edit_device(device_id: int, request: Request, db: Session = Depends(get_db)):
    device = db.query(Device).filter(Device.id == device_id).first()
    houses = db.query(House).order_by(House.house_name.asc()).all()

    if not device:
        return RedirectResponse(url="/owner/devices", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="owner_device_edit.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "devices",
            "device": device,
            "houses": houses
        }
    )


@owner_router.post("/devices/update/{device_id}")
def update_device(
    device_id: int,
    device_code: str = Form(...),
    device_name: str = Form(...),
    device_type: str = Form(...),
    house_id: int = Form(...),
    status: str = Form("ออฟไลน์"),
    latest_value: str = Form(""),
    unit: str = Form(""),
    db: Session = Depends(get_db)
):
    device = db.query(Device).filter(Device.id == device_id).first()

    if device:
        device.device_code = device_code
        device.device_name = device_name
        device.device_type = device_type
        device.house_id = house_id
        device.status = status
        device.latest_value = latest_value
        device.unit = unit

        if status == "ออฟไลน์":
            device.last_seen = None

        db.commit()

    return RedirectResponse(url="/owner/devices", status_code=303)


@owner_router.post("/devices/delete/{device_id}")
def delete_device(device_id: int, db: Session = Depends(get_db)):
    device = db.query(Device).filter(Device.id == device_id).first()

    if device:
        db.delete(device)
        db.commit()

    return RedirectResponse(url="/owner/devices", status_code=303)


@owner_router.get("/users", response_class=HTMLResponse)
def owner_users(request: Request, db: Session = Depends(get_db)):
    farms = db.query(Farm).order_by(Farm.farm_name.asc()).all()
    app_users = db.query(AppUser).order_by(AppUser.id.desc()).all()

    return templates.TemplateResponse(
        request=request,
        name="owner_users.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "users",
            "farms": farms,
            "app_users": app_users
        }
    )


@owner_router.post("/users/add")
def add_user(
    username: str = Form(...),
    password: str = Form(...),
    display_name: str = Form(...),
    farm_id: int = Form(...),
    role: str = Form("farm_user"),
    status: str = Form("ใช้งาน"),
    db: Session = Depends(get_db)
):
    if not db.query(AppUser).filter(AppUser.username == username).first():
        db.add(AppUser(
            username=username,
            password=password,
            display_name=display_name,
            farm_id=farm_id,
            role=role,
            status=status
        ))
        db.commit()

    return RedirectResponse(url="/owner/users", status_code=303)


@owner_router.get("/users/view/{user_id}", response_class=HTMLResponse)
def view_user(user_id: int, request: Request, db: Session = Depends(get_db)):
    app_user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if not app_user:
        return RedirectResponse(url="/owner/users", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="owner_user_detail.html",
        context={"name": "เจ้าของระบบ", "active_page": "users", "app_user": app_user}
    )


@owner_router.get("/users/edit/{user_id}", response_class=HTMLResponse)
def edit_user(user_id: int, request: Request, db: Session = Depends(get_db)):
    app_user = db.query(AppUser).filter(AppUser.id == user_id).first()
    farms = db.query(Farm).order_by(Farm.farm_name.asc()).all()

    if not app_user:
        return RedirectResponse(url="/owner/users", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="owner_user_edit.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "users",
            "app_user": app_user,
            "farms": farms
        }
    )


@owner_router.post("/users/update/{user_id}")
def update_user(
    user_id: int,
    username: str = Form(...),
    password: str = Form(""),
    display_name: str = Form(...),
    farm_id: int = Form(...),
    role: str = Form("farm_user"),
    status: str = Form("ใช้งาน"),
    db: Session = Depends(get_db)
):
    app_user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if app_user:
        app_user.username = username

        if password.strip() != "":
            app_user.password = password

        app_user.display_name = display_name
        app_user.farm_id = farm_id
        app_user.role = role
        app_user.status = status
        db.commit()

    return RedirectResponse(url="/owner/users", status_code=303)


@owner_router.post("/users/delete/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.id == user_id).first()

    if user:
        db.delete(user)
        db.commit()

    return RedirectResponse(url="/owner/users", status_code=303)


@owner_router.get("/sensor-logs", response_class=HTMLResponse)
def owner_sensor_logs(request: Request, db: Session = Depends(get_db)):
    logs = db.query(SensorLog).order_by(SensorLog.created_at.desc()).limit(200).all()

    return templates.TemplateResponse(
        request=request,
        name="owner_sensor_logs.html",
        context={
            "name": "เจ้าของระบบ",
            "active_page": "sensor_logs",
            "logs": logs
        }
    )


@owner_router.get("/settings", response_class=HTMLResponse)
def owner_settings(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="owner_settings.html",
        context={"name": "เจ้าของระบบ", "active_page": "settings"}
    )