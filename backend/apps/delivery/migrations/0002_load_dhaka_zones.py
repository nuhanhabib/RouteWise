from django.db import migrations

# Approximate area centroids. They are used only for distance estimates, so a few
# hundred metres of error does not matter.
DHAKA_ZONES = [
    ("Badda", "badda", "23.78060", "90.42610"),
    ("Banani", "banani", "23.79400", "90.40430"),
    ("Bashundhara", "bashundhara", "23.81930", "90.45260"),
    ("Dhanmondi", "dhanmondi", "23.74650", "90.37600"),
    ("Gulshan", "gulshan", "23.79250", "90.41580"),
    ("Khilgaon", "khilgaon", "23.75160", "90.42530"),
    ("Lalbagh", "lalbagh", "23.71890", "90.38820"),
    ("Mirpur", "mirpur", "23.82230", "90.36540"),
    ("Mohammadpur", "mohammadpur", "23.76620", "90.35890"),
    ("Motijheel", "motijheel", "23.73300", "90.41720"),
    ("Tejgaon", "tejgaon", "23.76390", "90.39250"),
    ("Uttara", "uttara", "23.87590", "90.37950"),
]


def load_zones(apps, schema_editor):
    Zone = apps.get_model("delivery", "Zone")
    for name, slug, latitude, longitude in DHAKA_ZONES:
        Zone.objects.update_or_create(
            slug=slug, defaults={"name": name, "latitude": latitude, "longitude": longitude}
        )


def unload_zones(apps, schema_editor):
    Zone = apps.get_model("delivery", "Zone")
    Zone.objects.filter(slug__in=[slug for _, slug, _, _ in DHAKA_ZONES]).delete()


class Migration(migrations.Migration):
    dependencies = [("delivery", "0001_initial")]

    operations = [migrations.RunPython(load_zones, unload_zones)]
