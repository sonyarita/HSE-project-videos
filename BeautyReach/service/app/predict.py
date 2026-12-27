import math
import re
from hashlib import sha256
from pathlib import Path

import joblib
import pandas as pd

from app.schemas import Video

VERSION = "ridge-tfidf-2026-12-06"
MODEL_PATH = Path(__file__).resolve().parents[1] / "model" / "selected_model.joblib"
CHECKSUM = "99ad8f530a25a85cc78d5f7112b3c2f23a313ac679ab8de610fca457c366e381"

if sha256(MODEL_PATH.read_bytes()).hexdigest() != CHECKSUM:
    raise RuntimeError("Файл модели отличается от версии из чекпойнта 3")

artifact = joblib.load(MODEL_PATH)
model = artifact["model"]


def features(video: Video) -> pd.DataFrame:
    title = video.title
    hour = video.published_at.hour
    weekday = video.published_at.weekday()
    angle = 2 * math.pi * hour / 24

    # Повторяем признаки из ML.ipynb. Время уже переведено в UTC.
    row = {
        "title": title,
        "log_duration": math.log1p(video.duration_s),
        "title_length": len(title),
        "hashtags": title.count("#"),
        "hour": hour,
        "weekend": int(weekday >= 5),
        "hour_sin": math.sin(angle),
        "hour_cos": math.cos(angle),
        "weekday": weekday,
        "words": len(title.split()),
        "questions": title.count("?"),
        "exclamations": title.count("!"),
        "upper_share": len(re.findall("[A-Z]", title)) / len(title),
    }
    keywords = {
        "skin": "skin|sunscreen|serum|cleanser",
        "makeup": "makeup|lipstick|eyeliner|concealer",
        "hair": "hair|shampoo|braid|wig",
        "fragrance": "perfume|fragrance|cologne",
        "nails": "nail|lash|brow|manicure",
    }
    for name, pattern in keywords.items():
        row["kw_" + name] = int(bool(re.search(pattern, title, re.IGNORECASE)))
    return pd.DataFrame([row])


def predict_log(video: Video) -> float:
    prediction = model.predict(features(video))[0]
    return max(float(prediction), 0.0)


def predict(video: Video) -> int:
    result = predict_log(video)
    if not math.isfinite(result) or result >= math.log(2**63):
        raise ValueError("Прогноз вне допустимого диапазона")
    return round(math.expm1(result))
