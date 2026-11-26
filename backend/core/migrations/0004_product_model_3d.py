from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0003_dailyclosure"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="model_3d",
            field=models.FileField(blank=True, null=True, upload_to="models/%Y/%m/"),
        ),
    ]
