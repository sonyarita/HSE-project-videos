from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.database import Prediction
from app.predict import VERSION
from app.schemas import History, Record, Video


def save_prediction(db: Session, video: Video, views: int) -> Prediction:
    record = Prediction(**video.model_dump(), predicted_views_d7=views, model_version=VERSION)
    db.add(record)
    db.commit()
    return record


def get_history(db: Session, query: str | None, limit: int, offset: int) -> History:
    statement = select(Prediction)
    if query:
        statement = statement.where(Prediction.title.icontains(query, autoescape=True))
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    page = statement.order_by(Prediction.id.desc()).offset(offset).limit(limit)
    items = [Record.model_validate(row, from_attributes=True) for row in db.scalars(page)]
    return History(total=total, limit=limit, offset=offset, items=items)


def clear_history(db: Session) -> int:
    result = db.execute(delete(Prediction))
    db.commit()
    return result.rowcount
