/*jslint browser:true */

(function ($) {
  "use strict";

  function getAvailableIp() {
    var subnetId = $("#id_subnet").val();
    $("#id_ip_address").val("");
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
        if (response.status === 403 && $("#id_subnet").val() === subnetId) {
          alert(
            gettext(
              "You do not have permission to get an available IP address for this subnet.",
            ),
          );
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
      description = $(".field-description");
    subnet.change(function (e) {
      if (getURLParameter("_popup") === "1") {
        return;
      }
      if (!subnet.val()) {
        ip_address.hide();
        description.hide();
      } else {
        ip_address.show();
        description.show();
        if (window.location.pathname.indexOf("change") === -1) {
          getAvailableIp();
        }
      }
    });
    subnet.trigger("change");
  });
})(django.jQuery);
