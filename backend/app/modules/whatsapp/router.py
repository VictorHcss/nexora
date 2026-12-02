from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.orm import Session

from app.core.context import TenantContext, require
from app.core.session import get_db
from app.modules.auth.permissions import Permission
from app.modules.whatsapp import service, webhook
from app.modules.whatsapp.schemas import IntegrationOut, IntegrationUpsert

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])
webhook_router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.get("/integration", response_model=IntegrationOut)
def get_integration(ctx: TenantContext = Depends(require(Permission.CHANNELS_MANAGE))):
    return service.to_out(service.get_integration(ctx))


@router.put("/integration", response_model=IntegrationOut)
def upsert_integration(
    body: IntegrationUpsert, ctx: TenantContext = Depends(require(Permission.CHANNELS_MANAGE))
):
    return service.to_out(service.upsert_integration(ctx, body))


@router.delete("/integration", status_code=status.HTTP_204_NO_CONTENT)
def delete_integration(ctx: TenantContext = Depends(require(Permission.CHANNELS_MANAGE))):
    service.delete_integration(ctx)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@webhook_router.post("/datafy", include_in_schema=True)
async def datafy_webhook(
    request: Request, background: BackgroundTasks, db: Session = Depends(get_db)
) -> JSONResponse:
    """Public endpoint called by Datafy. Authenticated by HMAC signature, not by user token."""
    raw_body = await request.body()  # the signature covers the exact bytes received
    try:
        new_ids = webhook.receive_datafy(
            db,
            raw_body=raw_body,
            signature=request.headers.get("x-datafy-signature-256"),
            timestamp=request.headers.get("x-datafy-timestamp"),
        )
    except webhook.WebhookRejected as exc:
        return JSONResponse(
            {"error": {"code": "webhook_rejected", "message": exc.reason}},
            status_code=exc.status_code,
        )
    if new_ids:
        background.add_task(webhook.process_events, new_ids)
    return JSONResponse({"status": "ok", "new_events": len(new_ids)})


@webhook_router.get("/meta/{webhook_key}", include_in_schema=True)
def meta_webhook_verify(webhook_key: str, request: Request, db: Session = Depends(get_db)):
    """Handshake Meta performs when the callback URL is saved (`hub.challenge` echo)."""
    q = request.query_params
    try:
        challenge = webhook.verify_meta_subscription(
            db,
            webhook_key=webhook_key,
            mode=q.get("hub.mode"),
            token=q.get("hub.verify_token"),
            challenge=q.get("hub.challenge"),
        )
    except webhook.WebhookRejected as exc:
        return PlainTextResponse(exc.reason, status_code=exc.status_code)
    return PlainTextResponse(challenge)


@webhook_router.post("/meta/{webhook_key}", include_in_schema=True)
async def meta_webhook(
    webhook_key: str,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Public endpoint called by Meta. Authenticated by `X-Hub-Signature-256` (app secret)."""
    raw_body = await request.body()
    try:
        new_ids = webhook.receive_meta(
            db,
            webhook_key=webhook_key,
            raw_body=raw_body,
            signature=request.headers.get("x-hub-signature-256"),
        )
    except webhook.WebhookRejected as exc:
        return JSONResponse(
            {"error": {"code": "webhook_rejected", "message": exc.reason}},
            status_code=exc.status_code,
        )
    if new_ids:
        background.add_task(webhook.process_events, new_ids)
    return JSONResponse({"status": "ok", "new_events": len(new_ids)})
