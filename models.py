from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from database import Base
from utils_time import thai_now


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    customer_code = Column(String, unique=True, nullable=False)
    customer_name = Column(String, nullable=False)
    farm_name = Column(String, nullable=False)
    phone = Column(String, default="")
    province = Column(String, default="")
    status = Column(String, default="ใช้งาน")

    farms = relationship("Farm", back_populates="customer")


class Farm(Base):
    __tablename__ = "farms"

    id = Column(Integer, primary_key=True, index=True)
    farm_code = Column(String, unique=True, nullable=False)
    farm_name = Column(String, nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"))
    province = Column(String, default="")
    district = Column(String, default="")
    house_count = Column(Integer, default=0)
    chicken_capacity = Column(Integer, default=0)
    status = Column(String, default="ใช้งาน")

    customer = relationship("Customer", back_populates="farms")
    houses = relationship("House", back_populates="farm")
    users = relationship("AppUser", back_populates="farm")
    automation_rules = relationship("AutomationRule", back_populates="farm")
    schedules = relationship("DeviceSchedule", back_populates="farm")


class House(Base):
    __tablename__ = "houses"

    id = Column(Integer, primary_key=True, index=True)
    house_code = Column(String, unique=True, nullable=False)
    house_name = Column(String, nullable=False)
    farm_id = Column(Integer, ForeignKey("farms.id"))
    width = Column(Integer, default=0)
    length = Column(Integer, default=0)
    chicken_capacity = Column(Integer, default=0)
    house_type = Column(String, default="")
    status = Column(String, default="ใช้งาน")

    farm = relationship("Farm", back_populates="houses")
    devices = relationship("Device", back_populates="house")
    schedules = relationship("DeviceSchedule", back_populates="house")


class AppUser(Base):
    __tablename__ = "app_users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, nullable=False)
    password = Column(String, nullable=False)
    display_name = Column(String, nullable=False)
    farm_id = Column(Integer, ForeignKey("farms.id"))
    role = Column(String, default="farm_user")
    status = Column(String, default="ใช้งาน")

    farm = relationship("Farm", back_populates="users")


class Device(Base):
    __tablename__ = "devices"

    id = Column(Integer, primary_key=True, index=True)
    device_code = Column(String, unique=True, nullable=False)
    device_name = Column(String, nullable=False)
    device_type = Column(String, nullable=False)
    house_id = Column(Integer, ForeignKey("houses.id"))
    status = Column(String, default="ออนไลน์")
    latest_value = Column(String, default="")
    unit = Column(String, default="")
    last_seen = Column(DateTime, nullable=True)
    api_key = Column(String, default="")

    house = relationship("House", back_populates="devices")
    logs = relationship("SensorLog", back_populates="device")
    alerts = relationship("Alert", back_populates="device")

    sensor_rules = relationship(
        "AutomationRule",
        foreign_keys="AutomationRule.sensor_device_id",
        back_populates="sensor_device"
    )

    target_rules = relationship(
        "AutomationRule",
        foreign_keys="AutomationRule.target_device_id",
        back_populates="target_device"
    )

    commands = relationship("DeviceCommand", back_populates="device")
    schedules = relationship("DeviceSchedule", back_populates="device")


class SensorLog(Base):
    __tablename__ = "sensor_logs"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(Integer, ForeignKey("devices.id"))
    value = Column(Float, default=0)
    unit = Column(String, default="")
    created_at = Column(DateTime, default=thai_now)

    device = relationship("Device", back_populates="logs")


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(Integer, ForeignKey("devices.id"))
    alert_type = Column(String, default="")
    message = Column(String, default="")
    value = Column(Float, default=0)
    unit = Column(String, default="")
    level = Column(String, default="warning")
    status = Column(String, default="ยังไม่อ่าน")
    created_at = Column(DateTime, default=thai_now)

    device = relationship("Device", back_populates="alerts")


class AutomationRule(Base):
    __tablename__ = "automation_rules"

    id = Column(Integer, primary_key=True, index=True)
    rule_name = Column(String, nullable=False)
    farm_id = Column(Integer, ForeignKey("farms.id"))
    sensor_device_id = Column(Integer, ForeignKey("devices.id"))
    condition_operator = Column(String, default=">=")
    condition_value = Column(Float, default=0)
    target_device_id = Column(Integer, ForeignKey("devices.id"))
    target_action = Column(String, default="ON")
    status = Column(String, default="เปิดใช้งาน")
    created_at = Column(DateTime, default=thai_now)

    farm = relationship("Farm", back_populates="automation_rules")

    sensor_device = relationship(
        "Device",
        foreign_keys=[sensor_device_id],
        back_populates="sensor_rules"
    )

    target_device = relationship(
        "Device",
        foreign_keys=[target_device_id],
        back_populates="target_rules"
    )


class DeviceCommand(Base):
    __tablename__ = "device_commands"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(Integer, ForeignKey("devices.id"))
    command = Column(String, default="")
    status = Column(String, default="รอดำเนินการ")
    created_at = Column(DateTime, default=thai_now)
    executed_at = Column(DateTime, nullable=True)

    device = relationship("Device", back_populates="commands")


class DeviceSchedule(Base):
    __tablename__ = "device_schedules"

    id = Column(Integer, primary_key=True, index=True)
    schedule_name = Column(String, nullable=False)

    farm_id = Column(Integer, ForeignKey("farms.id"))
    house_id = Column(Integer, ForeignKey("houses.id"))
    device_id = Column(Integer, ForeignKey("devices.id"))

    command = Column(String, default="ON")
    schedule_type = Column(String, default="daily")
    run_time = Column(String, default="")
    interval_minutes = Column(Integer, default=0)

    status = Column(String, default="เปิดใช้งาน")
    last_run_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=thai_now)

    farm = relationship("Farm", back_populates="schedules")
    house = relationship("House", back_populates="schedules")
    device = relationship("Device", back_populates="schedules")