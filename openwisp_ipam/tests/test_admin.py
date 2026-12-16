import json
from unittest.mock import patch

import reversion
from django.contrib import admin as django_admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils.safestring import mark_safe
from openwisp_users.tests.utils import TestDisabledOrgAdminMixin
from reversion.admin import VersionAdmin
from reversion.models import Version
from swapper import load_model

from . import CreateModelsMixin, PostDataMixin

User = get_user_model()
Subnet = load_model("openwisp_ipam", "Subnet")
IpAddress = load_model("openwisp_ipam", "IpAddress")


class TestAdmin(TestDisabledOrgAdminMixin, CreateModelsMixin, PostDataMixin, TestCase):
    app_label = "openwisp_ipam"

    def setUp(self):
        User.objects.create_superuser(
            username="admin", password="tester", email="admin@admin.com"
        )
        self.client.login(username="admin", password="tester")

    def test_non_existing_subnet_change_view(self):
        id = "00000000-0000-0000-0000-0000000000000"
        response = self.client.post(
            reverse(f"admin:{self.app_label}_subnet_change", args=[id]), follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            f"Subnet with ID “{id}” doesn’t exist. Perhaps it was deleted?",
            html=True,
        )

    def test_ipaddress_invalid_entry(self):
        subnet = self._create_subnet(subnet="10.0.0.0/24", description="Sample Subnet")
        post_data = self._post_data(
            ip_address="1234",
            subnet=str(subnet.id),
            created_0="2017-08-08",
            created_1="15:16:10",
            modified_0="2017-08-08",
            modified_1="15:16:10",
        )
        response = self.client.post(
            reverse("admin:{0}_ipaddress_add".format(self.app_label)),
            json.loads(post_data),
            follow=True,
        )
        self.assertContains(response, "ok")
        self.assertContains(response, "Enter a valid IPv4 or IPv6 address.")

    def test_ipaddress_change(self):
        subnet = self._create_subnet(subnet="10.0.0.0/24", description="Sample Subnet")
        obj = self._create_ipaddress(ip_address="10.0.0.1", subnet=subnet)

        response = self.client.get(
            reverse("admin:{0}_ipaddress_change".format(self.app_label), args=[obj.pk]),
            follow=True,
        )
        self.assertContains(response, "ok")
        self.assertEqual(IpAddress.objects.get(pk=obj.pk).ip_address, "10.0.0.1")

    def test_ipv4_subnet_change(self):
        subnet = self._create_subnet(subnet="10.0.0.0/24", description="Sample Subnet")
        self._create_ipaddress(ip_address="10.0.0.1", subnet=subnet)
        url = reverse(
            "admin:{0}_subnet_change".format(self.app_label), args=[subnet.pk]
        )
        response = self.client.get(url)
        self.assertContains(response, "ok")
        self.assertContains(
            response, '<h3 class="subnet-visual">Subnet Visual Display</h3>'
        )
        self.assertContains(response, 'id="graph-loading"')
        self.assertContains(response, 'id="graph-error" class="errorlist hide"')
        self.assertContains(
            response,
            reverse("ipam:subnet_allocation", args=(subnet.id,)),
        )

    def test_ipv6_subnet_change(self):
        subnet = self._create_subnet(
            subnet="fdb6:21b:a477::9f7/64", description="Sample Subnet"
        )
        self._create_ipaddress(ip_address="fdb6:21b:a477::9f7", subnet=subnet)

        response = self.client.get(
            reverse("admin:{0}_subnet_change".format(self.app_label), args=[subnet.pk]),
            follow=True,
        )
        self.assertContains(response, "ok")
        self.assertContains(
            response, '<h3 class="subnet-visual">Subnet Visual Display</h3>'
        )

    def test_subnet_change_escapes_translated_graph_labels(self):
        subnet = self._create_subnet(subnet="10.0.0.0/24")
        url = reverse(f"admin:{self.app_label}_subnet_change", args=[subnet.pk])
        with patch(
            "django.template.base.gettext_lazy", return_value=mark_safe("Allocation's")
        ):
            response = self.client.get(url)
        self.assertContains(response, "'Allocation\\u0027s'")

    def test_subnet_invalid_entry(self):
        post_data = self._post_data(
            subnet=1234,
            created_0="2017-08-08",
            created_1="15:16:10",
            modified_0="2017-08-08",
            modified_1="15:16:10",
        )

        response = self.client.post(
            reverse("admin:{0}_subnet_add".format(self.app_label)),
            json.loads(post_data),
            follow=True,
        )
        self.assertContains(response, "ok")
        self.assertContains(response, "Enter a valid CIDR address.")

    def test_subnet_popup_response(self):
        subnet = self._create_subnet(
            subnet="fdb6:21b:a477::9f7/64", description="Sample Subnet"
        )
        self._create_ipaddress(ip_address="fdb6:21b:a477::9f7", subnet=subnet)
        change_path = reverse(
            "admin:{0}_subnet_change".format(self.app_label), args=[subnet.id]
        )
        response = self.client.get(
            f"{change_path}?_popup=1",
            follow=True,
        )
        self.assertContains(response, "ok")

    def test_add_ipaddress_response(self):
        subnet = self._create_subnet(subnet="10.0.0.0/24", description="Sample Subnet")
        post_data = self._post_data(
            ip_address="10.0.0.1",
            subnet=str(subnet.id),
            created_0="2017-08-08",
            created_1="15:16:10",
            modified_0="2017-08-08",
            modified_1="15:16:10",
        )
        response = self.client.post(
            reverse("admin:{0}_ipaddress_add".format(self.app_label)),
            json.loads(post_data),
            follow=True,
        )
        self.assertContains(response, "ok")

    def test_change_ipaddress_response(self):
        subnet = self._create_subnet(subnet="10.0.0.0/24", description="Sample Subnet")
        obj = self._create_ipaddress(ip_address="10.0.0.2", subnet=subnet)
        post_data = self._post_data(
            ip_address="10.0.0.2",
            subnet=str(subnet.id),
            created_0="2017-08-08",
            created_1="15:16:10",
            modified_0="2019-08-08",
            modified_1="15:16:10",
        )
        response = self.client.post(
            reverse(f"admin:{self.app_label}_ipaddress_change", args=[obj.pk]),
            json.loads(post_data),
            follow=True,
        )
        self.assertContains(response, "ok")

    def test_add_ipaddress_popup_response(self):
        subnet = self._create_subnet(subnet="10.0.0.0/24", description="Sample Subnet")
        post_data = self._post_data(
            ip_address="10.0.0.1",
            subnet=str(subnet.id),
            created_0="2017-08-08",
            created_1="15:16:10",
            modified_0="2017-08-08",
            modified_1="15:16:10",
            _popup=1,
        )
        response = self.client.post(
            reverse("admin:{0}_ipaddress_add".format(self.app_label)),
            json.loads(post_data),
        )
        self.assertContains(
            response, "opener.dismissAddAnotherPopup(window, '10.0.0.1');"
        )

    def test_change_ipaddress_popup_response(self):
        subnet = self._create_subnet(subnet="10.0.0.0/24", description="Sample Subnet")
        obj = self._create_ipaddress(ip_address="10.0.0.2", subnet=subnet)
        post_data = self._post_data(
            ip_address="10.0.0.2",
            subnet=str(subnet.id),
            created_0="2017-08-08",
            created_1="15:16:10",
            modified_0="2019-08-08",
            modified_1="15:16:10",
            _popup=1,
        )
        response = self.client.post(
            reverse(f"admin:{self.app_label}_ipaddress_change", args=[obj.pk]),
            json.loads(post_data),
        )
        self.assertContains(response, "opener.dismissAddAnotherPopup(window);")

    def test_csv_upload(self):
        self._create_org(name="Monachers", slug="monachers")
        csv_data = """Monachers - Matera,
        10.27.1.0/24,
        monachers,
        ,
        ip address,description
        10.27.1.1,Monachers
        10.27.1.252,NanoStation M5
        10.27.1.253,NanoStation M5
        10.27.1.254,Nano Beam 5 19AC"""
        csvfile = SimpleUploadedFile("data.csv", bytes(csv_data, "utf-8"))
        response = self.client.post(
            reverse("admin:ipam_import_subnet"),
            {"csvfile": csvfile},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(str(Subnet.objects.first().subnet), "10.27.1.0/24")
        self.assertEqual(str(IpAddress.objects.all()[0].ip_address), "10.27.1.1")
        self.assertEqual(str(IpAddress.objects.all()[1].ip_address), "10.27.1.252")
        self.assertEqual(str(IpAddress.objects.all()[2].ip_address), "10.27.1.253")
        self.assertEqual(str(IpAddress.objects.all()[3].ip_address), "10.27.1.254")

    def test_existing_csv_data(self):
        subnet = self._create_subnet(name="Monachers - Matera", subnet="10.27.1.0/24")
        self._create_ipaddress(
            ip_address="10.27.1.1", subnet=subnet, description="Monachers"
        )
        csv_data = """Monachers - Matera,
        10.27.1.0/24,
        test-org,
        ip address,description
        10.27.1.1,Monachers
        10.27.1.252,NanoStation M5
        10.27.1.253,NanoStation M5
        10.27.1.254,Nano Beam 5 19AC"""
        csvfile = SimpleUploadedFile("data.csv", bytes(csv_data, "utf-8"))
        response = self.client.post(
            reverse("admin:ipam_import_subnet"),
            {"csvfile": csvfile},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(str(IpAddress.objects.all()[1].ip_address), "10.27.1.252")
        self.assertEqual(str(IpAddress.objects.all()[2].ip_address), "10.27.1.253")
        self.assertEqual(str(IpAddress.objects.all()[3].ip_address), "10.27.1.254")

    def test_invalid_file_type(self):
        csv_data = """Monachers - Matera,
        10.27.1.0/24,
        ,
        ip address,description
        10.27.1.1,Monachers
        10.27.1.252,NanoStation M5
        10.27.1.253,NanoStation M5
        10.27.1.254,Nano Beam 5 19AC"""
        csvfile = SimpleUploadedFile("data.txt", bytes(csv_data, "utf-8"))
        response = self.client.post(
            reverse("admin:ipam_import_subnet"),
            {"csvfile": csvfile},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "File type not supported.")

    def test_invalid_subnet_csv_data(self):
        csv_data = """Monachers - Matera,
        12324324,
        ,
        ip address,description
        10.27.1.1,Monachers
        NanoStation M5
        10.27.1.253,NanoStation M5
        10.27.1.254,Nano Beam 5 19AC"""
        csvfile = SimpleUploadedFile("data.csv", bytes(csv_data, "utf-8"))
        response = self.client.post(
            reverse("admin:ipam_import_subnet"),
            {"csvfile": csvfile},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "does not appear to be an IPv4 or IPv6 network")

    def test_invalid_ipaddress_csv_data(self):
        self._create_org(name="Monachers", slug="monachers")
        csv_data = """Monachers - Matera,
        10.27.1.0/24,
        monachers,
        ,
        ip address,description
        10123142131,Monachers
        10.27.1.252,NanoStation M5
        10.27.1.253,NanoStation M5
        10.27.1.254,Nano Beam 5 19AC"""
        csvfile = SimpleUploadedFile("data.csv", bytes(csv_data, "utf-8"))
        response = self.client.post(
            reverse("admin:ipam_import_subnet"),
            {"csvfile": csvfile},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "does not appear to be an IPv4 or IPv6 address")

    def test_subnet_csv_export(self):
        subnet = self._create_subnet(subnet="10.0.0.0/24", name="Sample Subnet")
        self._create_ipaddress(
            ip_address="10.0.0.1", subnet=subnet, description="Testing"
        )
        self._create_ipaddress(
            ip_address="10.0.0.2", subnet=subnet, description="Testing"
        )
        self._create_ipaddress(ip_address="10.0.0.3", subnet=subnet)
        self._create_ipaddress(ip_address="10.0.0.4", subnet=subnet)

        csv_data = """Sample Subnet\r
        10.0.0.0/24\r
        test-org\r
        \r
        ip_address,description\r
        10.0.0.1,Testing\r
        10.0.0.2,Testing\r
        10.0.0.3,\r
        10.0.0.4,\r
        """
        csv_data = bytes(csv_data.replace("        ", ""), "utf-8")
        url = reverse("admin:ipam_export_subnet", args=[subnet.id])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, csv_data)

    def test_importcsv_form(self):
        response = self.client.get(reverse("admin:ipam_import_subnet"))
        self.assertEqual(response.status_code, 200)

    def test_hierarchy_tree(self):
        subnet_root = self._create_subnet(subnet="11.0.0.0/23", name="Root")
        subnet_child = self._create_subnet(
            subnet="11.0.0.0/24", name="Child#1", master_subnet=subnet_root
        )
        self._create_subnet(
            subnet="11.0.1.0/24", name="Child#2", master_subnet=subnet_root
        )
        self._create_subnet(
            subnet="11.0.0.0/25", name="Grantchild#1", master_subnet=subnet_child
        )
        url = reverse(
            "admin:{0}_subnet_change".format(self.app_label), args=[subnet_child.id]
        )
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "11.0.0.0/23 (Root)")
        self.assertContains(response, "11.0.0.0/24 (Child#1)")
        self.assertContains(response, "11.0.1.0/24 (Child#2)")
        self.assertContains(response, "11.0.0.0/25 (Grantchild#1)")

    def test_subnet_change_view_ipaddress_add_permission_flag(self):
        subnet = self._create_subnet(subnet="10.0.0.0/24", description="Sample Subnet")
        url = reverse(f"admin:{self.app_label}_subnet_change", args=[subnet.id])

        with self.subTest("superuser can add IP addresses"):
            response = self.client.get(url)
            self.assertContains(response, "hasIpaddressAddPermission = true;")

        with self.subTest("staff user cannot add IP addresses"):
            org = subnet.organization
            staff_user = self._create_user(
                username="staff", email="staff@staff.com", is_staff=True
            )
            # Default operator and administrator groups grant IP address add permission.
            staff_user.user_permissions.add(
                *Permission.objects.filter(
                    codename__in=["view_subnet", "view_ipaddress"]
                )
            )
            self._create_org_user(organization=org, user=staff_user, is_admin=True)
            self.client.force_login(staff_user)
            response = self.client.get(url)
            self.assertContains(response, "hasIpaddressAddPermission = false;")

    def test_subnet_change_view_disabled_org_excludes_ipaddress_add_permission(self):
        subnet = self._create_disabled_org_subnet(subnet="10.72.0.0/24")
        url = reverse(f"admin:{self.app_label}_subnet_change", args=[subnet.id])
        response = self.client.get(url)
        self.assertContains(response, "hasIpaddressAddPermission = false;")

    def test_subnet_add_rendered(self):
        url = reverse(f"admin:{self.app_label}_subnet_add")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

    def test_ipaddress_add_rendered(self):
        url = reverse(f"admin:{self.app_label}_ipaddress_add")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

    def test_change_view_master_multitenant(self):
        master1 = self._create_subnet(subnet="10.0.0.0/16")
        child1 = self._create_subnet(subnet="10.0.0.0/24", master_subnet=master1)
        org2 = self._create_org(name="org2", slug="org2")
        self._create_subnet(subnet="10.0.0.0/16", organization=org2)
        url = reverse(f"admin:{self.app_label}_subnet_change", args=[child1.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

    def test_admin_group_permission(self):
        admin = Group.objects.get(name="Administrator")
        admin_permissions = [
            "add_ipaddress",
            "change_ipaddress",
            "delete_ipaddress",
            "view_ipaddress",
            "add_subnet",
            "change_subnet",
            "delete_subnet",
            "view_subnet",
        ]
        perms = list(admin.permissions.values_list("codename", flat=True))
        for p in admin_permissions:
            self.assertIn(p, perms)

    def test_operator_group_permission(self):
        operator = Group.objects.get(name="Operator")
        operator_permissions = [
            "add_ipaddress",
            "change_ipaddress",
            "delete_ipaddress",
            "view_ipaddress",
            "view_subnet",
        ]
        perms = list(operator.permissions.values_list("codename", flat=True))
        for p in operator_permissions:
            self.assertIn(p, perms)

    def test_admin_menu_items(self):
        # Test menu items (openwisp-utils menu) for Subnet and IpAddress models
        models = [
            "ipaddress",
            "subnet",
        ]
        response = self.client.get(reverse("admin:index"))
        for model in models:
            with self.subTest(f"test_admin_group_for_{model}_model"):
                url = reverse(f"admin:{self.app_label}_{model}_changelist")
                self.assertContains(response, f'class="mg-link" href="{url}"')
        with self.subTest("test_ipam_group_is_registered"):
            self.assertContains(
                response,
                '<div class="mg-dropdown-label">Ipam </div>',
                html=True,
            )

    def test_operator_import_export_subnet(self):
        def assert_response(response):
            self.assertEqual(response.redirect_chain[0], (reverse("admin:index"), 302))
            self.assertEqual(response.status_code, 200)

        operator = User.objects.create_user(
            username="operator",
            password="tester",
            is_staff=True,
            email="tester@openwisp.org",
        )
        Group.objects.filter(name="Operator").first().user_set.add(operator)
        self.client.login(username="operator", password="tester")
        with self.subTest("test_operator_subnet_import"):
            response = self.client.get(reverse("admin:ipam_import_subnet"), follow=True)
            assert_response(response)
        subnet = self._create_subnet(subnet="10.0.0.0/24", name="Test Subnet")
        with self.subTest("test_operator_subnet_export"):
            response = self.client.get(
                reverse("admin:ipam_export_subnet", args=[subnet.id]), follow=True
            )
            assert_response(response)

    def test_subnet_disabled_org_admin_crud(self):
        org = self._create_org(name="disabled-org", slug="disabled-org")
        subnet = self._create_disabled_org_subnet(
            organization=org, subnet="10.70.0.0/24"
        )
        change_data = {
            "name": "changed",
            "subnet": "10.70.0.0/24",
            "description": "",
            "organization": str(org.pk),
        }
        create_data = {
            "name": "new-subnet",
            "subnet": "10.70.1.0/24",
            "description": "",
            "organization": str(org.pk),
        }
        self._test_disabled_org_admin_crud(subnet, change_data, create_data=create_data)

    def test_ipaddress_disabled_org_admin_crud(self):
        org = self._create_org(name="disabled-org", slug="disabled-org")
        subnet = self._create_subnet(organization=org, subnet="10.71.0.0/24")
        ip_address = self._create_ipaddress(ip_address="10.71.0.5", subnet=subnet)
        org.is_active = False
        org.save(update_fields=["is_active"])
        change_data = {
            "ip_address": "10.71.0.5",
            "subnet": str(subnet.pk),
            "description": "changed",
        }
        create_data = {
            "ip_address": "10.71.0.6",
            "subnet": str(subnet.pk),
            "description": "",
        }
        self._test_disabled_org_admin_crud(
            ip_address,
            change_data,
            organization=org,
            unchanged_field="description",
            create_data=create_data,
        )

    def test_subnet_admin_add_form_excludes_disabled_org(self):
        org = self._create_org(name="disabled-org", slug="disabled-org")
        org.is_active = False
        org.save(update_fields=["is_active"])
        url = reverse(f"admin:{self.app_label}_subnet_add")
        self._test_disabled_org_admin_org_field_excludes_disabled(url, org)
        self.client.login(username="admin", password="tester")
        post_data = {
            "name": "should-not-be-created",
            "subnet": "10.72.0.0/24",
            "description": "",
            "organization": str(org.pk),
        }
        response = self.client.post(url, post_data, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Subnet.objects.filter(subnet="10.72.0.0/24").count(), 0)

    def test_subnet_admin_master_subnet_excludes_disabled_org(self):
        org = self._create_org(name="disabled-org", slug="disabled-org")
        disabled_subnet = self._create_disabled_org_subnet(
            organization=org, subnet="10.73.0.0/24"
        )
        request = RequestFactory().get(reverse(f"admin:{self.app_label}_subnet_add"))
        request.user = User.objects.get(username="admin")
        model_admin = django_admin.site._registry[Subnet]
        form_class = model_admin.get_form(request)
        master_subnet_qs = form_class.base_fields["master_subnet"].queryset
        self.assertNotIn(
            disabled_subnet.pk, master_subnet_qs.values_list("pk", flat=True)
        )

    def test_ipaddress_admin_add_form_excludes_disabled_org_subnet(self):
        org = self._create_org(name="disabled-org", slug="disabled-org")
        disabled_subnet = self._create_disabled_org_subnet(
            organization=org, subnet="10.74.0.0/24"
        )
        request = RequestFactory().get(reverse(f"admin:{self.app_label}_ipaddress_add"))
        request.user = User.objects.get(username="admin")
        model_admin = django_admin.site._registry[IpAddress]
        form_class = model_admin.get_form(request)
        subnet_qs = form_class.base_fields["subnet"].queryset
        self.assertNotIn(disabled_subnet.pk, subnet_qs.values_list("pk", flat=True))
        post_data = {
            "ip_address": "10.74.0.5",
            "subnet": str(disabled_subnet.pk),
            "description": "",
        }
        response = self.client.post(
            reverse(f"admin:{self.app_label}_ipaddress_add"), post_data, follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(IpAddress.objects.filter(ip_address="10.74.0.5").count(), 0)

    def test_admin_export_view_disabled_org(self):
        subnet = self._create_disabled_org_subnet(subnet="10.75.0.0/24")
        url = reverse("admin:ipam_export_subnet", args=[subnet.id])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")

    def test_admin_import_view_disabled_org(self):
        org = self._create_org(name="disabled-import-org", slug="disabled-import-org")
        org.is_active = False
        org.save(update_fields=["is_active"])
        csv_data = """Disabled Import,
        10.76.1.0/24,
        disabled-import-org,
        ,
        ip address,description
        10.76.1.1,Disabled"""
        csvfile = SimpleUploadedFile("data.csv", bytes(csv_data, "utf-8"))
        response = self.client.post(
            reverse("admin:ipam_import_subnet"), {"csvfile": csvfile}, follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "The import operation failed because the data being imported "
            "belongs to a disabled organization: “disabled-import-org”.",
        )
        self.assertEqual(Subnet.objects.filter(subnet="10.76.1.0/24").count(), 0)

    def test_subnet_admin_delete_selected_disabled_org(self):
        subnet = self._create_disabled_org_subnet(subnet="10.77.0.0/24")
        url = reverse(f"admin:{self.app_label}_subnet_changelist")
        response = self.client.post(
            url,
            {
                "action": "delete_selected",
                "_selected_action": [str(subnet.pk)],
                "post": "yes",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Subnet.objects.filter(pk=subnet.pk).exists(), False)

    def test_ipaddress_admin_delete_selected_disabled_org(self):
        subnet = self._create_disabled_org_subnet(subnet="10.78.0.0/24")
        ip_address = self._create_ipaddress(ip_address="10.78.0.5", subnet=subnet)
        url = reverse(f"admin:{self.app_label}_ipaddress_changelist")
        response = self.client.post(
            url,
            {
                "action": "delete_selected",
                "_selected_action": [str(ip_address.pk)],
                "post": "yes",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(IpAddress.objects.filter(pk=ip_address.pk).exists(), False)

    def test_disabled_org_revision_posts_are_blocked_before_restore(self):
        subnet = self._create_disabled_org_subnet(subnet="10.79.0.0/24")
        ip_address = self._create_ipaddress(ip_address="10.79.0.5", subnet=subnet)

        with self.subTest("subnet revision"):
            url = reverse(
                f"admin:{self.app_label}_subnet_revision", args=[subnet.pk, 1]
            )
            with patch.object(VersionAdmin, "revision_view", autospec=True) as restore:
                response = self.client.post(url)
            self.assertEqual(response.status_code, 403)
            restore.assert_not_called()

        with self.subTest("IP address revision"):
            url = reverse(
                f"admin:{self.app_label}_ipaddress_revision", args=[ip_address.pk, 1]
            )
            with patch.object(VersionAdmin, "revision_view", autospec=True) as restore:
                response = self.client.post(url)
            self.assertEqual(response.status_code, 403)
            restore.assert_not_called()

    def test_ipaddress_admin_shared_subnet_rejected_for_non_superuser(self):
        managed_org = self._create_org(name="managed-org", slug="managed-org")
        shared_subnet = self._create_subnet(subnet="10.80.0.0/24", organization=None)
        managed_subnet = self._create_subnet(
            subnet="10.81.0.0/24", organization=managed_org
        )
        ip_address = self._create_ipaddress(
            ip_address="10.81.0.5", subnet=managed_subnet
        )
        manager = self._create_administrator(
            organizations=[managed_org],
            username="org-manager",
            email="org-manager@example.com",
        )
        self.client.force_login(manager)

        with self.subTest("manager cannot add an IP address to a shared subnet"):
            response = self.client.post(
                reverse(f"admin:{self.app_label}_ipaddress_add"),
                {
                    "ip_address": "10.80.0.5",
                    "subnet": str(shared_subnet.pk),
                    "description": "",
                },
                follow=True,
            )
            self.assertEqual(response.status_code, 200)
            self.assertFormError(
                response.context["adminform"].form,
                "subnet",
                "Select a valid choice. That choice is not one of "
                "the available choices.",
            )
            self.assertEqual(IpAddress.objects.filter(subnet=shared_subnet).count(), 0)

        with self.subTest("manager cannot move an IP address to a shared subnet"):
            response = self.client.post(
                reverse(
                    f"admin:{self.app_label}_ipaddress_change", args=[ip_address.pk]
                ),
                {
                    "ip_address": "10.80.0.6",
                    "subnet": str(shared_subnet.pk),
                    "description": "moved",
                },
                follow=True,
            )
            self.assertEqual(response.status_code, 200)
            self.assertFormError(
                response.context["adminform"].form,
                "subnet",
                "Select a valid choice. That choice is not one of "
                "the available choices.",
            )
            ip_address.refresh_from_db()
            self.assertEqual(ip_address.subnet_id, managed_subnet.pk)
            self.assertEqual(ip_address.description, "")
            self.assertEqual(str(ip_address.ip_address), "10.81.0.5")

        with self.subTest("manager can add an IP address to a managed subnet"):
            response = self.client.post(
                reverse(f"admin:{self.app_label}_ipaddress_add"),
                {
                    "ip_address": "10.81.0.6",
                    "subnet": str(managed_subnet.pk),
                    "description": "",
                },
            )
            self.assertEqual(response.status_code, 302)
            self.assertEqual(
                IpAddress.objects.filter(
                    subnet=managed_subnet, ip_address="10.81.0.6"
                ).count(),
                1,
            )

        with self.subTest("superuser can add an IP address to a shared subnet"):
            self.client.force_login(User.objects.get(username="admin"))
            response = self.client.post(
                reverse(f"admin:{self.app_label}_ipaddress_add"),
                {
                    "ip_address": "10.80.0.7",
                    "subnet": str(shared_subnet.pk),
                    "description": "",
                },
            )
            self.assertEqual(response.status_code, 302)
            self.assertEqual(
                IpAddress.objects.filter(
                    subnet=shared_subnet, ip_address="10.80.0.7"
                ).count(),
                1,
            )

    def test_subnet_change_view_shared_subnet_ipaddress_add_permission(self):
        shared_subnet = self._create_subnet(subnet="10.84.0.0/24", organization=None)
        url = reverse(f"admin:{self.app_label}_subnet_change", args=[shared_subnet.pk])
        response = self.client.get(url)
        self.assertContains(response, "hasIpaddressAddPermission = true;")
        managed_org = self._create_org(name="managed-org", slug="managed-org")
        manager = self._create_administrator(organizations=[managed_org])
        self.client.force_login(manager)
        model_admin = django_admin.site._registry[Subnet]
        # Shared subnets are normally hidden in admin; exercise the flag if an
        # extension grants managers access to the shared subnet change view.
        with patch.object(
            model_admin, "get_queryset", return_value=Subnet.objects.all()
        ):
            response = self.client.get(url)
        self.assertContains(response, "hasIpaddressAddPermission = false;")

    def test_subnet_admin_export_and_import_buttons_for_disabled_org(self):
        disabled_subnet = self._create_disabled_org_subnet(subnet="10.82.0.0/24")
        url = reverse(
            f"admin:{self.app_label}_subnet_change", args=[disabled_subnet.pk]
        )
        response = self.client.get(url)
        self.assertContains(
            response,
            reverse("admin:ipam_export_subnet", args=[disabled_subnet.pk]),
        )
        self.assertNotContains(response, "Import Addresses into Subnet")

        active_subnet = self._create_subnet(subnet="10.83.0.0/24")
        url = reverse(f"admin:{self.app_label}_subnet_change", args=[active_subnet.pk])
        response = self.client.get(url)
        self.assertContains(
            response, reverse("admin:ipam_export_subnet", args=[active_subnet.pk])
        )
        self.assertContains(response, "Import Addresses into Subnet")

    def test_revision_post_cannot_move_subnet_between_active_and_disabled_orgs(self):
        with self.subTest("current organization is disabled"):
            active_org = self._create_org(name="active-org", slug="active-org")
            disabled_org = self._create_org(name="disabled-org", slug="disabled-org")
            with reversion.create_revision():
                subnet = self._create_subnet(
                    subnet="10.85.0.0/24", organization=active_org
                )
            version = Version.objects.get_for_object(subnet).first()
            subnet.organization = disabled_org
            subnet.save()
            disabled_org.is_active = False
            disabled_org.save(update_fields=["is_active"])
            response = self.client.post(
                reverse(
                    f"admin:{self.app_label}_subnet_revision",
                    args=[subnet.pk, version.pk],
                ),
                {
                    "name": subnet.name,
                    "subnet": "10.85.0.0/24",
                    "organization": str(active_org.pk),
                    "master_subnet": "",
                    "description": "",
                    "_save": "Save",
                },
            )
            self.assertEqual(response.status_code, 403)
            subnet.refresh_from_db()
            self.assertEqual(subnet.organization_id, disabled_org.pk)

        with self.subTest("revision organization is disabled"):
            disabled_org = self._create_org(
                name="revision-disabled-org", slug="revision-disabled-org"
            )
            active_org = self._create_org(
                name="revision-active-org", slug="revision-active-org"
            )
            with reversion.create_revision():
                subnet = self._create_subnet(
                    subnet="10.86.0.0/24", organization=disabled_org
                )
            version = Version.objects.get_for_object(subnet).first()
            subnet.organization = active_org
            subnet.save()
            disabled_org.is_active = False
            disabled_org.save(update_fields=["is_active"])
            response = self.client.post(
                reverse(
                    f"admin:{self.app_label}_subnet_revision",
                    args=[subnet.pk, version.pk],
                ),
                {
                    "name": subnet.name,
                    "subnet": "10.86.0.0/24",
                    "organization": str(disabled_org.pk),
                    "master_subnet": "",
                    "description": "",
                    "_save": "Save",
                },
            )
            self.assertEqual(response.status_code, 403)
            subnet.refresh_from_db()
            self.assertEqual(subnet.organization_id, active_org.pk)

    def test_operator_cannot_export_managed_subnet_in_admin(self):
        managed_org = self._create_org(name="managed-org", slug="managed-org")
        subnet = self._create_subnet(subnet="10.87.0.0/24", organization=managed_org)
        operator = self._create_operator(organizations=[managed_org])
        self.client.force_login(operator)
        export_url = reverse("admin:ipam_export_subnet", args=[subnet.pk])

        response = self.client.get(
            reverse(f"admin:{self.app_label}_subnet_change", args=[subnet.pk])
        )
        self.assertNotContains(response, export_url)
        response = self.client.get(export_url)
        self.assertRedirects(response, reverse("admin:index"))

    def test_revision_post_cannot_move_ip_out_of_disabled_org(self):
        active_org = self._create_org(name="active-org", slug="active-org")
        disabled_org = self._create_org(name="disabled-org", slug="disabled-org")
        active_subnet = self._create_subnet(
            subnet="10.88.0.0/24", organization=active_org
        )
        disabled_subnet = self._create_subnet(
            subnet="10.88.0.0/24", organization=disabled_org
        )
        with reversion.create_revision():
            ip_address = self._create_ipaddress(
                ip_address="10.88.0.5", subnet=active_subnet
            )
        version = Version.objects.get_for_object(ip_address).first()
        ip_address.subnet = disabled_subnet
        ip_address.save()
        disabled_org.is_active = False
        disabled_org.save(update_fields=["is_active"])

        response = self.client.post(
            reverse(
                f"admin:{self.app_label}_ipaddress_revision",
                args=[ip_address.pk, version.pk],
            ),
            {
                "ip_address": "10.88.0.5",
                "subnet": str(active_subnet.pk),
                "description": "",
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 403)
        ip_address.refresh_from_db()
        self.assertEqual(ip_address.subnet_id, disabled_subnet.pk)

    def test_manager_cannot_restore_subnet_to_disabled_org(self):
        active_org = self._create_org(name="active-org", slug="active-org")
        disabled_org = self._create_org(name="disabled-org", slug="disabled-org")
        manager = self._create_administrator(organizations=[active_org, disabled_org])
        with reversion.create_revision():
            subnet = self._create_subnet(
                subnet="10.89.0.0/24", organization=disabled_org
            )
        version = Version.objects.get_for_object(subnet).first()
        subnet.organization = active_org
        subnet.save()
        disabled_org.is_active = False
        disabled_org.save(update_fields=["is_active"])
        self.client.force_login(manager)

        response = self.client.post(
            reverse(
                f"admin:{self.app_label}_subnet_revision", args=[subnet.pk, version.pk]
            ),
            {
                "name": subnet.name,
                "subnet": "10.89.0.0/24",
                "organization": str(disabled_org.pk),
                "description": "",
                "_save": "Save",
            },
        )
        subnet.refresh_from_db()
        self.assertEqual(subnet.organization_id, active_org.pk)
        self.assertEqual(response.status_code, 403)

    def test_manager_cannot_restore_ip_to_disabled_org(self):
        active_org = self._create_org(name="active-org", slug="active-org")
        disabled_org = self._create_org(name="disabled-org", slug="disabled-org")
        manager = self._create_administrator(organizations=[active_org, disabled_org])
        active_subnet = self._create_subnet(
            subnet="10.90.0.0/24", organization=active_org
        )
        disabled_subnet = self._create_subnet(
            subnet="10.90.0.0/24", organization=disabled_org
        )
        with reversion.create_revision():
            ip_address = self._create_ipaddress(
                ip_address="10.90.0.5", subnet=disabled_subnet
            )
        version = Version.objects.get_for_object(ip_address).first()
        ip_address.subnet = active_subnet
        ip_address.save()
        disabled_org.is_active = False
        disabled_org.save(update_fields=["is_active"])
        self.client.force_login(manager)

        response = self.client.post(
            reverse(
                f"admin:{self.app_label}_ipaddress_revision",
                args=[ip_address.pk, version.pk],
            ),
            {
                "ip_address": "10.90.0.5",
                "subnet": str(disabled_subnet.pk),
                "description": "",
                "_save": "Save",
            },
        )
        ip_address.refresh_from_db()
        self.assertEqual(ip_address.subnet_id, active_subnet.pk)
        self.assertEqual(response.status_code, 403)

    def test_manager_cannot_restore_subnet_to_unmanaged_org(self):
        managed_org = self._create_org(name="managed-org", slug="managed-org")
        unmanaged_org = self._create_org(name="unmanaged-org", slug="unmanaged-org")
        manager = self._create_administrator(organizations=[managed_org])
        with reversion.create_revision():
            subnet = self._create_subnet(
                subnet="10.91.0.0/24", organization=unmanaged_org
            )
        version = Version.objects.get_for_object(subnet).first()
        subnet.organization = managed_org
        subnet.save()
        self.client.force_login(manager)

        response = self.client.post(
            reverse(
                f"admin:{self.app_label}_subnet_revision", args=[subnet.pk, version.pk]
            ),
            {
                "name": subnet.name,
                "subnet": "10.91.0.0/24",
                "organization": str(unmanaged_org.pk),
                "description": "",
                "_save": "Save",
            },
        )
        subnet.refresh_from_db()
        self.assertEqual(subnet.organization_id, managed_org.pk)
        self.assertEqual(response.status_code, 403)

    def test_manager_cannot_recover_subnet_in_disabled_org(self):
        active_org = self._create_org(name="active-org", slug="active-org")
        disabled_org = self._create_org(name="disabled-org", slug="disabled-org")
        manager = self._create_administrator(organizations=[active_org, disabled_org])
        with reversion.create_revision():
            subnet = self._create_subnet(
                subnet="10.92.0.0/24", organization=disabled_org
            )
        version = Version.objects.get_for_object(subnet).first()
        subnet_pk = subnet.pk
        subnet.delete()
        disabled_org.is_active = False
        disabled_org.save(update_fields=["is_active"])
        self.client.force_login(manager)

        response = self.client.post(
            reverse(f"admin:{self.app_label}_subnet_recover", args=[version.pk]),
            {
                "name": "test subnet",
                "subnet": "10.92.0.0/24",
                "organization": str(disabled_org.pk),
                "description": "",
                "_save": "Save",
            },
        )
        self.assertEqual(Subnet.objects.filter(pk=subnet_pk).count(), 0)
        self.assertEqual(response.status_code, 403)

    def test_manager_can_restore_subnet_in_managed_org(self):
        managed_org = self._create_org(name="managed-org", slug="managed-org")
        manager = self._create_administrator(organizations=[managed_org])
        with reversion.create_revision():
            subnet = self._create_subnet(
                name="Original", subnet="10.93.0.0/24", organization=managed_org
            )
        version = Version.objects.get_for_object(subnet).first()
        subnet.name = "Changed"
        subnet.save()
        self.client.force_login(manager)

        response = self.client.post(
            reverse(
                f"admin:{self.app_label}_subnet_revision", args=[subnet.pk, version.pk]
            ),
            {
                "name": "Original",
                "subnet": "10.93.0.0/24",
                "organization": str(managed_org.pk),
                "description": "",
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 302)
        subnet.refresh_from_db()
        self.assertEqual(subnet.name, "Original")
        self.assertEqual(subnet.organization_id, managed_org.pk)

    def test_manager_cannot_recover_ip_in_disabled_org(self):
        active_org = self._create_org(name="active-org", slug="active-org")
        disabled_org = self._create_org(name="disabled-org", slug="disabled-org")
        manager = self._create_administrator(organizations=[active_org, disabled_org])
        subnet = self._create_subnet(subnet="10.94.0.0/24", organization=disabled_org)
        with reversion.create_revision():
            ip_address = self._create_ipaddress(ip_address="10.94.0.5", subnet=subnet)
        version = Version.objects.get_for_object(ip_address).first()
        ip_address_pk = ip_address.pk
        ip_address.delete()
        disabled_org.is_active = False
        disabled_org.save(update_fields=["is_active"])
        self.client.force_login(manager)

        response = self.client.post(
            reverse(f"admin:{self.app_label}_ipaddress_recover", args=[version.pk]),
            {
                "ip_address": "10.94.0.5",
                "subnet": str(subnet.pk),
                "description": "",
                "_save": "Save",
            },
        )
        self.assertEqual(IpAddress.objects.filter(pk=ip_address_pk).count(), 0)
        self.assertEqual(response.status_code, 403)

    def test_manager_can_recover_subnet_in_managed_org(self):
        managed_org = self._create_org(name="managed-org", slug="managed-org")
        manager = self._create_administrator(organizations=[managed_org])
        with reversion.create_revision():
            subnet = self._create_subnet(
                name="Recover", subnet="10.95.0.0/24", organization=managed_org
            )
        version = Version.objects.get_for_object(subnet).first()
        subnet_pk = subnet.pk
        subnet.delete()
        self.client.force_login(manager)

        response = self.client.post(
            reverse(f"admin:{self.app_label}_subnet_recover", args=[version.pk]),
            {
                "name": "Recover",
                "subnet": "10.95.0.0/24",
                "organization": str(managed_org.pk),
                "description": "",
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 302)
        subnet = Subnet.objects.get(pk=subnet_pk)
        self.assertEqual(subnet.organization_id, managed_org.pk)

    def test_operator_cannot_recover_deleted_subnet(self):
        managed_org = self._create_org(name="managed-org", slug="managed-org")
        with reversion.create_revision():
            subnet = self._create_subnet(
                subnet="10.100.0.0/24", organization=managed_org
            )
        version = Version.objects.get_for_object(subnet).first()
        subnet_pk = subnet.pk
        subnet.delete()
        self.client.force_login(self._create_operator(organizations=[managed_org]))

        response = self.client.post(
            reverse(f"admin:{self.app_label}_subnet_recover", args=[version.pk]),
            {
                "name": "test subnet",
                "subnet": "10.100.0.0/24",
                "organization": str(managed_org.pk),
                "description": "",
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Subnet.objects.filter(pk=subnet_pk).count(), 0)

    def test_revision_cannot_restore_ip_to_deleted_subnet(self):
        old_subnet = self._create_subnet(subnet="10.101.0.0/24")
        active_subnet = self._create_subnet(subnet="10.102.0.0/24")
        with reversion.create_revision():
            ip_address = self._create_ipaddress(
                ip_address="10.101.0.5", subnet=old_subnet
            )
        version = Version.objects.get_for_object(ip_address).first()
        ip_address.subnet = active_subnet
        ip_address.ip_address = "10.102.0.5"
        ip_address.save()
        old_subnet_pk = old_subnet.pk
        old_subnet.delete()

        response = self.client.post(
            reverse(
                f"admin:{self.app_label}_ipaddress_revision",
                args=[ip_address.pk, version.pk],
            ),
            {
                "ip_address": "10.101.0.5",
                "subnet": str(old_subnet_pk),
                "description": "",
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 403)
        ip_address.refresh_from_db()
        self.assertEqual(ip_address.subnet_id, active_subnet.pk)

    def test_revision_post_cannot_restore_deleted_subnet(self):
        with reversion.create_revision():
            subnet = self._create_subnet(subnet="10.103.0.0/24")
        version = Version.objects.get_for_object(subnet).first()
        subnet_pk = subnet.pk
        subnet.delete()

        response = self.client.post(
            reverse(
                f"admin:{self.app_label}_subnet_revision", args=[subnet_pk, version.pk]
            ),
            {"_save": "Save"},
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Subnet.objects.filter(pk=subnet_pk).count(), 0)
