import sqlite3


DB_NAME = "smartfarm.db"


def add_column_if_not_exists(cursor, table_name, column_name, column_sql):
    cursor.execute(f"PRAGMA table_info({table_name})")
    columns = [column[1] for column in cursor.fetchall()]

    if column_name not in columns:
        cursor.execute(
            f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_sql}"
        )
        print(f"เพิ่ม column {column_name} ใน {table_name} สำเร็จ")
    else:
        print(f"column {column_name} มีอยู่แล้ว")


def create_device_schedules_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS device_schedules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            schedule_name VARCHAR NOT NULL,
            farm_id INTEGER,
            house_id INTEGER,
            device_id INTEGER,
            command VARCHAR DEFAULT 'ON',
            schedule_type VARCHAR DEFAULT 'daily',
            run_time VARCHAR DEFAULT '',
            interval_minutes INTEGER DEFAULT 0,
            status VARCHAR DEFAULT 'เปิดใช้งาน',
            last_run_at DATETIME,
            created_at DATETIME,
            FOREIGN KEY(farm_id) REFERENCES farms(id),
            FOREIGN KEY(house_id) REFERENCES houses(id),
            FOREIGN KEY(device_id) REFERENCES devices(id)
        )
    """)
    print("ตรวจสอบ/สร้างตาราง device_schedules สำเร็จ")


def main():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    add_column_if_not_exists(cursor, "devices", "last_seen", "DATETIME")
    add_column_if_not_exists(cursor, "devices", "api_key", "VARCHAR DEFAULT ''")
    add_column_if_not_exists(cursor, "device_commands", "executed_at", "DATETIME")

    create_device_schedules_table(cursor)

    conn.commit()
    conn.close()

    print("อัปเดตฐานข้อมูลสำเร็จ")


if __name__ == "__main__":
    main()