from unittest.mock import patch

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import tag
from django.urls import reverse
from openwisp_utils.tests import SeleniumTestMixin
from rest_framework.response import Response
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.color import Color

from . import CreateModelsMixin


@tag("selenium_tests")
class TestSubnet(SeleniumTestMixin, CreateModelsMixin, StaticLiveServerTestCase):
    app_label = "openwisp_ipam"
    # Firefox's default BiDi prompt handler closes alerts before Selenium
    # can inspect them.
    browser = "chrome"
    # Chrome reports Django's unload listener as a permissions policy violation.
    ignored_browser_log_messages = (
        *SeleniumTestMixin.ignored_browser_log_messages,
        "Permissions policy violation: unload is not allowed in this document.",
    )
    # Transaction test flushes remove the groups and permissions created by migrations.
    serialized_rollback = True

    def setUp(self):
        self._create_admin(username=self.admin_username, password=self.admin_password)

    def test_subnet_allocation_graph(self):
        subnet = self._create_subnet(subnet="10.0.0.0/29")
        used_subnet = self._create_subnet(subnet="10.0.0.1/32", master_subnet=subnet)
        self._create_subnet(subnet="10.0.0.2/32", master_subnet=subnet)
        self._create_ipaddress(ip_address="10.0.0.1", subnet=used_subnet)
        self.login()
        self.open(reverse(f"admin:{self.app_label}_subnet_change", args=[subnet.id]))
        self.wait_until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "#subnet-visual .reserved")
            ),
            timeout=10,
        )
        self.assertTrue(
            self.web_driver.execute_script(
                "return typeof initSubnetAllocationGraph === 'function';"
            ),
            "The subnet allocation graph initializer was not loaded.",
        )
        self.assert_no_browser_errors()
        self.wait_until(EC.invisibility_of_element_located((By.ID, "graph-loading")))
        reserved = self.find_element(
            by=By.XPATH,
            value='//*[@id="graph"]//*[text()="Reserved"]',
        )
        self.assertEqual(reserved.text, "Reserved")
        trace = reserved.parent.execute_script(
            "var trace = document.getElementById('graph').data[0];"
            "return {"
            "colors: trace.marker.colors,"
            "customdata: trace.customdata,"
            "hovertemplate: trace.hovertemplate,"
            "labels: trace.labels,"
            "text: trace.text || null,"
            "textinfo: trace.textinfo,"
            "values: trace.values"
            "};"
        )
        version = reserved.parent.execute_script("return Plotly.version;")
        self.assertEqual(version, "2.35.2")
        self.assertEqual(trace["values"], [4, 1, 1])
        self.assertEqual(trace["labels"], ["Available", "Reserved", "Used"])
        self.assertEqual(trace["colors"], ["#498b26", "#fea500", "#a72d1d"])
        self.assertEqual(trace["customdata"], ["available", "reserved", "used"])
        self.assertIsNone(trace["text"])
        self.assertEqual(trace["textinfo"], "percent")
        self.assertEqual(
            trace["hovertemplate"],
            "%{value:,.0f} %{customdata} addresses (%{percent:.2%})<extra></extra>",
        )
        reserved_slice = self.find_element(
            by=By.CSS_SELECTOR,
            value="#graph .slice:nth-child(2) path",
        )
        reserved_slice.parent.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});", reserved_slice
        )
        ActionChains(reserved_slice.parent).move_to_element(reserved_slice).perform()
        self.wait_until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, ".hovertext"))
        )
        tooltip = self.find_element(by=By.CSS_SELECTOR, value=".hovertext")
        self.assertEqual(tooltip.text, "1 reserved addresses (16.67%)")
        self.assert_no_browser_errors()

    def test_subnet_visual_display(self):
        subnet = self._create_subnet(subnet="10.0.0.0/24")
        used_subnet = self._create_subnet(subnet="10.0.0.2/32", master_subnet=subnet)
        self._create_subnet(subnet="10.0.0.3/32", master_subnet=subnet)
        ipaddress = self._create_ipaddress(ip_address="10.0.0.2", subnet=used_subnet)
        self.login()
        self.open(reverse(f"admin:{self.app_label}_subnet_change", args=[subnet.id]))
        self.assert_no_browser_errors()
        self.wait_until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "#subnet-visual .reserved")
            ),
            timeout=10,
        )
        reserved = self.find_element(
            by=By.CSS_SELECTOR,
            value="#subnet-visual .reserved",
        )
        used = self.find_element(
            by=By.CSS_SELECTOR,
            value="#subnet-visual .used",
        )
        self.assertEqual(reserved.text, "10.0.0.3")
        self.assertEqual(used.text, "10.0.0.2")
        self.assertEqual(reserved.tag_name, "span")
        self.assertIsNone(reserved.get_attribute("href"))
        self.assertEqual(used.tag_name, "a")
        self.assertIn(str(ipaddress.id), used.get_attribute("href"))
        self.assertEqual(
            Color.from_string(reserved.value_of_css_property("color")).rgba,
            "rgba(255, 255, 255, 1)",
        )
        self.assert_no_browser_errors()

    def test_ipv6_subnet_visual_display(self):
        subnet = self._create_subnet(subnet="2001:db8::/126")
        used_subnet = self._create_subnet(
            subnet="2001:db8::1/128", master_subnet=subnet
        )
        self._create_subnet(subnet="2001:db8::2/128", master_subnet=subnet)
        self._create_ipaddress(ip_address="2001:db8::1", subnet=used_subnet)
        self.login()
        self.open(reverse(f"admin:{self.app_label}_subnet_change", args=[subnet.id]))
        self.assert_no_browser_errors()
        self.wait_until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "#subnet-visual .reserved")
            ),
            timeout=10,
        )
        reserved = self.find_element(
            by=By.CSS_SELECTOR,
            value="#subnet-visual .reserved",
        )
        used = self.find_element(
            by=By.CSS_SELECTOR,
            value="#subnet-visual .used",
        )
        self.assertEqual(reserved.value_of_css_property("width"), "240px")
        self.assertEqual(used.value_of_css_property("width"), "240px")
        self.assert_no_browser_errors()

    def test_manager_ip_suggestions_for_children_of_shared_subnet(self):
        org1 = self._create_org(name="Organization 1")
        org2 = self._create_org(name="Organization 2")
        self._create_administrator(
            organizations=[org1, org2],
            username="ip_manager",
            password="tester",
        )
        master = self._create_subnet(subnet="10.0.0.0/16", organization=None)
        child1 = self._create_subnet(
            name="First managed child",
            subnet="10.0.0.0/24",
            organization=org1,
            master_subnet=master,
        )
        child2 = self._create_subnet(
            name="Second managed child",
            subnet="10.0.1.0/24",
            organization=org2,
            master_subnet=master,
        )
        self._create_ipaddress(ip_address="10.0.0.1", subnet=master)
        self._create_ipaddress(ip_address="10.0.1.1", subnet=master)
        self.login(username="ip_manager", password="tester")
        self.open(reverse(f"admin:{self.app_label}_ipaddress_add"))
        self.find_element(
            by=By.CSS_SELECTOR, value="#select2-id_subnet-container"
        ).click()
        self.find_element(by=By.CSS_SELECTOR, value=".select2-search__field").send_keys(
            "First managed child"
        )
        result = self.wait_until(
            EC.element_to_be_clickable(
                (
                    By.XPATH,
                    "//li[@role='option' and contains(., 'First managed child')]",
                )
            )
        )
        self.assertIn("First managed child", result.text)
        result.click()
        self.wait_until(
            lambda driver: driver.find_element(By.ID, "id_ip_address").get_attribute(
                "value"
            )
            == "10.0.0.2"
        )
        self.assertEqual(
            self.web_driver.find_element(By.ID, "id_subnet").get_attribute("value"),
            str(child1.pk),
        )
        self.find_element(
            by=By.CSS_SELECTOR, value="#select2-id_subnet-container"
        ).click()
        self.find_element(by=By.CSS_SELECTOR, value=".select2-search__field").send_keys(
            "Second managed child"
        )
        result = self.wait_until(
            EC.element_to_be_clickable(
                (
                    By.XPATH,
                    "//li[@role='option' and contains(., 'Second managed child')]",
                )
            )
        )
        self.assertIn("Second managed child", result.text)
        result.click()
        self.wait_until(
            lambda driver: driver.find_element(By.ID, "id_ip_address").get_attribute(
                "value"
            )
            == "10.0.1.2"
        )
        self.assertEqual(
            self.web_driver.find_element(By.ID, "id_subnet").get_attribute("value"),
            str(child2.pk),
        )
        self.assert_no_browser_errors()

    def test_preview_failure_preserves_submitted_ip_and_reports_error(self):
        subnet = self._create_subnet(name="First subnet", subnet="10.0.0.0/24")
        self._create_subnet(name="Second subnet", subnet="10.0.1.0/24")
        self._create_ipaddress(ip_address="10.0.0.42", subnet=subnet)
        self.login()
        self.open(reverse(f"admin:{self.app_label}_ipaddress_add"))
        self.find_element(
            by=By.CSS_SELECTOR, value="#select2-id_subnet-container"
        ).click()
        self.find_element(by=By.CSS_SELECTOR, value=".select2-search__field").send_keys(
            "First subnet"
        )
        self.wait_until(
            EC.element_to_be_clickable(
                (By.XPATH, "//li[@role='option' and contains(., 'First subnet')]")
            )
        ).click()
        self.wait_until(
            lambda driver: driver.find_element(By.ID, "id_ip_address").get_attribute(
                "value"
            )
            == "10.0.0.1"
        )
        ip_field = self.find_element(by=By.ID, value="id_ip_address")
        ip_field.clear()
        ip_field.send_keys("10.0.0.42")
        with patch(
            "openwisp_ipam.api.views.AvailableIpView.get",
            return_value=Response(status=503),
        ) as preview:
            self.find_element(by=By.NAME, value="_save").click()
            alert = self.wait_until(EC.alert_is_present())
            self.assertEqual(
                alert.text,
                "Could not get an available IP address. Please try again.",
            )
            alert.accept()
            self.assertEqual(
                self.find_element(by=By.ID, value="id_ip_address").get_attribute(
                    "value"
                ),
                "10.0.0.42",
            )
            preview.return_value = Response(status=403)
            self.find_element(
                by=By.CSS_SELECTOR, value="#select2-id_subnet-container"
            ).click()
            self.find_element(
                by=By.CSS_SELECTOR, value=".select2-search__field"
            ).send_keys("Second subnet")
            self.wait_until(
                EC.element_to_be_clickable(
                    (By.XPATH, "//li[@role='option' and contains(., 'Second subnet')]")
                )
            ).click()
            alert = self.wait_until(EC.alert_is_present())
            self.assertEqual(
                alert.text,
                "You do not have permission to get an available IP address "
                "for this subnet.",
            )
            alert.accept()
            self.assertEqual(
                self.find_element(by=By.ID, value="id_ip_address").get_attribute(
                    "value"
                ),
                "",
            )
        # Consume the expected network errors before the next test reuses Chrome.
        errors = self.get_browser_errors()
        self.assertEqual(len(errors), 2)
        self.assertIn("status of 503", errors[0]["message"])
        self.assertIn("status of 403", errors[1]["message"])
