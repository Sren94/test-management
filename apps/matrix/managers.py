from django.db import models, transaction


class MatrixQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def archived(self):
        return self.filter(is_active=False)

    def of_project(self, project):
        return self.filter(project=project)

    def visible_to(self, user):
        """Matrices of the projects the user can see."""
        from apps.projects.models import Project

        return self.filter(project__in=Project.objects.visible_to(user).values("pk"))

    def manageable_by(self, user):
        """Matrices of the projects the user can manage (leaders and assigned testers)."""
        from apps.projects.models import Project

        return self.filter(project__in=Project.objects.manageable_by(user).values("pk"))


class MatrixManager(models.Manager.from_queryset(MatrixQuerySet)):
    def name_taken(self, project, name, exclude=None) -> bool:
        """True when the project already has a matrix with this name (case-insensitive)."""
        matrices = self.filter(project=project, name__iexact=name.strip())
        if exclude is not None and exclude.pk:
            matrices = matrices.exclude(pk=exclude.pk)
        return matrices.exists()

    def create_for(self, project, name):
        return self.create(project=project, name=name.strip())

    def rename(self, matrix, name):
        matrix.name = name.strip()
        matrix.save(update_fields=["name", "updated_at"])
        return matrix

    def archive(self, matrix):
        if matrix.is_active:
            matrix.is_active = False
            matrix.save(update_fields=["is_active", "updated_at"])
        return matrix

    def reactivate(self, matrix):
        if not matrix.is_active:
            matrix.is_active = True
            matrix.save(update_fields=["is_active", "updated_at"])
        return matrix


# --- cases and steps ----------------------------------------------------------
# Keys of the matrix block of the import JSON that are named differently in the model.
CASE_KEYS = {"id": "number", "case_name": "name"}


def block_values(block) -> dict:
    """{"row": 4, "fields": [{"key", "label", "value"}, ...]} -> {key: value}."""
    return {item["key"]: item["value"] for item in block["fields"]} if block else {}


class MatrixCaseQuerySet(models.QuerySet):
    def of_matrix(self, matrix):
        return self.filter(matrix=matrix)

    def with_steps(self):
        return self.prefetch_related("steps")


class MatrixCaseManager(models.Manager.from_queryset(MatrixCaseQuerySet)):
    @transaction.atomic
    def replace_for(self, matrix, data) -> tuple:
        """Saves an import (the JSON of ImportResult.to_dict()) as the content of the matrix.

        Everything the matrix had is deleted first (cases and their steps), so importing
        again replaces it. All or nothing. Returns (cases created, steps created).
        """
        from .models import MatrixStep

        self.filter(matrix=matrix).delete()

        items = data["cases"]
        cases = []
        for position, item in enumerate(items, start=1):
            if item["matrix"]:
                values = {
                    CASE_KEYS.get(key, key): value
                    for key, value in block_values(item["matrix"]).items()
                }
            else:  # the case only exists in the steps sheet
                values = {"number": item["id"], "name": item["name"]}
            cases.append(
                self.model(
                    matrix=matrix,
                    position=position,
                    status=self.model.Status.NOT_EXECUTED,  # an import always starts here
                    **values,
                )
            )
        created = self.bulk_create(cases, batch_size=500)

        step_fields = {field.name for field in MatrixStep._meta.concrete_fields}
        steps = []
        for case, item in zip(created, items):
            block = item["steps"]
            if not block:
                continue
            detail = block_values(block)
            case_number = detail.pop("id", "")
            detail = {key: value for key, value in detail.items() if key in step_fields}
            for position, step in enumerate(block["steps"], start=1):
                steps.append(
                    MatrixStep(
                        case=case,
                        position=position,
                        case_number=case_number,
                        step_id=step["step_id"],
                        action=step["action"],
                        expected_result=step["expected_result"],
                        comments=step["comments"],
                        **detail,
                    )
                )
        MatrixStep.objects.bulk_create(steps, batch_size=500)
        return len(created), len(steps)
    
    def viewer_data(self, matrix) -> list:
        """The matrix as plain data for the viewer (static/js/matrix_viewer.js): only the
        fields that are shown. The steps-sheet fields come from the first step of the case."""
        sheet_keys = ("name", "summary", "preconditions", "input_data", "sisap_folio", "phase")
        data = []
        for case in self.of_matrix(matrix).with_steps():
            steps = list(case.steps.all())
            first = steps[0] if steps else None
            data.append(
                {
                    "id": case.pk,
                    "number": case.number,
                    "block": case.block,
                    "scenario": case.scenario,
                    "complexity": case.complexity,
                    "name": case.name,
                    "case_type": case.case_type,
                    "expected_result": case.expected_result,
                    "preconditions": case.preconditions,
                    "region": case.region,
                    "channel_region": case.channel_region,
                    "jira_id": case.jira_id,
                    "status": case.status,
                    "execution_date": case.execution_date.isoformat() if case.execution_date else "",
                    "comment": case.comment,
                    "sheet": {key: getattr(first, key) if first else "" for key in sheet_keys},
                    "steps": [
                        {
                            "step_id": step.step_id,
                            "action": step.action,
                            "expected_result": step.expected_result,
                            "comments": step.comments,
                        }
                        for step in steps
                    ],
                }
            )
        return data
    def update_fields(self, case, **values):
        """Saves only the given fields of a case (the hand-edited ones)."""
        for name, value in values.items():
            setattr(case, name, value)
        case.save(update_fields=list(values))
        return case
    def tracking_state(self, matrix) -> dict:
        """Current values of the hand-edited fields of every case: {case id: {field: value}}."""
        fields = ("channel_region", "jira_id", "status", "execution_date", "comment")
        state = {}
        for row in self.of_matrix(matrix).values("pk", *fields):
            row["execution_date"] = row["execution_date"].isoformat() if row["execution_date"] else ""
            state[str(row.pop("pk"))] = row
        return state


class MatrixStepQuerySet(models.QuerySet):
    def of_matrix(self, matrix):
        return self.filter(case__matrix=matrix)


class MatrixStepManager(models.Manager.from_queryset(MatrixStepQuerySet)):
    pass