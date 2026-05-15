from datetime import datetime, timezone, timedelta


THAILAND_TZ = timezone(timedelta(hours=7))


def thai_now():
    return datetime.now(THAILAND_TZ).replace(tzinfo=None)