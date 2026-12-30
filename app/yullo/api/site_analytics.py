"""Yullo traffic collection. Only the composition root chooses the admin dependency."""
import hashlib
import hmac
import re
from datetime import UTC, date, datetime, timedelta
from ipaddress import ip_network
from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import UUID4, BaseModel, ConfigDict, Field

from app.config import settings
from app.core.auth import optional_current_user
from app.core.database import get_db
from app.core.rate_limit import client_ip, enforce_rate_limit
from app.yullo.services.site_analytics import PostgresTraffic, TrafficStore


class View(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID4
    visitor: UUID4
    page: str = Field(max_length=200, pattern=r"^/([a-z0-9_-]+(/[a-z0-9_-]+){0,5})?$")
    source: str = Field(default="", max_length=160, pattern=r"^[a-z0-9.-]*$")
    seconds: int = Field(strict=True, ge=0, le=86400)


def store(db=Depends(get_db)):
    return PostgresTraffic(db)


def masked_network(value: str) -> str | None:
    try:
        network = ip_network(value)
    except ValueError:
        return None
    if network.prefixlen != (24 if network.version == 4 else 48):
        return None
    return str(network)


def location(headers):
    # Approximate proxy hints only. Never use for permissions or identity.
    country = headers.get("x-vercel-ip-country", "")
    if not re.fullmatch("[A-Z]{2}", country):
        return dict(country=None, region=None, city=None)
    region = headers.get("x-vercel-ip-country-region", "")
    city = unquote(headers.get("x-vercel-ip-city", "")[:240]).strip()
    return dict(
        country=country,
        region=region if re.fullmatch("[A-Z0-9-]{1,8}", region) else None,
        city=city if city.isprintable() and 0 < len(city) <= 80 else None,
    )


def device_info(agent):
    def first(pairs):
        return next((label for pattern, label in pairs if re.search(pattern, agent)), "Other")

    return dict(
        browser=first(
            [
                ("edg", "Edge"),
                ("opr/", "Opera"),
                ("firefox|fxios", "Firefox"),
                ("chrome|crios", "Chrome"),
                ("safari", "Safari"),
            ]
        ),
        platform=first(
            [
                ("android", "Android"),
                ("iphone|ipad|ipod", "iOS"),
                ("windows", "Windows"),
                ("macintosh", "macOS"),
                ("linux", "Linux"),
            ]
        ),
        device="Tablet"
        if re.search("ipad|tablet|android(?!.*mobile)", agent)
        else "Mobile"
        if re.search("mobile|iphone", agent)
        else "Desktop",
    )


def site_router(authorize, repository=store, geolocate=location, identify=optional_current_user):
    router = APIRouter(prefix="/api/v1/yullo/site-analytics", tags=["Site analytics"])

    @router.post("/views", status_code=204)
    async def collect(
        view: View, request: Request, traffic: TrafficStore = Depends(repository),
        user=Depends(identify),
    ):
        headers = request.headers
        agent = headers.get("user-agent", "").lower()[:512]
        if (
            headers.get("origin") not in {"https://yullo.co", "https://www.yullo.co"}
            or headers.get("dnt") == "1"
            or headers.get("sec-gpc") == "1"
            or not agent
            or re.search("bot|crawler|spider|headless|lighthouse|preview|curl/|python-", agent)
            or view.page.split("/")[1] in {"app", "admin", "management", "support247", "api"}
        ):
            return
        bucket = hmac.new(
            settings.SECRET_KEY.encode(), client_ip(request).encode(), hashlib.sha256
        ).hexdigest()
        await enforce_rate_limit("yullo_traffic", bucket, 240, 60)
        data = view.model_dump()
        data["network"] = masked_network(headers.get("x-yullo-network", ""))
        # Older trackers omit credentials. Preserve unknown identity for those visits.
        data["signed_in"] = user is not None if headers.get("x-yullo-analytics") == "2" else None
        data["account_id"] = user.id if user and data["signed_in"] else None
        data["page"] = re.sub(
            r"^/yullo/spaces/(?!new(?:/|$))[^/]+", "/yullo/spaces/:space", view.page
        )
        # Only report domain names, never literal IPs or referrer URLs.
        data["source"] = (
            view.source if re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,63}", view.source) else "Direct"
        )
        await traffic.record({**data, **geolocate(headers), **device_info(agent)})

    @router.get("/access", dependencies=[Depends(authorize)])
    async def access(response: Response):
        response.headers["Cache-Control"] = "private, no-store"
        return {"enabled": True}

    @router.get("/report", dependencies=[Depends(authorize)])
    async def report(
        start: date, end: date, response: Response, traffic: TrafficStore = Depends(repository),
        session_page: int = Query(1, ge=1, le=1000000),
    ):
        today = datetime.now(UTC).date()
        if not today - timedelta(days=89) <= start <= end <= today:
            raise HTTPException(422, "Choose dates within the last 90 days.")
        response.headers["Cache-Control"] = "private, no-store"
        return await traffic.report(start, end, session_page)

    return router
