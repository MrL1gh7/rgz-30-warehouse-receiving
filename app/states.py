from fastapi import HTTPException

from .models import Status


class State:
    actions = {}

    def apply(self, supply, action, changes, target):
        if changes:
            raise HTTPException(422, "Для этого действия изменяемые поля не предусмотрены")
        return target


class Draft(State):
    actions = {"submit": ("supplier", Status.REVIEW)}

    def apply(self, supply, action, changes, target):
        if "actual_quantity" in changes or "result" in changes:
            raise HTTPException(422, "Поставщик может уточнять только данные накладной и поставки")
        for field, value in changes.items():
            setattr(supply, field, value)
        return target


class Review(State):
    actions = {
        "reject": ("storekeeper", Status.REJECTED),
        "return_for_revision": ("storekeeper", Status.DRAFT),
        "start_checks": ("storekeeper", Status.CHECKS),
    }

    def apply(self, supply, action, changes, target):
        if changes.keys() != {"actual_quantity"}:
            raise HTTPException(422, "Укажите только фактическое количество")
        quantity = changes["actual_quantity"]
        if quantity == 0:
            expected = "reject"
        elif quantity != supply.expected_quantity or not supply.documents_complete:
            expected = "return_for_revision"
        else:
            expected = "start_checks"
        if action != expected:
            raise HTTPException(422, "Действие не соответствует количеству и комплекту документов")
        supply.actual_quantity = quantity
        return target


class Checks(State):
    actions = {
        "record_quality": ("quality_control", Status.CHECKS),
        "record_accounting": ("accounting", Status.CHECKS),
    }

    def apply(self, supply, action, changes, target):
        if changes.keys() != {"result"}:
            raise HTTPException(422, "Укажите только результат проверки")
        field = "quality_result" if action == "record_quality" else "accounting_result"
        if getattr(supply, field) is not None:
            raise HTTPException(422, "Результат этой проверки уже записан")
        setattr(supply, field, changes["result"])
        if supply.quality_result is not None and supply.accounting_result is not None:
            return Status.DECISION
        return target


class Decision(State):
    actions = {
        "approve": ("storekeeper", Status.APPROVED),
        "reject": ("storekeeper", Status.REJECTED),
    }

    def apply(self, supply, action, changes, target):
        super().apply(supply, action, changes, target)
        both_passed = supply.quality_result is True and supply.accounting_result is True
        if (action == "approve") != both_passed:
            raise HTTPException(422, "Действие не соответствует результатам двух проверок")
        return target


class Approved(State):
    actions = {"receive": ("storekeeper", Status.RECEIVED), "expire": ("system", Status.EXPIRED)}


class Received(State):
    pass


class Rejected(State):
    pass


class Expired(State):
    pass


states = {
    Status.DRAFT: Draft,
    Status.REVIEW: Review,
    Status.CHECKS: Checks,
    Status.DECISION: Decision,
    Status.APPROVED: Approved,
    Status.RECEIVED: Received,
    Status.REJECTED: Rejected,
    Status.EXPIRED: Expired,
}
