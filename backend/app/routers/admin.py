from fastapi import APIRouter, Depends

from app.deps import require_admin
from app.models import User
from app.services.system import system_status

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/system")
def admin_system(_user: User = Depends(require_admin)):
    return system_status()
