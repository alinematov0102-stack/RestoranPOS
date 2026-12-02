from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0009_tenant_bootstrap")]

    operations = [
        migrations.AddField(
            model_name="subscriptionplan",
            name="trial_days",
            field=models.PositiveSmallIntegerField(
                default=14, help_text="Free days granted when a new restaurant starts its trial."
            ),
        ),
    ]
