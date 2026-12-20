/*jslint browser:true */

(function ($) {
  "use strict";

  function getAvailableIp(initial) {
    var subnetId = $("#id_subnet").val();
    // Keep submitted input when a validation error reloads the add form.
    if (!initial) {
      $("#id_ip_address").val("");
    }
    $.ajax({
      type: "GET",
      url: django.ipamGetNextAvailableIpUrl.replace("0000", subnetId),
      success: function (res) {
        // A slower response must not restore a suggestion for a previous subnet.
        if ($("#id_subnet").val() !== subnetId) {
          return;
        }
        if (!res) {
          alert("No IP address available");
        }
        $("#id_ip_address").val(res);
      },
      error: function (response) {
        if ($("#id_subnet").val() !== subnetId) {
          return;
        }
        if (response.status === 403) {
          alert(
            gettext(
              "You do not have permission to get an available IP address for this subnet.",
            ),
          );
        } else {
          alert(gettext("Could not get an available IP address. Please try again."));
        }
      },
    });
  }

  function getURLParameter(name) {
    return decodeURI(
      (new RegExp(name + "=" + "(.+?)(&|$)").exec(location.search) || [null])[1],
    );
  }

  $(document).ready(function () {
    var subnet = $("#id_subnet"),
      ip_address = $(".field-ip_address"),
      description = $(".field-description"),
      selectedSubnet = subnet.val();
    subnet.change(function (e, initial) {
      if (getURLParameter("_popup") === "1") {
        return;
      }
      // Django also triggers change on load without changing the selection.
      if (!initial && subnet.val() === selectedSubnet) {
        return;
      }
      selectedSubnet = subnet.val();
      if (!subnet.val()) {
        ip_address.hide();
        description.hide();
      } else {
        ip_address.show();
        description.show();
        if (window.location.pathname.indexOf("change") === -1) {
          getAvailableIp(initial);
        }
      }
    });
    subnet.trigger("change", [true]);
  });
})(django.jQuery);
