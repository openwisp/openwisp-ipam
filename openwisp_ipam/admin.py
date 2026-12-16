import csv
from copy import deepcopy
from functools import update_wrapper

import swapper
from django import forms
from django.contrib import admin, messages
from django.contrib.admin import ModelAdmin
from django.contrib.admin.utils import unquote
from django.core.exceptions import (
    ObjectDoesNotExist,
    PermissionDenied as DjangoPermissionDenied,
)
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, re_path, reverse
from django.utils.translation import gettext_lazy as _
from openwisp_users.multitenancy import MultitenantAdminMixin, MultitenantOrgFilter
from openwisp_utils.admin import TimeReadonlyAdminMixin
from rest_framework.exceptions import PermissionDenied
from reversion.admin import VersionAdmin
from reversion.models import Version

from .api.utils import AuthorizeCSVOrgManaged, CsvImportAPIException
from .base.forms import IpAddressImportForm
from .base.models import CsvImportException
from .filters import SubnetFilter, SubnetOrganizationFilter

Subnet = swapper.load_model("openwisp_ipam", "Subnet")
IpAddress = swapper.load_model("openwisp_ipam", "IpAddress")


class IpamVersionAdmin(VersionAdmin):
    def revision_view(self, request, object_id, version_id, extra_context=None):
        if request.method == "POST":
            # VersionAdmin restores historical values before checking the form.
            # Check change permission against the current object first.
            obj = self.get_object(request, unquote(object_id))
            if obj is None:
                raise Http404
            if not self.has_change_permission(request, obj):
                raise DjangoPermissionDenied
            version = get_object_or_404(
                Version.objects.get_for_object(obj), pk=version_id
            )
            self._check_version_permission(request, version)
        return super().revision_view(request, object_id, version_id, extra_context)

    def recover_view(self, request, version_id, extra_context=None):
        if request.method == "POST":
            if not self.has_add_permission(request):
                raise DjangoPermissionDenied
            version = get_object_or_404(
                Version.objects.get_for_model(self.model), pk=version_id
            )
            self._check_version_permission(request, version)
        return super().recover_view(request, version_id, extra_context)

    def _check_version_permission(self, request, version):
        # A restored object outside the admin queryset causes a redirect, which
        # reversion treats as success and commits before building the form.
        values = version.field_dict
        historical = self.model(
            **{
                field.attname: values[field.attname]
                for field in self.model._meta.concrete_fields
                if field.attname in values
            }
        )
        try:
            organization = self.get_object_organization(historical)
        except ObjectDoesNotExist:
            raise DjangoPermissionDenied
        if not self.has_change_permission(request, historical):
            raise DjangoPermissionDenied
        if not request.user.is_superuser and (
            organization is None or not request.user.is_manager(organization)
        ):
            raise DjangoPermissionDenied


@admin.register(Subnet)
class SubnetAdmin(
    IpamVersionAdmin,
    MultitenantAdminMixin,
    TimeReadonlyAdminMixin,
    ModelAdmin,
    AuthorizeCSVOrgManaged,
):
    app_label = "openwisp_ipam"
    change_form_template = "admin/openwisp-ipam/subnet/change_form.html"
    change_list_template = "admin/openwisp-ipam/subnet/change_list.html"
    multitenant_shared_relations = ["master_subnet"]
    list_display = [
        "name",
        "organization",
        "subnet",
        "master_subnet",
        "created",
        "modified",
    ]
    list_filter = [MultitenantOrgFilter]
    autocomplete_fields = ["master_subnet"]
    search_fields = ["subnet", "name"]
    list_select_related = ["organization", "master_subnet"]
    save_on_top = True

    def change_view(self, request, object_id, form_url="", extra_context=None):
        instance = self.get_object(request, object_id)
        if instance is None:
            # This is an internal Django method that redirects the
            # user to the admin index page with a message that points
            # out that the requested object does not exist.
            return self._get_obj_does_not_exist_redirect(
                request, self.model._meta, object_id
            )
        ipaddress_add_url = "admin:{0}_ipaddress_add".format(self.app_label)
        ipaddress_change_url = "admin:{0}_ipaddress_change".format(self.app_label)
        subnet_change_url = "admin:{0}_subnet_change".format(self.app_label)
        if request.GET.get("_popup"):
            return super().change_view(request, object_id, form_url, extra_context)
        # Find root master_subnet for subnet tree
        instance_root = instance
        while instance_root.master_subnet:
            instance_root = instance_root.master_subnet
        hierarchy = Subnet.objects.all()
        if not request.user.is_superuser:
            # Shared parents may have children owned by different organizations.
            hierarchy = hierarchy.filter(
                Q(organization__in=request.user.organizations_managed)
                | Q(organization__isnull=True)
            )
        instance_subnets = hierarchy.filter(
            subnet=instance_root.subnet, organization=instance_root.organization
        ).values("master_subnet", "pk", "name", "subnet")
        # Make subnet tree
        collection_depth = 0
        subnet_tree = [instance_subnets]
        while instance_subnets:
            instance_subnets = Subnet.objects.none()
            for slave_subnet in subnet_tree[collection_depth]:
                instance_subnets = instance_subnets | hierarchy.filter(
                    master_subnet=slave_subnet["pk"]
                ).values("master_subnet", "pk", "name", "subnet")
            subnet_tree.append(instance_subnets)
            collection_depth += 1

        is_org_active = instance.organization is None or instance.organization.is_active
        has_ipaddress_add_permission = (
            is_org_active
            and (instance.organization_id is not None or request.user.is_superuser)
            and self.admin_site._registry[IpAddress].has_add_permission(request)
        )
        extra_context = {
            "original": instance,
            "ipaddress_add_url": ipaddress_add_url,
            "ipaddress_change_url": ipaddress_change_url,
            "subnet_change_url": subnet_change_url,
            "subnet_tree": subnet_tree,
            "has_ipaddress_add_permission": has_ipaddress_add_permission,
            # Export retains its model-level permission on read-only subnets.
            "has_export_permission": request.user.has_perm(
                f"{self.app_label}.change_subnet"
            ),
            "is_organization_active": is_org_active,
        }
        return super().change_view(request, object_id, form_url, extra_context)

    def _check_perm(self, view, perm):
        admin_site = self.admin_site

        def inner(request, *args, **kwargs):
            if not request.user.has_perm(f"{self.app_label}.{perm}"):
                return redirect(
                    reverse("admin:index", current_app=admin_site.name),
                )
            return view(request, *args, **kwargs)

        return update_wrapper(inner, view)

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            re_path(
                r"^(?P<subnet_id>[^/]+)/export-subnet/",
                self._check_perm(self.export_view, "change_subnet"),
                name="ipam_export_subnet",
            ),
            path(
                "import-subnet/",
                self._check_perm(self.import_view, "add_subnet"),
                name="ipam_import_subnet",
            ),
        ]
        return custom_urls + urls

    def export_view(self, request, subnet_id):
        # Returns 404 if user is not a manager of the subnet's organization
        subnet = get_object_or_404(self.get_queryset(request), pk=subnet_id)
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="ip_address.csv"'
        writer = csv.writer(response)
        Subnet().export_csv(subnet.id, writer)
        return response

    def import_view(self, request):
        form = IpAddressImportForm()
        form_template = "admin/openwisp-ipam/subnet/import.html"
        subnet_list_url = f"admin:{self.app_label}_{Subnet._meta.model_name}_changelist"
        context = {
            "form": form,
            "subnet_list_url": subnet_list_url,
            "has_permission": True,
        }
        if request.method == "POST":
            form = IpAddressImportForm(request.POST, request.FILES)
            context["form"] = form
            if form.is_valid():
                file = request.FILES["csvfile"]
                try:
                    self.assert_organization_permissions(request)
                except (PermissionDenied, CsvImportAPIException) as e:
                    messages.error(request, str(e))
                    return redirect(reverse(context["subnet_list_url"]))
                if not file.name.endswith((".csv", ".xls", ".xlsx")):
                    messages.error(request, _("File type not supported."))
                    return render(request, form_template, context)
                try:
                    Subnet().import_csv(file)
                except CsvImportException as e:
                    messages.error(request, str(e))
                    return render(request, form_template, context)
                messages.success(request, _("Successfully imported data."))
                return redirect(reverse(context["subnet_list_url"]))
        return render(request, form_template, context)

    def get_csv_organization(self, request):
        data = Subnet._get_csv_reader(self, deepcopy(request.FILES["csvfile"]))
        return Subnet._get_org(self, org_slug=list(data)[2][0].strip())

    class Media:
        js = (
            "admin/js/jquery.init.js",
            "admin/js/SelectBox.js",
            "openwisp-ipam/js/subnet.js",
            "openwisp-ipam/js/minified/jstree.min.js",
            "openwisp-ipam/js/minified/plotly.min.js",
        )
        css = {
            "all": (
                "openwisp-ipam/css/admin.css",
                "openwisp-ipam/css/minified/jstree.min.css",
            )
        }


class IpAddressAdminForm(forms.ModelForm):
    class Meta:
        help_texts = {
            "subnet": _(
                "Select a subnet and the first available IP address "
                "will be automatically suggested in the ip address field"
            )
        }


@admin.register(IpAddress)
class IpAddressAdmin(
    IpamVersionAdmin, MultitenantAdminMixin, TimeReadonlyAdminMixin, ModelAdmin
):
    form = IpAddressAdminForm
    change_form_template = "admin/openwisp-ipam/ip_address/change_form.html"
    list_display = ["ip_address", "subnet", "organization", "created", "modified"]
    list_filter = [SubnetOrganizationFilter, SubnetFilter]
    search_fields = ["ip_address"]
    autocomplete_fields = ["subnet"]
    multitenant_parent = "subnet"
    list_select_related = ["subnet", "subnet__organization"]
    save_on_top = True

    class Media:
        js = (
            "admin/js/jquery.init.js",
            "openwisp-ipam/js/ip-request.js",
        )

    def organization(self, obj):
        return obj.subnet.organization

    organization.short_description = _("organization")

    def get_extra_context(self):
        url = reverse("ipam:get_next_available_ip", args=["0000"])
        return {"get_next_available_ip_url": url}

    def add_view(self, request, form_url="", extra_context=None):
        return super().add_view(request, form_url, self.get_extra_context())

    def change_view(self, request, object_id, form_url="", extra_context=None):
        return super().change_view(
            request, object_id, form_url, self.get_extra_context()
        )

    def response_add(self, request, *args, **kwargs):
        """
        Custom reponse to dismiss an add form popup for IP address.
        """
        response = super().response_add(request, *args, **kwargs)
        if request.POST.get("_popup"):
            return HttpResponse(f"""
<script type='text/javascript'>
    opener.dismissAddAnotherPopup(window, '{request.POST.get('ip_address')}');
</script>
                """)
        return response

    def response_change(self, request, *args, **kwargs):
        """
        Custom reponse to dismiss a change form popup for IP address.
        """
        response = super().response_change(request, *args, **kwargs)
        if request.POST.get("_popup"):
            return HttpResponse("""
<script type='text/javascript'>
    opener.dismissAddAnotherPopup(window);
</script>
             """)
        return response

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj=obj, **kwargs)
        subnet_field = form.base_fields.get("subnet")
        if subnet_field is not None and not request.user.is_superuser:
            # Match the API restriction even when a shared subnet ID is posted directly.
            subnet_field.queryset = subnet_field.queryset.exclude(
                organization__isnull=True
            )
        return form
