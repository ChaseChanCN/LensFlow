"""Todo API routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from app.core.database import get_db
from app.core.exceptions import NotFoundException
from app.deps import get_current_user
from app.models.todo import TodoItem
from app.models.user import User
from app.models.order import Order
from app.services.customer_workflow import order_access
from app.services.tenancy import business_scope
from app.schemas.todo import TodoResponse, TodoUpdateRequest

router = APIRouter(prefix="/todos", tags=["todos"])


@router.get("", response_model=list[TodoResponse])
def list_todos(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(TodoItem)
        .outerjoin(Order, Order.id == TodoItem.order_id)
        .filter(TodoItem.assignee_id == current_user.id,
                or_(TodoItem.order_id.is_(None), and_(Order.id.is_not(None), business_scope(db, Order, current_user))))
        .order_by(TodoItem.created_at.desc())
        .all()
    )


@router.patch("/{todo_id}", response_model=TodoResponse)
def update_todo(
    todo_id: int,
    req: TodoUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    todo = db.query(TodoItem).filter(TodoItem.id == todo_id, TodoItem.assignee_id == current_user.id).first()
    if not todo:
        raise NotFoundException("TodoItem")
    if todo.order_id is not None:
        order_access(db, todo.order_id, current_user, lock=True)
    todo.done = req.done
    db.commit()
    db.refresh(todo)
    return todo
