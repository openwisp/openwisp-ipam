"""Index candidate lookups without scanning all allocations in related subnets."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("openwisp_ipam", "0005_default_groups_permissions"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="ipaddress",
            index=models.Index(
                fields=["subnet", "ip_address"], name="openwisp_ip_subnet__f3f94b_idx"
            ),
        ),
    ]
