from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from mailroom.auth_deps import active_user
from mailroom.config import Settings, get_settings

router = APIRouter(prefix="/meta", tags=["meta"], dependencies=[Depends(active_user)])


class Meta(BaseModel):
    max_pages: int
    max_upload_bytes: int
    provider_allows_real_letters: bool    # False: only letters uploaded as test data can be processed (decision 010)


@router.get("", response_model=Meta)
def get_meta(settings: Annotated[Settings, Depends(get_settings)]) -> Meta:
    """What the upload screen needs to know up front, so it can warn before someone photographs a letter that the
    server would refuse, instead of after."""
    return Meta(max_pages=settings.max_pages, max_upload_bytes=settings.max_upload_bytes,
                provider_allows_real_letters=settings.provider_allows_real_letters)
