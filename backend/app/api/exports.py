from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.dependencies import DB, CurrentUser
from app.services.audit import audit
from app.services.export import workbook

router = APIRouter(prefix="/exports", tags=["exports"])


@router.get("/workbook")
def export_workbook(db: DB, user: CurrentUser):
    result = workbook(db)
    audit(db, user.id, "export.workbook", "export", "buyer-intelligence")
    db.commit()
    return StreamingResponse(result,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="granite-intelligence.xlsx"'})