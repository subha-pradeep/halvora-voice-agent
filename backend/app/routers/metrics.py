"""Latency measurements for the dashboard."""

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import metrics
from app.config import settings
from app.llm import LLM, get_llms
from app.security import RateLimiter

router = APIRouter(prefix="/api/metrics", tags=["metrics"])

save_limit = RateLimiter(max_requests=30, seconds=60)
read_limit = RateLimiter(max_requests=60, seconds=60)
clear_limit = RateLimiter(max_requests=5, seconds=60)


@router.post("", status_code=204, dependencies=[Depends(save_limit)])
def save_metric(
    new: metrics.NewMetric, llms: Annotated[dict[str, LLM], Depends(get_llms)]
) -> None:
    # These names are shown on a public page, so nobody may choose their own
    llm = llms.get(new.llm_provider)
    if llm is None or llm.model != new.llm_model:
        raise HTTPException(422, "Unknown provider or model")
    metrics.save(new)


@router.get("", dependencies=[Depends(read_limit)])
def get_metrics(answers: metrics.Answers = "all") -> metrics.Summary:
    return metrics.summarise(answers)


def require_admin(
    given: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
) -> None:
    token = settings.admin_token.get_secret_value()
    if not token:
        raise HTTPException(403, "Clearing is turned off, because ADMIN_TOKEN is not set")
    # compare_digest takes equally long for every wrong token, so its speed
    # doesn't give away how much of a guess was right
    if given is None or not secrets.compare_digest(given.credentials.encode(), token.encode()):
        raise HTTPException(401, "Wrong token", headers={"WWW-Authenticate": "Bearer"})


@router.delete("", status_code=204, dependencies=[Depends(clear_limit), Depends(require_admin)])
def clear_metrics() -> None:
    metrics.clear()
