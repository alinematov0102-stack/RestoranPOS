from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0005_product_external_image_url")]
    operations = [
        migrations.AddField(
            model_name="restaurantsettings",
            name="logo",
            field=models.ImageField(blank=True, null=True, upload_to="restaurant/branding/"),
        ),
    ]
