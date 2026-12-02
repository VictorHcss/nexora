import uuid

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.context import TenantContext, require
from app.core.session import get_db
from app.modules.auth.permissions import Permission
from app.modules.webchat import service
from app.modules.webchat.schemas import (
    PublicWidgetConfig,
    SessionCreate,
    SessionOut,
    VisitorMessageIn,
    VisitorMessageOut,
    WidgetCreate,
    WidgetOut,
    WidgetUpdate,
)
from app.modules.webchat.service import VisitorContext, get_visitor

router = APIRouter(prefix="/webchat", tags=["webchat"])

# --- Admin (staff) -----------------------------------------------------------------------


@router.get("/widgets", response_model=list[WidgetOut])
def list_widgets(ctx: TenantContext = Depends(require(Permission.CHANNELS_MANAGE))):
    return service.list_widgets(ctx)


@router.post("/widgets", response_model=WidgetOut, status_code=status.HTTP_201_CREATED)
def create_widget(
    body: WidgetCreate, ctx: TenantContext = Depends(require(Permission.CHANNELS_MANAGE))
):
    return service.create_widget(ctx, body)


@router.put("/widgets/{widget_id}", response_model=WidgetOut)
def update_widget(
    widget_id: uuid.UUID,
    body: WidgetUpdate,
    ctx: TenantContext = Depends(require(Permission.CHANNELS_MANAGE)),
):
    return service.update_widget(ctx, widget_id, body)


@router.delete("/widgets/{widget_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_widget(
    widget_id: uuid.UUID, ctx: TenantContext = Depends(require(Permission.CHANNELS_MANAGE))
):
    service.delete_widget(ctx, widget_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Public (embedded widget) -------------------------------------------------------------


@router.get("/public/{public_key}/config", response_model=PublicWidgetConfig)
def widget_config(public_key: str, db: Session = Depends(get_db)):
    return service.public_widget(db, public_key)


@router.post(
    "/public/{public_key}/sessions",
    response_model=SessionOut,
    status_code=status.HTTP_201_CREATED,
)
def start_session(
    public_key: str, body: SessionCreate, request: Request, db: Session = Depends(get_db)
):
    return service.start_session(db, public_key, body, service.client_ip(request))


@router.get("/visitor/messages", response_model=list[VisitorMessageOut])
def visitor_messages(v: VisitorContext = Depends(get_visitor)):
    return service.visitor_messages(v)


@router.post(
    "/visitor/messages", response_model=VisitorMessageOut, status_code=status.HTTP_201_CREATED
)
def visitor_send(body: VisitorMessageIn, v: VisitorContext = Depends(get_visitor)):
    return service.visitor_send(v, body.body)
