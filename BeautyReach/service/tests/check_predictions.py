"""Сверка с CSV из ML.ipynb, поданным на стандартный ввод."""

import csv
import math
import sys

from app.predict import predict_log
from app.schemas import Video

errors = []
mismatches = 0
for row in csv.DictReader(sys.stdin):
    video = Video(title=row["title"], duration_s=int(float(row["duration_s"])),
                  published_at=row["published_at"])
    actual = predict_log(video)
    expected = float(row["Ridge word a=3"])
    errors.append(abs(actual - expected))
    if round(math.expm1(actual)) != round(math.expm1(expected)):
        mismatches += 1

print(f"Проверено {len(errors)}, максимальная разница логарифмов {max(errors):.3g}")
print(f"Расхождений в просмотрах после округления {mismatches}")
assert len(errors) == 1449 and max(errors) < 1e-8 and mismatches == 0
