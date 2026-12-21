from fastapi import APIRouter, Depends, HTTPException, status

from backend.dependencies import require_admin
from backend.models.problem import (
    ProblemCreate,
    ProblemRecord,
    ProblemUpdate,
    TestCaseCreate,
    TestCaseRecord,
    TestCaseUpdate,
)
from backend.models.user import UserRecord
from backend.storage.repositories import (
    exams_repo,
    find_problem_by_slug,
    list_test_cases_for_problem,
    new_id,
    problems_repo,
    test_cases_repo,
    utc_now_iso,
)

router = APIRouter(prefix="/api/admin/problems", tags=["admin-problems"])


@router.get("")
def list_problems(_: UserRecord = Depends(require_admin)):
    problems = problems_repo.list_all()
    all_cases = test_cases_repo.list_all()

    counts = {}
    for tc in all_cases:
        bucket = counts.setdefault(tc.problem_id, {"sample": 0, "hidden": 0})
        if tc.is_sample:
            bucket["sample"] += 1
        else:
            bucket["hidden"] += 1

    problems.sort(key=lambda p: p.updated_at, reverse=True)
    result = []
    for p in problems:
        bucket = counts.get(p.id, {"sample": 0, "hidden": 0})
        result.append(
            {
                "id": p.id,
                "slug": p.slug,
                "title": p.title,
                "difficulty": p.difficulty,
                "sample_count": bucket["sample"],
                "hidden_count": bucket["hidden"],
                "time_limit_ms": p.time_limit_ms,
                "memory_limit_mb": p.memory_limit_mb,
                "allowed_languages": p.allowed_languages,
                "updated_at": p.updated_at,
            }
        )
    return {"problems": result}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_problem(payload: ProblemCreate, admin: UserRecord = Depends(require_admin)):
    if find_problem_by_slug(payload.slug) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A problem with this slug already exists.")

    now_iso = utc_now_iso()
    record = ProblemRecord(
        id=new_id("prob"),
        slug=payload.slug,
        title=payload.title.strip(),
        difficulty=payload.difficulty,
        description_md=payload.description_md,
        input_format=payload.input_format,
        output_format=payload.output_format,
        constraints_text=payload.constraints_text,
        time_limit_ms=payload.time_limit_ms,
        memory_limit_mb=payload.memory_limit_mb,
        allowed_languages=payload.allowed_languages,
        starter_code=payload.starter_code,
        created_by=admin.id,
        created_at=now_iso,
        updated_at=now_iso,
    )
    problems_repo.save(record)
    return record.model_dump()


@router.get("/{problem_id}")
def get_problem(problem_id: str, _: UserRecord = Depends(require_admin)):
    problem = problems_repo.get(problem_id)
    if problem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Problem not found.")
    cases = list_test_cases_for_problem(problem_id, sample_only=False)
    return {
        "problem": problem.model_dump(),
        "test_cases": [tc.model_dump() for tc in cases],
    }


@router.put("/{problem_id}")
def update_problem(problem_id: str, payload: ProblemUpdate, _: UserRecord = Depends(require_admin)):
    existing = problems_repo.get(problem_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Problem not found.")

    slug_owner = find_problem_by_slug(payload.slug)
    if slug_owner is not None and slug_owner.id != problem_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Another problem already uses this slug.")

    updated = ProblemRecord(
        id=existing.id,
        slug=payload.slug,
        title=payload.title.strip(),
        difficulty=payload.difficulty,
        description_md=payload.description_md,
        input_format=payload.input_format,
        output_format=payload.output_format,
        constraints_text=payload.constraints_text,
        time_limit_ms=payload.time_limit_ms,
        memory_limit_mb=payload.memory_limit_mb,
        allowed_languages=payload.allowed_languages,
        starter_code=payload.starter_code,
        created_by=existing.created_by,
        created_at=existing.created_at,
        updated_at=utc_now_iso(),
    )
    problems_repo.save(updated)
    return updated.model_dump()


@router.delete("/{problem_id}")
def delete_problem(problem_id: str, _: UserRecord = Depends(require_admin)):
    existing = problems_repo.get(problem_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Problem not found.")

    blocking_exams = [
        exam.id
        for exam in exams_repo.list_all()
        if any(ref.problem_id == problem_id for ref in exam.problems)
    ]
    if blocking_exams:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "PROBLEM_REFERENCED",
                "detail": "Cannot delete problem because it is referenced by existing exams.",
                "exam_ids": blocking_exams,
            },
        )

    problems_repo.delete(problem_id)

    def _cascade_delete(items: dict) -> None:
        to_remove = [tc_id for tc_id, tc in items.items() if tc.get("problem_id") == problem_id]
        for tc_id in to_remove:
            del items[tc_id]

    test_cases_repo.transaction(_cascade_delete)
    return {"deleted": True, "problem_id": problem_id}


@router.post("/{problem_id}/test-cases", status_code=status.HTTP_201_CREATED)
def create_test_case(problem_id: str, payload: TestCaseCreate, _: UserRecord = Depends(require_admin)):
    if problems_repo.get(problem_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Problem not found.")

    tc = TestCaseRecord(
        id=new_id("tc"),
        problem_id=problem_id,
        input_data=payload.input_data,
        expected_output=payload.expected_output,
        is_sample=payload.is_sample,
        weight=payload.weight,
        order_index=payload.order_index,
        created_at=utc_now_iso(),
    )
    test_cases_repo.save(tc)
    return tc.model_dump()


@router.put("/{problem_id}/test-cases/{test_case_id}")
def update_test_case(
    problem_id: str,
    test_case_id: str,
    payload: TestCaseUpdate,
    _: UserRecord = Depends(require_admin),
):
    existing = test_cases_repo.get(test_case_id)
    if existing is None or existing.problem_id != problem_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test case not found.")

    updated = TestCaseRecord(
        id=existing.id,
        problem_id=problem_id,
        input_data=payload.input_data,
        expected_output=payload.expected_output,
        is_sample=payload.is_sample,
        weight=payload.weight,
        order_index=payload.order_index,
        created_at=existing.created_at,
    )
    test_cases_repo.save(updated)
    return updated.model_dump()


@router.delete("/{problem_id}/test-cases/{test_case_id}")
def delete_test_case(problem_id: str, test_case_id: str, _: UserRecord = Depends(require_admin)):
    existing = test_cases_repo.get(test_case_id)
    if existing is None or existing.problem_id != problem_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test case not found.")

    test_cases_repo.delete(test_case_id)
    return {"deleted": True, "test_case_id": test_case_id}
