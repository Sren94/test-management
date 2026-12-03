from django.contrib import admin

from .models import Matrix, MatrixCase, MatrixStep


@admin.register(Matrix)
class MatrixAdmin(admin.ModelAdmin):
    list_display = ("name", "project", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "project__name")


@admin.register(MatrixCase)
class MatrixCaseAdmin(admin.ModelAdmin):
    list_display = ("number", "name", "matrix", "status", "position")
    list_filter = ("status", "phase")
    search_fields = ("number", "name")


@admin.register(MatrixStep)
class MatrixStepAdmin(admin.ModelAdmin):
    list_display = ("case", "step_id", "position")
    search_fields = ("case_number", "step_id")