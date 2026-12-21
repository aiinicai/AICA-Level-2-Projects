from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.views import LoginView
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.audit.services import audit_event
from apps.core.permissions import require_cap

from .forms import LockoutAuthenticationForm, SubstituteForm, UserForm, VisibilityGrantForm
from .models import LoginHistory, Substitute, User, VisibilityGrant


class CALoginView(LoginView):
    form_class = LockoutAuthenticationForm
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        resp = super().form_valid(form)
        import time
        self.request.session["ca_login_at"] = time.time()
        self.request.session["ca_last_activity"] = time.time()
        return resp


def change_password(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        audit_event("PASSWORD_CHANGE", user)
        messages.success(request, "Password changed.")
        return redirect("dashboard")
    return render(request, "accounts/change_password.html", {"form": form})


def user_list(request):
    require_cap(request.user, "manage_users")
    return render(request, "accounts/user_list.html", {"users": User.objects.all()})


def user_edit(request, pk=None):
    require_cap(request.user, "manage_users")
    instance = get_object_or_404(User, pk=pk) if pk else User()
    form = UserForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        reset = bool(instance.pk and form.cleaned_data.get("password"))
        user = form.save()
        if reset:
            audit_event("PASSWORD_RESET_BY_ADMIN", user)
        messages.success(request, f"Saved {user}.")
        return redirect("user_edit", pk=user.pk)
    ctx = {"form": form, "obj": instance}
    if instance.pk:
        ctx["grants"] = instance.visibility_grants.select_related("group", "assessee")
        ctx["grant_form"] = VisibilityGrantForm()
    return render(request, "accounts/user_form.html", ctx)


@require_POST
def user_unlock(request, pk):
    require_cap(request.user, "manage_users")
    user = get_object_or_404(User, pk=pk)
    user.clear_failures()
    audit_event("UNLOCK", user)
    messages.success(request, f"{user} unlocked.")
    return redirect("user_list")


@require_POST
def grant_add(request, pk):
    require_cap(request.user, "manage_users")
    user = get_object_or_404(User, pk=pk)
    form = VisibilityGrantForm(request.POST)
    if form.is_valid():
        g = form.save(commit=False)
        g.user = user
        g.save()
        messages.success(request, "Visibility granted.")
    else:
        messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect("user_edit", pk=pk)


@require_POST
def grant_remove(request, pk, grant_id):
    require_cap(request.user, "manage_users")
    get_object_or_404(VisibilityGrant, pk=grant_id, user_id=pk).delete()
    messages.success(request, "Visibility removed.")
    return redirect("user_edit", pk=pk)


def login_history(request):
    require_cap(request.user, "view_all_audit")
    rows = LoginHistory.objects.select_related("user")
    if request.GET.get("user"):
        rows = rows.filter(username_tried__icontains=request.GET["user"])
    if request.GET.get("failed"):
        rows = rows.filter(success=False)
    return render(request, "accounts/login_history.html", {"rows": rows[:500]})


def substitute_list(request):
    require_cap(request.user, "manage_users")
    form = SubstituteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Substitute saved.")
        return redirect("substitute_list")
    return render(request, "accounts/substitutes.html",
                  {"form": form, "rows": Substitute.objects.select_related("principal", "substitute", "group")})


@require_POST
def substitute_delete(request, pk):
    require_cap(request.user, "manage_users")
    get_object_or_404(Substitute, pk=pk).delete()
    messages.success(request, "Substitute removed.")
    return redirect("substitute_list")
