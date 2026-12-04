from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import BaseUserCreationForm, UserChangeForm

from .models import User, normalize_new_username


class HttpsURLField(forms.URLField):
    """Django 6.0 da default sxema `https` bo‘ladi — hozirdanoq shunday."""

    def __init__(self, **kwargs):
        kwargs.setdefault("assume_scheme", "https")
        super().__init__(**kwargs)


class UserAdminCreationForm(BaseUserCreationForm):
    class Meta:
        model = User
        fields = ("username", "email", "full_name", "role")

    def clean_username(self):
        username = normalize_new_username(self.cleaned_data.get("username"))
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Bu username allaqachon band.")
        return username


class UserAdminChangeForm(UserChangeForm):
    class Meta:
        model = User
        fields = "__all__"
        field_classes = {"avatar_url": HttpsURLField}


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    form = UserAdminChangeForm
    add_form = UserAdminCreationForm
    list_display = ("username", "email", "full_name", "role", "status", "created_at")
    list_filter = ("role", "status")
    search_fields = ("username", "email", "full_name")
    ordering = ("username",)
    readonly_fields = ("id", "last_login", "created_at", "updated_at")

    fieldsets = (
        (None, {"fields": ("id", "username", "email", "password")}),
        ("Profil", {"fields": ("full_name", "avatar_url")}),
        ("Rol va holat", {"fields": ("role", "status")}),
        ("Sanalar", {"fields": ("last_login", "created_at", "updated_at")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("username", "email", "full_name", "role", "password1", "password2"),
            },
        ),
    )
    filter_horizontal = ()
