from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0004_product_model_3d"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="external_image_url",
            field=models.URLField(blank=True, max_length=1000),
        ),
    ]
