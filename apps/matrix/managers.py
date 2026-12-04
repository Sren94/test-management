import re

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


def clean_text(value):
    """Excel writes a carriage return as the text "_x000D_". Turn it into a real line break
    and keep "\\n" as the only line separator. Non-text values are returned as they are."""
    if not isinstance(value, str) or not value:
        return value
    value = re.sub(r"_x000[dD]_", "\r", value)
    return value.replace("\r\n", "\n").replace("\r", "\n")


def block_values(block) -> dict:
    """{"row": 4, "fields": [{"key", "label", "value"}, ...]} -> {key: value} (clean text)."""
    if not block:
        return {}
    return {item["key"]: clean_text(item["value"]) for item in block["fields"]}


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
                values = {"number": clean_text(item["id"]), "name": clean_text(item["name"])}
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
                        step_id=clean_text(step["step_id"]),
                        action=clean_text(step["action"]),
                        expected_result=clean_text(step["expected_result"]),
                        comments=clean_text(step["comments"]),
                        **detail,
                    )
                )
        MatrixStep.objects.bulk_create(steps, batch_size=500)
        return len(created), len(steps)

    def viewer_data(self, matrix) -> list:
        """The matrix as plain data for the viewer (static/js/matrix_viewer.js): only the
        fields that are shown. The steps-sheet fields come from the first step of the case.
        Text is cleaned here too, so matrices imported before the fix also display well."""
        sheet_keys = ("name", "summary", "preconditions", "input_data", "sisap_folio", "phase")
        data = []
        for case in self.of_matrix(matrix).with_steps().prefetch_related("supply_items"):
            steps = list(case.steps.all())
            first = steps[0] if steps else None
            data.append(
                {
                    "id": case.pk,
                    "number": clean_text(case.number),
                    "block": clean_text(case.block),
                    "scenario": clean_text(case.scenario),
                    "complexity": clean_text(case.complexity),
                    "name": clean_text(case.name),
                    "case_type": clean_text(case.case_type),
                    "expected_result": clean_text(case.expected_result),
                    "preconditions": clean_text(case.preconditions),
                    "region": clean_text(case.region),
                    "channel_region": case.channel_region,
                    "jira_id": case.jira_id,
                    "status": case.status,
                    "execution_date": case.execution_date.isoformat() if case.execution_date else "",
                    "comment": clean_text(case.comment),
                    "sheet": {
                        key: clean_text(getattr(first, key)) if first else "" for key in sheet_keys
                    },
                    "steps": [
                        {
                            "step_id": clean_text(step.step_id),
                            "action": clean_text(step.action),
                            "expected_result": clean_text(step.expected_result),
                            "comments": clean_text(step.comments),
                        }
                        for step in steps
                    ],
                    "supplies": [
                        {
                            "id": supply.pk,
                            "curp": supply.curp,
                            "dn": supply.dn,
                            "iccid": supply.iccid,
                            "imei": supply.imei,
                            "sku": supply.sku,
                            "rfc": supply.rfc,
                        }
                        for supply in case.supply_items.all()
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


class MatrixStepQuerySet(models.QuerySet):
    def of_matrix(self, matrix):
        return self.filter(case__matrix=matrix)


class MatrixStepManager(models.Manager.from_queryset(MatrixStepQuerySet)):
    pass


# --- supplies -----------------------------------------------------------------
class MatrixSupplyQuerySet(models.QuerySet):
    def of_case(self, case):
        return self.filter(case=case)

    def of_matrix(self, matrix):
        return self.filter(case__matrix=matrix)


class MatrixSupplyManager(models.Manager.from_queryset(MatrixSupplyQuerySet)):
    FIELDS = ("curp", "dn", "iccid", "imei", "sku", "rfc")

    def row_data(self, supply) -> dict:
        """A supply as plain data (one row = one supply linked to one case)."""
        case = supply.case
        return {
            "id": supply.pk,
            "case_id": case.pk,
            "number": case.number,
            "name": clean_text(case.name),
            **{name: getattr(supply, name) for name in self.FIELDS},
        }

    def table_data(self, matrix) -> list:
        supplies = self.of_matrix(matrix).select_related("case").order_by("case__position", "pk")
        return [self.row_data(supply) for supply in supplies]

    def grouped(self, matrix) -> list:
        """One record per supply: the rows with the same values are the same supply linked
        to several cases. Returns [{"ids": [...], "case_ids": [...], "curp": ..., ...}]."""
        groups = {}
        supplies = self.of_matrix(matrix).select_related("case").order_by("case__position", "pk")
        for supply in supplies:
            values = tuple(getattr(supply, name) for name in self.FIELDS)
            key = values if any(values) else ("#", supply.pk)  # empty ones are never merged
            group = groups.setdefault(
                key, {"ids": [], "case_ids": [], **dict(zip(self.FIELDS, values))}
            )
            group["ids"].append(supply.pk)
            group["case_ids"].append(supply.case_id)
        return list(groups.values())

    def update_group(self, matrix, ids, field, value) -> int:
        """Saves one field in every row of the supply (all its cases at once)."""
        return self.of_matrix(matrix).filter(pk__in=ids).update(**{field: value})

    def add_case(self, matrix, ids, case):
        """Links the supply (ids) to another case, copying its values. Without ids it creates
        an empty supply. Returns None when the supply was already linked to that case."""
        base = self.of_matrix(matrix).filter(pk__in=ids).first() if ids else None
        if base and self.of_matrix(matrix).filter(pk__in=ids, case=case).exists():
            return None
        values = {name: getattr(base, name) for name in self.FIELDS} if base else {}
        return self.create(case=case, **values)

    def remove_case(self, matrix, ids, case_id) -> int:
        """Unlinks the supply from one case."""
        deleted, _ = self.of_matrix(matrix).filter(pk__in=ids, case_id=case_id).delete()
        return deleted

    def create_for(self, case):
        """An empty supply for the case, to be filled in by hand."""
        return self.create(case=case)

    def update_fields(self, supply, **values):
        """Saves only the given fields of a supply (the hand-edited ones)."""
        for name, value in values.items():
            setattr(supply, name, value)
        supply.save(update_fields=list(values))
        return supply

    def remove(self, supply):
        supply.delete()

    def link(self, matrix, data) -> dict:
        """Matches the rows of the supplies import (apps.imports.supplies, to_dict()) with the
        cases of the matrix, by ID. Nothing is saved.

        A row with several IDs gives one supply per case. Returns the supplies to create
        ("items"), the IDs without a case ("unmatched"), "warnings" and a "summary".
        """
        from apps.imports.supplies import normalize_id

        from .models import MatrixCase

        cases = {}
        for pk, number, name in MatrixCase.objects.of_matrix(matrix).values_list("pk", "number", "name"):
            cases.setdefault(normalize_id(number), (pk, number, name))

        limits = {name: self.model._meta.get_field(name).max_length for name in self.FIELDS}
        items, unmatched, warnings = [], [], []
        seen = set()
        for row in data["rows"]:
            values = {key: value for key, value in row["values"].items() if key in limits}
            too_long = [key.upper() for key, value in values.items() if len(value) > limits[key]]
            if too_long:
                warnings.append(f"Fila {row['row']}: {', '.join(too_long)} supera el largo permitido. Se omitió.")
                continue
            for supply_id in row["ids"]:
                case = cases.get(normalize_id(supply_id))
                if case is None:
                    unmatched.append({"id": supply_id, "row": row["row"]})
                    continue
                key = (case[0], tuple(sorted(values.items())))
                if key in seen:  # the same supply twice for the same case
                    continue
                seen.add(key)
                items.append(
                    {"case_id": case[0], "number": case[1], "name": case[2], "row": row["row"], "values": values}
                )

        with_supplies = {item["case_id"] for item in items}
        all_cases = {case[0] for case in cases.values()}
        return {
            "items": items,
            "unmatched": unmatched,
            "warnings": warnings,
            "summary": {
                "supplies": len(items),
                "cases": len(with_supplies),
                "unmatched": len(unmatched),
                "cases_without": len(all_cases - with_supplies),
            },
        }

    @transaction.atomic
    def replace_for(self, matrix, link) -> int:
        """Saves the result of link() as the supplies of the matrix. Everything the matrix had
        is deleted first, so importing again replaces it. All or nothing."""
        self.filter(case__matrix=matrix).delete()
        supplies = [self.model(case_id=item["case_id"], **item["values"]) for item in link["items"]]
        self.bulk_create(supplies, batch_size=500)
        return len(supplies)