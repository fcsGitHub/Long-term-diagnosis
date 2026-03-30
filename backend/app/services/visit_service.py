from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.examination_result import ExaminationResult
from app.models.visit import Visit
from app.repositories.patient_repository import PatientRepository
from app.repositories.visit_repository import VisitRepository
from app.schemas.examination import ExaminationResultCreate, ExaminationResultResponse
from app.schemas.visit import (
    FieldChange,
    PatientTimeline,
    TimelineEntry,
    VisitCreate,
    VisitDiff,
    VisitList,
    VisitResponse,
)

DIFF_FIELDS = [
    "chief_complaint",
    "present_illness",
    "family_history",
    "neurological_exam",
    "raw_notes",
]


class VisitService:
    def __init__(
        self,
        visit_repo: VisitRepository,
        patient_repo: PatientRepository,
        session: AsyncSession,
    ):
        self._visit_repo = visit_repo
        self._patient_repo = patient_repo
        self._session = session

    async def _ensure_patient(self, patient_id: UUID):
        patient = await self._patient_repo.get(patient_id)
        if patient is None:
            raise HTTPException(status_code=404, detail="Patient not found")
        return patient

    async def create_visit(self, patient_id: UUID, data: VisitCreate) -> VisitResponse:
        await self._ensure_patient(patient_id)
        visit = Visit(
            patient_id=patient_id,
            visit_date=data.visit_date,
            chief_complaint=data.chief_complaint,
            present_illness=data.present_illness,
            family_history=data.family_history,
            neurological_exam=data.neurological_exam,
            scales=data.scales,
            raw_notes=data.raw_notes,
        )
        created = await self._visit_repo.create(visit)
        await self._session.commit()
        return VisitResponse.model_validate(created)

    async def get_visit(self, patient_id: UUID, visit_id: UUID) -> VisitResponse:
        await self._ensure_patient(patient_id)
        visit = await self._visit_repo.get(visit_id)
        if visit is None or visit.patient_id != patient_id:
            raise HTTPException(status_code=404, detail="Visit not found")
        return VisitResponse.model_validate(visit)

    async def list_visits(self, patient_id: UUID) -> VisitList:
        await self._ensure_patient(patient_id)
        result = await self._session.execute(
            select(Visit)
            .where(Visit.patient_id == patient_id)
            .order_by(Visit.visit_date.asc())
        )
        visits = list(result.scalars().all())
        return VisitList(
            visits=[VisitResponse.model_validate(v) for v in visits],
            total=len(visits),
        )

    async def get_timeline(self, patient_id: UUID) -> PatientTimeline:
        patient = await self._ensure_patient(patient_id)
        result = await self._session.execute(
            select(Visit)
            .where(Visit.patient_id == patient_id)
            .order_by(Visit.visit_date.asc())
        )
        visits = list(result.scalars().all())

        entries = []
        for visit in visits:
            exam_count_result = await self._session.execute(
                select(func.count())
                .select_from(ExaminationResult)
                .where(ExaminationResult.visit_id == visit.id)
            )
            exam_count = exam_count_result.scalar() or 0

            summary = visit.chief_complaint[:50]
            entries.append(
                TimelineEntry(
                    visit_id=visit.id,
                    visit_date=visit.visit_date,
                    chief_complaint=visit.chief_complaint,
                    summary=summary,
                    examination_count=exam_count,
                )
            )

        return PatientTimeline(
            patient_id=patient.id,
            patient_name=patient.name,
            visits=entries,
            total_visits=len(entries),
        )

    async def get_visit_diff(self, patient_id: UUID, visit_id: UUID) -> VisitDiff:
        await self._ensure_patient(patient_id)

        current = await self._visit_repo.get(visit_id)
        if current is None or current.patient_id != patient_id:
            raise HTTPException(status_code=404, detail="Visit not found")

        result = await self._session.execute(
            select(Visit)
            .where(Visit.patient_id == patient_id)
            .where(Visit.visit_date < current.visit_date)
            .order_by(Visit.visit_date.desc())
            .limit(1)
        )
        previous = result.scalar_one_or_none()

        if previous is None:
            return VisitDiff(
                visit_id=current.id,
                previous_visit_id=None,
                changed_fields=[],
                new_fields=[],
            )

        changed_fields = []
        new_fields = []

        for field in DIFF_FIELDS:
            cur_val = getattr(current, field)
            prev_val = getattr(previous, field)

            if prev_val is None and cur_val is not None:
                new_fields.append(field)
            elif cur_val != prev_val:
                changed_fields.append(
                    FieldChange(
                        field_name=field,
                        previous_value=str(prev_val) if prev_val is not None else None,
                        current_value=str(cur_val) if cur_val is not None else None,
                    )
                )

        return VisitDiff(
            visit_id=current.id,
            previous_visit_id=previous.id,
            changed_fields=changed_fields,
            new_fields=new_fields,
        )

    async def add_examination(
        self, visit_id: UUID, data: ExaminationResultCreate
    ) -> ExaminationResultResponse:
        visit = await self._visit_repo.get(visit_id)
        if visit is None:
            raise HTTPException(status_code=404, detail="Visit not found")

        exam = ExaminationResult(
            visit_id=visit_id,
            exam_type=data.exam_type,
            result_text=data.result_text,
            result_date=data.result_date,
        )
        self._session.add(exam)
        await self._session.flush()
        await self._session.refresh(exam)
        await self._session.commit()
        return ExaminationResultResponse.model_validate(exam)
