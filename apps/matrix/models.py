from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from .managers import MatrixCaseManager, MatrixManager, MatrixStepManager, MatrixSupplyManager
from .managers_change_requests import MatrixChangeRequestManager
from .managers_defects import MatrixDefectManager
from .managers_events import MatrixEventManager
from .managers_execution_history import MatrixExecutionHistoryManager
from .managers_execution_passed import MatrixExecutionPassedCaseManager
from .managers_invoices import MatrixInvoiceManager
from .managers_notes import MatrixNoteManager


class Matrix(models.Model):
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.PROTECT,
        related_name="matrices",
        verbose_name="proyecto",
    )
    name = models.CharField("nombre", max_length=150)
    is_active = models.BooleanField("activa", default=True)
    created_at = models.DateTimeField("creada el", auto_now_add=True)
    updated_at = models.DateTimeField("actualizada el", auto_now=True)

    objects = MatrixManager()

    class Meta:
        ordering = ["name"]
        verbose_name = "matriz"
        verbose_name_plural = "matrices"
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "project",
                name="unique_matrix_name_per_project",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class MatrixCase(models.Model):
    """A test case of a matrix. The first ten fields come from the Excel."""

    class Phase(models.TextChoices):
        IOT = "IOT", "IOT"
        E2E = "E2E", "E2E"
        UAT = "UAT", "UAT"

    class Channel(models.TextChoices):
        CAC_R9 = "CAC R9", "CAC R9"
        CAC_R1 = "CAC R1", "CAC R1"
        CAC_R5 = "CAC R5", "CAC R5"
        CAT_R9 = "CAT R9", "CAT R9"
        CAT_R1 = "CAT R1", "CAT R1"
        DAT_R9 = "DAT R9", "DAT R9"
        DAT_R1 = "DAT R1", "DAT R1"
        CBS_R9 = "CBS R9", "CBS R9"
        CBS_R1 = "CBS R1", "CBS R1"

    class Status(models.TextChoices):
        PASSED = "PASSED", "Pasado"
        FAILED = "FAILED", "Fallado"
        BLOCKED = "BLOCKED", "Bloqueado"
        IN_PROGRESS = "IN_PROGRESS", "En Progreso"
        NA = "NA", "NA"
        NOT_EXECUTED = "NOT_EXECUTED", "No Ejecutado"

    matrix = models.ForeignKey(
        Matrix, on_delete=models.PROTECT, related_name="cases", verbose_name="matriz"
    )
    position = models.PositiveIntegerField("posición")

    # from the Excel (matrix sheet)
    number = models.CharField("NO.", max_length=100, blank=True)
    block = models.TextField("Vertical", blank=True)
    scenario = models.TextField("Escenario", blank=True)
    complexity = models.TextField("Complejidad", blank=True)
    name = models.TextField("Nombre del caso de prueba", blank=True)
    case_type = models.TextField("Tipo de caso de prueba", blank=True)
    expected_result = models.TextField("Resultado esperado", blank=True)
    preconditions = models.TextField("Precondiciones", blank=True)
    comment = models.TextField("Comentario", blank=True)
    region = models.TextField("Región", blank=True)

    # filled in by the team
    phase = models.CharField("Fase", max_length=3, choices=Phase.choices, blank=True)
    channel_region = models.CharField(
        "Canal/Región", max_length=10, choices=Channel.choices, blank=True
    )
    jira_id = models.CharField("ID Jira", max_length=100, blank=True)
    status = models.CharField(
        "Estatus", max_length=20, choices=Status.choices, default=Status.NOT_EXECUTED
    )
    execution_date = models.DateField("Fecha de ejecución", null=True, blank=True)
    supplies = models.TextField("Insumos", blank=True)  # old free text; see MatrixSupply

    objects = MatrixCaseManager()

    class Meta:
        ordering = ["position"]
        verbose_name = "caso de prueba"
        verbose_name_plural = "casos de prueba"
        constraints = [
            models.UniqueConstraint(
                fields=["matrix", "position"], name="unique_case_position_per_matrix"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.number} {self.name}".strip()

    @property
    def sheet_details(self) -> list:
        """(label, value) of the steps-sheet columns that have data. They are the same in
        every step of the case, so the first step is enough. Uses the prefetched steps."""
        steps = list(self.steps.all())
        return steps[0].detail_items() if steps else []


class MatrixStep(models.Model):
    """A step of a test case: one row (or group of rows) of the steps sheet.

    The case-level columns of the sheet are repeated in every step.
    """

    case = models.ForeignKey(
        MatrixCase, on_delete=models.CASCADE, related_name="steps", verbose_name="caso"
    )
    position = models.PositiveIntegerField("posición")

    case_number = models.CharField("Id", max_length=100, blank=True)
    isd = models.TextField("ISD", blank=True)
    interface = models.TextField("Interfaz", blank=True)
    fd = models.TextField("FD", blank=True)
    bpd = models.TextField("BPD", blank=True)
    crd_addendum = models.TextField("CRD / Addendum", blank=True)
    module = models.TextField("Módulo", blank=True)
    group = models.TextField("Grupo", blank=True)
    bp = models.TextField("BP", blank=True)
    bp_management = models.TextField("Gerencia BP", blank=True)
    legacy = models.TextField("Legado", blank=True)
    legacy_manager = models.TextField("Gerente legado", blank=True)
    topic = models.TextField("Topic", blank=True)
    project_folio = models.TextField("Folio proyecto", blank=True)
    sisap_folio = models.TextField("Folio SISAP", blank=True)
    version = models.TextField("Versión", blank=True)
    phase = models.TextField("Fase", blank=True)
    cycle = models.TextField("Ciclo", blank=True)
    execution_type = models.TextField("Tipo de ejecución", blank=True)
    planned_execution_date = models.TextField("Fecha de planeación de ejecución", blank=True)
    test_case_origin = models.TextField("Origen de Test Cases", blank=True)
    designed_by = models.TextField("Diseñado por", blank=True)
    priority = models.TextField("Prioridad", blank=True)
    complexity = models.TextField("Complejidad", blank=True)
    telcel_area = models.TextField("Area Telcel", blank=True)
    period = models.TextField("Periodo", blank=True)
    name = models.TextField("Nombre", blank=True)
    summary = models.TextField("Summary", blank=True)
    preconditions = models.TextField("Precondiciones", blank=True)
    input_data = models.TextField("Datos de entrada", blank=True)

    # what belongs to the step itself
    step_id = models.CharField("ID-Paso", max_length=100, blank=True)
    action = models.TextField("Pasos", blank=True)
    expected_result = models.TextField("Resultado esperado", blank=True)
    comments = models.TextField("Comentarios", blank=True)

    label = models.TextField("Label", blank=True)
    trouble_ticket = models.TextField("Trouble Ticket", blank=True)
    development_folio = models.TextField("Folio de Desarrollo", blank=True)
    incident_folio = models.TextField("Folio Incidencia", blank=True)
    offer_type_verticals = models.TextField("Tipo de oferta verticales", blank=True)
    requirement_type_verticals = models.TextField("Tipo requerimiento verticales", blank=True)
    verticals = models.TextField("Vertical(es)", blank=True)

    objects = MatrixStepManager()

    DETAIL_FIELDS = (
        "isd", "interface", "fd", "bpd", "crd_addendum", "module", "group", "bp",
        "bp_management", "legacy", "legacy_manager", "topic", "project_folio", "sisap_folio",
        "version", "phase", "cycle", "execution_type", "planned_execution_date",
        "test_case_origin", "designed_by", "priority", "complexity", "telcel_area", "period",
        "name", "summary", "preconditions", "input_data", "label", "trouble_ticket",
        "development_folio", "incident_folio", "offer_type_verticals",
        "requirement_type_verticals", "verticals",
    )

    class Meta:
        ordering = ["position"]
        verbose_name = "paso de caso de prueba"
        verbose_name_plural = "pasos de casos de prueba"
        constraints = [
            models.UniqueConstraint(
                fields=["case", "position"], name="unique_step_position_per_case"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.case_number} · {self.step_id}".strip(" ·")

    def detail_items(self) -> list:
        """(label, value) of the case-level columns that have data."""
        return [
            (self._meta.get_field(name).verbose_name, getattr(self, name))
            for name in self.DETAIL_FIELDS
            if getattr(self, name)
        ]


class MatrixSupply(models.Model):
    """A supply (insumo) of a test case: the identifiers used to run it.

    A case can have several supplies. All the fields are optional because each case uses
    a different combination of them. The identifiers hold up to 100 characters; the offers
    (OP, OS) up to 250.
    """

    case = models.ForeignKey(
        MatrixCase,
        on_delete=models.CASCADE,
        related_name="supply_items",  # "supplies" is already the old text field of the case
        verbose_name="caso",
    )
    curp = models.CharField("CURP", max_length=100, blank=True)
    dn = models.CharField("DN", max_length=100, blank=True)
    iccid = models.CharField("ICCID", max_length=100, blank=True)
    imei = models.CharField("IMEI", max_length=100, blank=True)
    sku = models.CharField("SKU", max_length=100, blank=True)
    rfc = models.CharField("RFC", max_length=100, blank=True)
    op = models.CharField("OP (Oferta primaria)", max_length=250, blank=True)
    os = models.CharField("OS (Oferta secundaria)", max_length=250, blank=True)

    objects = MatrixSupplyManager()

    class Meta:
        ordering = ["pk"]
        verbose_name = "insumo"
        verbose_name_plural = "insumos"

    def __str__(self) -> str:
        values = [self.curp, self.dn, self.iccid, self.imei, self.sku, self.rfc, self.op, self.os]
        return " · ".join(value for value in values if value) or f"Insumo {self.pk}"


class MatrixNote(models.Model):
    """An important note of a matrix: what happened, what comes next and who is in charge.

    It belongs to the matrix (not to its cases), so importing the cases again keeps the notes.
    The date is only the day (no time): today's when the note is created, and it can be edited.
    """

    matrix = models.ForeignKey(
        Matrix, on_delete=models.PROTECT, related_name="notes", verbose_name="matriz"
    )
    date = models.DateField("Fecha de creación", default=timezone.localdate)
    important_notes = models.CharField("Notas importantes", max_length=3000, blank=True)
    next_steps = models.CharField("Siguientes pasos", max_length=3000, blank=True)
    responsible = models.CharField("Responsable", max_length=500, blank=True)

    objects = MatrixNoteManager()

    class Meta:
        ordering = ["-date", "-pk"]
        verbose_name = "nota importante"
        verbose_name_plural = "notas importantes"

    def __str__(self) -> str:
        return f"{self.date:%d/%m/%Y} · {self.important_notes[:40]}".strip(" ·")


class MatrixEvent(models.Model):
    """An event of the matrix's events log (bitácora de eventos).

    Like the important notes, it belongs to the matrix (not to its cases), a matrix has many
    events, and each one has its own dates. The dates are only the day (no time). The time
    fields are free text.
    """

    class Phase(models.TextChoices):
        UAT = "UAT", "UAT"
        E2E = "E2E", "E2E"
        IOT = "IOT", "IOT"

    class Category(models.TextChoices):
        EVENT = "EVENTO", "EVENTO"

    class Status(models.TextChoices):
        OPEN = "ABIERTO", "ABIERTO"
        IN_PROGRESS = "EN_PROCESO", "EN PROCESO"
        IN_TESTING = "EN_PRUEBAS", "EN PRUEBAS"
        REOPENED = "REABIERTO", "REABIERTO"
        RESOLVED = "RESUELTO", "RESUELTO"
        CLOSED = "CERRADO", "CERRADO"

    matrix = models.ForeignKey(
        Matrix, on_delete=models.PROTECT, related_name="events", verbose_name="matriz"
    )
    phase = models.CharField("Fase", max_length=3, choices=Phase.choices, blank=True)
    category = models.CharField(
        "Categoría", max_length=10, choices=Category.choices, default=Category.EVENT, blank=True
    )
    description = models.CharField("Descripción", max_length=3000, blank=True)
    event_id = models.CharField("ID", max_length=100, blank=True)
    affected_cp = models.CharField("CP Afectado", max_length=150, blank=True)
    legacy = models.CharField("Legado", max_length=200, blank=True)
    solution_owner = models.CharField("Responsable de solución", max_length=200, blank=True)
    status = models.CharField(
        "Estatus", max_length=20, choices=Status.choices, default=Status.OPEN
    )
    start_date = models.DateField("Fecha de inicio", default=timezone.localdate)
    end_date = models.DateField("Fecha de cierre", null=True, blank=True)
    solution_time = models.CharField("Tiempo de solución", max_length=50, blank=True)
    start_time = models.CharField("Hora de inicio", max_length=50, blank=True)
    end_time = models.CharField("Hora de fin", max_length=50, blank=True)
    total_time = models.CharField("Tiempo total", max_length=50, blank=True)

    objects = MatrixEventManager()

    class Meta:
        ordering = ["-start_date", "pk"]
        verbose_name = "evento de la bitácora"
        verbose_name_plural = "eventos de la bitácora"

    def __str__(self) -> str:
        return f"{self.start_date:%d/%m/%Y} · {self.event_id or self.description[:40]}".strip(" ·")


class MatrixDefect(models.Model):
    """A defect of the matrix (defectos).

    Like the events log, it belongs to the matrix (not to its cases), a matrix has many
    defects, and each one has its own dates (only the day, no time). The solution time is
    free text.
    """

    class Phase(models.TextChoices):
        UAT = "UAT", "UAT"
        E2E = "E2E", "E2E"
        IOT = "IOT", "IOT"

    class Category(models.TextChoices):
        DEFECT = "DEFECTO", "DEFECTO"

    class Status(models.TextChoices):
        OPEN = "ABIERTO", "ABIERTO"
        IN_PROGRESS = "EN_PROCESO", "EN PROCESO"
        IN_TESTING = "EN_PRUEBAS", "EN PRUEBAS"
        REOPENED = "REABIERTO", "REABIERTO"
        RESOLVED = "RESUELTO", "RESUELTO"
        CLOSED = "CERRADO", "CERRADO"

    class Priority(models.TextChoices):
        CRITICAL = "CRITICA", "CRÍTICA"
        MAJOR = "MAYOR", "MAYOR"
        MINOR = "MENOR", "MENOR"

    matrix = models.ForeignKey(
        Matrix, on_delete=models.PROTECT, related_name="defects", verbose_name="matriz"
    )
    phase = models.CharField("Fase", max_length=3, choices=Phase.choices, blank=True)
    category = models.CharField(
        "Categoría", max_length=10, choices=Category.choices, default=Category.DEFECT, blank=True
    )
    description = models.CharField("Descripción", max_length=500, blank=True)
    defect_id = models.CharField("ID", max_length=150, blank=True)
    affected_cp = models.CharField("CP Afectado", max_length=150, blank=True)
    legacy = models.CharField("Legado", max_length=150, blank=True)
    solution_owner = models.CharField("Responsable de solución", max_length=150, blank=True)
    status = models.CharField(
        "Estatus", max_length=20, choices=Status.choices, default=Status.OPEN
    )
    start_date = models.DateField("Fecha de inicio", default=timezone.localdate)
    end_date = models.DateField("Fecha de cierre", null=True, blank=True)
    solution_time = models.CharField("Tiempo de solución", max_length=50, blank=True)
    priority = models.CharField("Prioridad", max_length=10, choices=Priority.choices, blank=True)

    objects = MatrixDefectManager()

    class Meta:
        ordering = ["-start_date", "pk"]
        verbose_name = "defecto"
        verbose_name_plural = "defectos"

    def __str__(self) -> str:
        return f"{self.start_date:%d/%m/%Y} · {self.defect_id or self.description[:40]}".strip(" ·")


class MatrixChangeRequest(models.Model):
    """A change request of the matrix (change request).

    Like the defects, it belongs to the matrix (not to its cases), a matrix has many change
    requests, and each one has its own dates (only the day, no time). The solution time is
    free text.
    """

    class Phase(models.TextChoices):
        UAT = "UAT", "UAT"
        E2E = "E2E", "E2E"
        IOT = "IOT", "IOT"

    class Category(models.TextChoices):
        CHANGE_REQUEST = "CHANGE_REQUEST", "CHANGE REQUEST"

    class Status(models.TextChoices):
        OPEN = "ABIERTO", "ABIERTO"
        IN_PROGRESS = "EN_PROCESO", "EN PROCESO"
        IN_TESTING = "EN_PRUEBAS", "EN PRUEBAS"
        REOPENED = "REABIERTO", "REABIERTO"
        RESOLVED = "RESUELTO", "RESUELTO"
        CLOSED = "CERRADO", "CERRADO"

    matrix = models.ForeignKey(
        Matrix, on_delete=models.PROTECT, related_name="change_requests", verbose_name="matriz"
    )
    phase = models.CharField("Fase", max_length=3, choices=Phase.choices, blank=True)
    category = models.CharField(
        "Categoría",
        max_length=20,
        choices=Category.choices,
        default=Category.CHANGE_REQUEST,
        blank=True,
    )
    description = models.CharField("Descripción", max_length=500, blank=True)
    request_id = models.CharField("ID", max_length=150, blank=True)
    affected_cp = models.CharField("CP Afectado", max_length=150, blank=True)
    legacy = models.CharField("Legado", max_length=150, blank=True)
    solution_owner = models.CharField("Responsable de solución", max_length=150, blank=True)
    status = models.CharField(
        "Estatus", max_length=20, choices=Status.choices, default=Status.OPEN
    )
    start_date = models.DateField("Fecha de inicio", default=timezone.localdate)
    end_date = models.DateField("Fecha de cierre", null=True, blank=True)
    solution_time = models.CharField("Tiempo de solución", max_length=50, blank=True)

    objects = MatrixChangeRequestManager()

    class Meta:
        ordering = ["-start_date", "pk"]
        verbose_name = "change request"
        verbose_name_plural = "change requests"

    def __str__(self) -> str:
        return f"{self.start_date:%d/%m/%Y} · {self.request_id or self.description[:40]}".strip(" ·")


class MatrixExecutionHistory(models.Model):
    """A record of the test execution history of the matrix (historial de ejecución de pruebas).

    It belongs to the matrix (not to its cases): the day, and the time the execution started
    and ended (24 hours, no seconds). The total (end - start) is not saved: the page works it
    out from the two times, so it can never be out of date.
    """

    matrix = models.ForeignKey(
        Matrix, on_delete=models.PROTECT, related_name="execution_history", verbose_name="matriz"
    )
    date = models.DateField("Fecha", default=timezone.localdate)
    start_time = models.TimeField("Hora de inicio", null=True, blank=True)
    end_time = models.TimeField("Hora de fin", null=True, blank=True)

    objects = MatrixExecutionHistoryManager()

    class Meta:
        ordering = ["-date", "pk"]
        verbose_name = "registro del historial de ejecución"
        verbose_name_plural = "historial de ejecución de pruebas"

    def __str__(self) -> str:
        start = f"{self.start_time:%H:%M}" if self.start_time else "--:--"
        end = f"{self.end_time:%H:%M}" if self.end_time else "--:--"
        return f"{self.date:%d/%m/%Y} · {start} - {end}"


class MatrixExecutionPassedCase(models.Model):
    """A case (by its NO.) chosen as "passed" in a record of the execution history.

    A case can only be in one record of the matrix (unique matrix + NO.), and it can be taken
    out of its record to be chosen again. The NO. is saved as text on purpose: importing the
    cases again deletes and creates them, and the history must keep its data.
    """

    matrix = models.ForeignKey(
        Matrix,
        on_delete=models.PROTECT,
        related_name="execution_passed_cases",
        verbose_name="matriz",
    )
    record = models.ForeignKey(
        MatrixExecutionHistory,
        on_delete=models.CASCADE,
        related_name="passed_cases",
        verbose_name="registro",
    )
    case_number = models.CharField("NO. del caso", max_length=100)

    objects = MatrixExecutionPassedCaseManager()

    class Meta:
        ordering = ["pk"]
        verbose_name = "caso pasado del historial"
        verbose_name_plural = "casos pasados del historial"
        constraints = [
            models.UniqueConstraint(
                fields=["matrix", "case_number"], name="unique_passed_case_per_matrix"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.case_number} · registro {self.record_id}"


class MatrixInvoice(models.Model):
    """An invoice test of the matrix (facturas).

    It belongs to the matrix (not to its cases). "test_id" is the NO. of the test case it
    refers to, saved as text on purpose: importing the cases again deletes and creates them,
    and the invoices must keep their data. The dates are only the day (no time).
    """

    class Region(models.TextChoices):
        R1 = "R1", "R1"
        R2 = "R2", "R2"
        R3 = "R3", "R3"
        R4 = "R4", "R4"
        R5 = "R5", "R5"
        R6 = "R6", "R6"
        R7 = "R7", "R7"
        R8 = "R8", "R8"
        R9 = "R9", "R9"

    matrix = models.ForeignKey(
        Matrix, on_delete=models.PROTECT, related_name="invoices", verbose_name="matriz"
    )
    test_id = models.CharField("ID prueba", max_length=100, blank=True)
    line_data = models.CharField("Datos de línea", max_length=100, blank=True)
    account = models.CharField("Cuenta", max_length=50, blank=True)
    region = models.CharField("Región", max_length=2, choices=Region.choices, blank=True)
    cycle = models.CharField("Ciclo", max_length=50, blank=True)
    cutoff_date = models.DateField("Fecha de corte", null=True, blank=True)
    test_date = models.DateField("Fecha de prueba", default=timezone.localdate)
    requested = models.CharField("Solicitada", max_length=50, blank=True)
    comments = models.CharField("Comentarios", max_length=500, blank=True)

    objects = MatrixInvoiceManager()

    class Meta:
        ordering = ["-test_date", "pk"]
        verbose_name = "factura"
        verbose_name_plural = "facturas"

    def __str__(self) -> str:
        return f"{self.test_date:%d/%m/%Y} · {self.test_id or self.account}".strip(" ·")