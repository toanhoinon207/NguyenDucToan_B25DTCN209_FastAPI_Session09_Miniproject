import re
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, Request, HTTPException, status, Response
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field

app = FastAPI()
tasks_db = []

class TaskCreateSchema(BaseModel):
    title: str = Field(..., min_length = 3, max_length = 150)
    description: str = Field(...)
    assignee: str = Field(..., min_length = 2)
    priority: int = Field(..., ge = 1, le = 5)

class TaskUpdateSchema(BaseModel):
    title: str = Field(..., min_length = 3, max_length = 150)
    description: str = Field(...)
    assignee: str = Field(..., min_length = 2)
    priority: int = Field(..., ge = 1, le = 5)
    status: str = Field(...)

class TaskPublicResponse(BaseModel):
    id: int
    title: str
    description: str
    assignee: str
    priority: int
    status: str
    created_at: str

@app.exception_handler(HTTPException)
def custom_http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code = exc.status_code,
        content = {
            "statusCode": exc.status_code,
            "message": getattr(exc, "custom_message", exc.detail),
            "data": None,
            "error": exc.detail,
            "timestamp": datetime.now().isoformat(timespec="seconds") + "Z",
            "path": request.url.path
        }
    )

@app.exception_handler(RequestValidationError)
def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code = status.HTTP_422_UNPROCESSABLE_ENTITY,
        content = {
            "statusCode": status.HTTP_422_UNPROCESSABLE_ENTITY,
            "message": "Lỗi: Dữ liệu đầu vào sai định dạng hoặc thiếu trường bắt buộc!",
            "data": None,
            "error": "ERR-VAL-422: Gateway validation error: Input json parameters datatype hints mismatch or core required fields missing.",
            "timestamp": datetime.now().isoformat(timespec="seconds") + "Z",
            "path": request.url.path
        }
    )

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR,
        content = {
            "statusCode": status.HTTP_500_INTERNAL_SERVER_ERROR,
            "message": "Lỗi: Đã xảy ra lỗi hệ thống. Vui lòng thử lại sau!",
            "data": None,
            "error": str(exc),
            "timestamp": datetime.now().isoformat(timespec="seconds") + "Z",
            "path": request.url.path
        }
    )

@app.get("/tasks/search", status_code=status.HTTP_200_OK)
def search_tasks(
    keyword: Optional[str] = None, 
    status: Optional[str] = None
):
    results = []
    pattern = re.compile(keyword, re.IGNORECASE) if keyword else None
    for task in tasks_db:
        match_keyword = True
        if pattern:
            match_keyword = bool(pattern.search(task["title"])) or bool(pattern.search(task["assignee"]))
        match_status = True
        if status:
            match_status = (task["status"] == status)
        if match_keyword and match_status:
            results.append(TaskPublicResponse(**task))  
    return {
        "total": len(results),
        "data": results
    }

@app.post("/tasks", status_code = status.HTTP_201_CREATED)
def create_task(task: TaskCreateSchema):
    for item in tasks_db:
        if item["title"].lower() == task.title.lower():
            raise HTTPException(
                status_code = status.HTTP_400_BAD_REQUEST,
                detail = "ERR-TASK-01: Task conflict: Title field values duplicates an existing record in the temporary database storage."
            )
    if tasks_db:
        new_id = max(item["id"] for item in tasks_db) + 1
    else:
        new_id = 1
    new_task = {
        "id": new_id,
        "title": task.title,
        "description": task.description,
        "assignee": task.assignee,
        "priority": task.priority,
        "status": "todo",
        "created_at": datetime.now().isoformat(timespec = "seconds") + "Z",
        "internal_notes": ""
    }
    tasks_db.append(new_task)
    return {
        "statusCode": 201,
        "message": "Tạo mới công việc nhóm thành công!",
        "data":  TaskPublicResponse(**new_task),
        "error": None,
        "timestamp": datetime.now().isoformat(timespec = "seconds") + "Z",
        "path": "/tasks"
    }

@app.get("/tasks/{task_id}", response_model = TaskPublicResponse, status_code = status.HTTP_200_OK)
def get_task(task_id: int):
    task = next((t for t in tasks_db if t["id"] == task_id), None)
    if task is None:
        raise HTTPException(
            status_code = status.HTTP_404_NOT_FOUND,
            detail = "ERR-TASK-04: Resource missing error: Target task entity parameter [task_id] can not be located within current active database scope."
        )
    return task

@app.put("/tasks/{task_id}", response_model = TaskPublicResponse, status_code=status.HTTP_200_OK)
def update_task(task_id: int, task_update: TaskUpdateSchema):
    for task in tasks_db:
        if task["id"] == task_id:
            if task_update.status not in ["todo", "in_progress", "done"]:
                raise HTTPException(
                    status_code = status.HTTP_400_BAD_REQUEST,
                    detail = "ERR-TASK-03: Business logic error: Invalid task status value. Allowed enumerated selection list: ['todo', 'in_progress', 'done']."
                )
            task.update(task_update.model_dump())
            return task
    raise HTTPException(
        status_code = status.HTTP_404_NOT_FOUND,
        detail = "ERR-TASK-04: Resource missing error: Target task entity parameter [task_id] can not be located within current active database scope."
    )

@app.delete("/tasks/{task_id}", status_code = status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int):
    task_index = next((index for index, t in enumerate(tasks_db) if t["id"] == task_id), None)
    if task_index is None:
        exc = HTTPException(
            status_code = status.HTTP_404_NOT_FOUND,
            detail = "ERR-TASK-04: Resource missing error: Target task entity parameter [task_id] can not be located within current active database scope."
        )
        setattr(exc, "custom_message", "Lỗi: Không tìm thấy ID công việc yêu cầu trong hệ thống!")
        raise exc
    tasks_db.pop(task_index)
    return Response(status_code=status.HTTP_204_NO_CONTENT)