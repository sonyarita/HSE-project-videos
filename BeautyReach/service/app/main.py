from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import auth, history, predict
from app.database import Prediction, get_db
from app.schemas import Deleted, Error, Health, History, Info, Login, Record, Result, Token, Video

app = FastAPI(
    title="BeautyReach",
    version="1.0.0",
    description=(
        "Прогноз просмотров англоязычных Beauty-видео на YouTube. "
        "POST /forward сохраняет прогноз в общей истории. Для чтения и удаления истории "
        "получите токен в POST /login и вставьте access_token в Authorize."
    ),
)

db_error = {503: {"model": Error, "description": "База данных недоступна"}}
private_errors = {
    **db_error,
    401: {"model": Error, "description": "Нужен действующий JWT"},
    403: {"model": Error, "description": "Нужны права администратора"},
}


@app.exception_handler(SQLAlchemyError)
def unavailable(request: Request, error: SQLAlchemyError):
    return JSONResponse(status_code=503, content={"detail": "База данных недоступна"})


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, error: RequestValidationError):
    # Не возвращаем введённый пароль в сообщении об ошибке.
    details = [
        {"loc": item["loc"], "msg": item["msg"], "type": item["type"]}
        for item in error.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": details})


@app.get("/info", summary="Назначение сервиса и модель")
def info() -> Info:
    return Info(
        description="Прогноз просмотров англоязычного Beauty-видео на YouTube",
        model_version=predict.VERSION, model="Ridge (alpha=3) + TF-IDF", horizon_days=7,
    )


@app.get("/health", summary="Готовность сервиса и таблицы прогнозов", responses=db_error)
def health(db: Session = Depends(get_db)) -> Health:
    db.execute(select(Prediction.id).limit(1))
    return Health(status="ok")


@app.post("/forward", summary="Получить прогноз и сохранить его", responses={
    **db_error, 400: {"model": Error, "description": "Прогноз вне допустимого диапазона"},
})
def forward(video: Video, db: Session = Depends(get_db)) -> Result:
    try:
        views = predict.predict(video)
    except ValueError as error:
        raise HTTPException(400, "Не удалось рассчитать прогноз для этих данных") from error
    record = history.save_prediction(db, video, views)
    return Result.model_validate(record, from_attributes=True)


@app.post("/login", summary="Получить токен на 30 минут", responses={
    401: {"model": Error, "description": "Неверный логин или пароль"},
})
def login(data: Login) -> Token:
    """Введите admin и значение ADMIN_PASSWORD из локального файла .env."""
    return auth.issue_token(data)


@app.get("/history", summary="История прогнозов от новых к старым",
         dependencies=[Depends(auth.require_admin)], responses=private_errors)
def list_history(
    q: str | None = Query(None, min_length=1, max_length=100, pattern=r"^[^\x00]+$",
                          description="Часть заголовка без учёта регистра"),
    limit: int = Query(20, ge=1, le=100, description="Размер страницы"),
    offset: int = Query(0, ge=0, le=2**31 - 1, description="Сколько записей пропустить"),
    db: Session = Depends(get_db),
) -> History:
    return history.get_history(db, q, limit, offset)


@app.get("/history/{record_id}", summary="Посмотреть один прогноз",
         dependencies=[Depends(auth.require_admin)], responses={
             **private_errors, 404: {"model": Error, "description": "Прогноз не найден"},
         })
def get_record(record_id: int, db: Session = Depends(get_db)) -> Record:
    record = db.get(Prediction, record_id) if 0 < record_id <= 2**31 - 1 else None
    if record is None:
        raise HTTPException(404, "Прогноз не найден")
    return Record.model_validate(record, from_attributes=True)


@app.delete("/history", summary="Удалить всю историю прогнозов",
            dependencies=[Depends(auth.require_admin)], responses=private_errors)
def delete_history(db: Session = Depends(get_db)) -> Deleted:
    """Операция необратима. Возвращает число удалённых записей."""
    return Deleted(deleted=history.clear_history(db))
