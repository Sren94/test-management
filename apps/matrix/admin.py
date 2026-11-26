from django.contrib import admin

from .models import Matrix


@admin.register(Matrix)
class MatrixAdmin(admin.ModelAdmin):
    list_display = ("name", "project", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "project__name")